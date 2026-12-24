"""Engagement attribution router — track Beam flywheel ROI."""

import uuid
from typing import Optional

import structlog
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.dependencies import get_current_user, verify_site_access
from apps.api.models.database import get_db
from apps.api.models.user import User
from apps.api.schemas.engage import EngageTrackRecordOut, PlaybookTrackRecordOut
from apps.api.services.ai_reply import DRAFT_STRATEGIES, OUTCOME_SAMPLE_FLOOR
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


@router.get("/{site_id}/track-record", response_model=EngageTrackRecordOut)
async def get_track_record(
    site_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EngageTrackRecordOut:
    """How each reply approach has performed for one of the caller's sites."""
    await verify_site_access(db, site_id, user)
    return EngageTrackRecordOut(
        site_id=site_id,
        capture_enabled=settings.engage_outcome_capture_enabled,
        min_sample_size=OUTCOME_SAMPLE_FLOOR,
        playbooks=[
            PlaybookTrackRecordOut(
                strategy=s.strategy,
                label=DRAFT_STRATEGIES.get(s.strategy, {}).get("label", s.strategy),
                sends=s.sends,
                replies_back=s.replies_back,
                positive_outcomes=s.positive_outcomes,
                sample_size=s.sample_size,
                positive_rate=s.positive_rate,
            )
            for s in await compute_track_record(db, site_id)
        ],
    )
