"""Engagement attribution router — track Beam flywheel ROI."""

import uuid
from typing import Optional

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.dependencies import get_current_user, verify_site_access
from apps.api.models.draft import Draft
from apps.api.models.database import get_db
from apps.api.models.user import User
from apps.api.schemas.engage import StrategyTrackRecord, TrackRecordResponse
from apps.api.services.ai_reply import OUTCOME_FLOOR
from apps.api.services.engage_track_record import compute_track_record
from apps.api.services.engagement_tracker import EngagementTracker
from pydantic import BaseModel

logger = structlog.get_logger()

router = APIRouter()


class TrackEngagementRequest(BaseModel):
    platform: str
    engagement_type: str = "comment"
    post_url: Optional[str] = None
    draft_id: Optional[uuid.UUID] = None
    site_id: str


class TrackEngagementResponse(BaseModel):
    utm_tag: str


class EngagementROIResponse(BaseModel):
    total_engagements: int
    new_visitors_attributed: int
    identified_from_engagement: int
    period_days: int


@router.get("/roi", response_model=EngagementROIResponse)
async def get_engagement_roi(
    days: int = Query(30, ge=1, le=365, description="Look-back period in days"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EngagementROIResponse:
    """Return engagement ROI stats for the authenticated user."""
    tracker = EngagementTracker(db)
    stats = await tracker.get_engagement_roi(user.id, days=days)
    return EngagementROIResponse(**stats)


@router.post("/track", response_model=TrackEngagementResponse)
async def track_engagement(
    body: TrackEngagementRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TrackEngagementResponse:
    """Record an engagement event and return a UTM tag for attribution tracking."""
    await verify_site_access(db, body.site_id, user)
    if body.draft_id is not None:
        owned = await db.scalar(
            select(Draft.id).where(Draft.id == body.draft_id, Draft.user_id == user.id)
        )
        if owned is None:
            raise HTTPException(status_code=404, detail="Draft not found")
    tracker = EngagementTracker(db)
    utm_tag = await tracker.record_engagement(
        user_id=user.id,
        site_id=body.site_id,
        platform=body.platform,
        engagement_type=body.engagement_type,
        post_url=body.post_url,
        draft_id=body.draft_id,
    )
    return TrackEngagementResponse(utm_tag=utm_tag)


@router.get("/{site_id}/track-record", response_model=TrackRecordResponse)
async def get_track_record(
    site_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TrackRecordResponse:
    """How each reply strategy has performed on this site so far."""
    if not settings.engage_memory_enabled:
        raise HTTPException(status_code=404, detail="Not found")
    await verify_site_access(db, site_id, user, min_role="viewer")
    stats = await compute_track_record(db, site_id)
    return TrackRecordResponse(
        site_id=site_id,
        strategies=[
            StrategyTrackRecord(
                strategy=s.strategy,
                sends=s.sends,
                replies=s.replies,
                positive_outcomes=s.positive_outcomes,
                sample_n=s.sample_n,
                positive_contacts=s.positive_contacts,
                # The same floor the reply selector uses: below it, "100%" could be
                # one person.
                positive_rate=s.positive_rate if s.sample_n >= OUTCOME_FLOOR else None,
            )
            for s in stats
        ],
    )
