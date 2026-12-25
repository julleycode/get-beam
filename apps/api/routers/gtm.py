"""Go-to-market plan: generate from the confirmed site profile, read, edit."""

from datetime import datetime, timezone

import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.dependencies import get_current_user, verify_site_access
from apps.api.models.database import get_db
from apps.api.models.site import Site
from apps.api.models.user import User
from apps.api.schemas.gtm_plan import GtmPlan, GtmPlanOut
from apps.api.services.gtm_plan import generate_plan, reserve_generation, sanitize_plan

logger = structlog.get_logger()

router = APIRouter()


def _require_flag() -> None:
    if not settings.gtm_plan_enabled:
        raise HTTPException(status_code=404, detail="Not Found")


def _out(site: Site) -> GtmPlanOut:
    return GtmPlanOut(
        site_id=site.site_id,
        plan=site.gtm_plan,
        generated_at=(
            site.gtm_plan_generated_at.isoformat() if site.gtm_plan_generated_at else None
        ),
        has_profile=bool(site.site_profile),
    )


@router.get("/{site_id}", response_model=GtmPlanOut)
async def get_plan(
    site_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GtmPlanOut:
    _require_flag()
    return _out(await verify_site_access(db, site_id, user, min_role="viewer"))


@router.post("/{site_id}/generate", response_model=GtmPlanOut)
async def generate(
    site_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GtmPlanOut:
    """Generate a plan, replacing the current one."""
    _require_flag()
    site = await verify_site_access(db, site_id, user)
    if not site.site_profile:
        raise HTTPException(status_code=409, detail="Confirm your company profile first.")
    if not await reserve_generation(site_id):
        raise HTTPException(
            status_code=429, detail="Daily plan limit reached. Try again tomorrow."
        )
    try:
        plan = await generate_plan(site)
    except Exception as exc:
        logger.warning(
            "gtm_plan_failed", site_id=site_id, error_class=type(exc).__name__
        )
        raise HTTPException(
            status_code=502, detail="We couldn't write your plan. Please try again."
        ) from exc
    site.gtm_plan = plan
    site.gtm_plan_generated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    await db.commit()
    await db.refresh(site)
    logger.info("gtm_plan_generated", site_id=site_id)
    return _out(site)


@router.put("/{site_id}", response_model=GtmPlanOut)
async def save_plan(
    site_id: str,
    body: GtmPlan,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GtmPlanOut:
    _require_flag()
    site = await verify_site_access(db, site_id, user)
    site.gtm_plan = sanitize_plan(body.model_dump())
    await db.commit()
    await db.refresh(site)
    return _out(site)
