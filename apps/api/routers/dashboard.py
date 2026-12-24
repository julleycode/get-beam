"""Dashboard aggregate endpoints.

Collapses the Overview page's fan-out (sites list + per-site visitor stats)
into ONE round-trip. Matters most for clients far from the origin (e.g. a VN
operator hitting the US backend): one request instead of N, with every per-site
query run server-side next to the database instead of over the ocean.
"""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.models.database import get_db
from apps.api.models.site import Site
from apps.api.models.user import User
from apps.api.dependencies import get_current_user
from apps.api.routers.visitors_helpers import compute_visitor_stat_counts_by_site
from apps.api.schemas.sites import SiteOut
from apps.api.schemas.visitors import VisitorStatsResponse
from apps.api.services.metrics import conversion_summary_by_site
from apps.api.services.team import accessible_sites
from apps.api.services.usage_limits import identify_usage_by_site, is_full_byok


def _site_out(site: Site, role: str) -> SiteOut:
    """SiteOut with the caller's advisory role stamped on (see SiteOut.role)."""
    out = SiteOut.model_validate(site)
    out.role = role
    return out

router = APIRouter()


class SiteOutcomeSummary(BaseModel):
    conversions_30d: int = 0
    attributed_revenue_cents_30d: int = 0


class DashboardOverview(BaseModel):
    sites: list[SiteOut]
    # Per-site visitor stats, keyed by site_id. Same shape as
    # GET /api/v1/visitors/{site_id}/stats so the frontend can reuse it.
    stats: dict[str, VisitorStatsResponse]
    # Per-site conversion outcomes (30-day window), keyed by site_id.
    outcomes: dict[str, SiteOutcomeSummary] = {}


@router.get("/overview", response_model=DashboardOverview)
async def get_overview(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DashboardOverview:
    """Sites + per-site stats in one call (replaces the Overview N+1 fan-out).

    Runs a FIXED number of queries regardless of how many sites the user owns
    (one more per distinct owner when sites are shared): the old per-site loop
    issued ``1 + 5*N`` queries serially (a killer over a cross-region link);
    every count here is one ``GROUP BY site_id``. A single AsyncSession can't run
    queries concurrently, so fewer round-trips (not asyncio.gather, which would
    also exhaust the size-3 pool) is the win.

    Visitor counts equal GET /visitors/{site_id}/stats because both come from
    ``compute_visitor_stat_counts_by_site``.
    """
    # Own sites first, then any shared with the caller — without this a team
    # member's dashboard is empty even though every per-site endpoint works.
    accessible = await accessible_sites(db, user)
    site_roles = {s.site_id: role for s, role in accessible}
    sites = [s for s, _ in accessible]
    if not sites:
        return DashboardOverview(sites=[], stats={})

    site_ids = [s.site_id for s in sites]

    # BYOK is an OWNER-level entitlement, and this list can now span several
    # owners (own sites + shared ones), so resolve it once per DISTINCT owner
    # instead of once for the caller. Almost always 1 query, as before.
    byok_by_owner: dict = {}
    for owner_id in {s.user_id for s in sites}:
        byok_by_owner[owner_id] = await is_full_byok(db, owner_id)

    visitor_map = await compute_visitor_stat_counts_by_site(
        db, [(s.site_id, s.url) for s in sites]
    )
    enrich_map = {site_id: c.could_enrich_more for site_id, c in visitor_map.items()}

    # Every identification today. The budget meter (GET /visitors/{site_id}/stats)
    # leaves out unconfirmed browser claims; this number never did.
    usage_map = await identify_usage_by_site(db, site_ids, population="all_resolved")

    # Conversion outcomes, 30-day window. Revenue counts attributed conversions
    # only — the number the owner can credit to Beam campaigns.
    conv_cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=30)
    outcomes = {
        site_id: SiteOutcomeSummary(
            conversions_30d=summary.conversions,
            attributed_revenue_cents_30d=summary.attributed_revenue_cents,
        )
        for site_id, summary in (
            await conversion_summary_by_site(db, site_ids, since=conv_cutoff)
        ).items()
    }

    stats: dict[str, VisitorStatsResponse] = {}
    for site in sites:
        counts = visitor_map.get(site.site_id)
        byok = byok_by_owner.get(site.user_id, False)
        budget = (
            site.daily_resolution_budget
            if site.daily_resolution_budget is not None
            else settings.default_daily_resolution_budget
        )
        stats[site.site_id] = VisitorStatsResponse(
            total_visitors=counts.total if counts else 0,
            identified=counts.identified if counts else 0,
            candidates=counts.candidates if counts else 0,
            enriched=counts.enriched if counts else 0,
            could_enrich_more=enrich_map.get(site.site_id, 0),
            enriched_unsegmented=counts.enriched_unsegmented if counts else 0,
            eligible_for_resolution=counts.eligible_for_resolution if counts else 0,
            identify_used_today=usage_map.get(site.site_id, 0),
            # check_identify_budget: limit is None (unlimited) for BYOK users.
            identify_daily_limit=None if byok else budget,
            identify_is_byok=byok,
        )

    return DashboardOverview(
        sites=[_site_out(s, site_roles.get(s.site_id, "owner")) for s in sites],
        stats=stats,
        outcomes=outcomes,
    )
