"""Shared human-approval logic for social reply drafts and campaigns.

Used by the dashboard (``POST /drafts/{id}/approve``, campaign status PATCH) and
by Slack (``POST /slack/interactions``). Both are HUMAN approvals of one
specific object; ``approved_via`` records which surface the click came from.

The approve claim is an atomic conditional UPDATE (``... WHERE status =
'pending' RETURNING id``): of any number of concurrent clicks, Slack retries or
dashboard+Slack races, exactly one wins, and only the winner sends.
"""

import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from typing import Optional

import structlog
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.models.campaign import Campaign
from apps.api.models.draft import Draft, DraftStatus
from apps.api.models.post import Post
from apps.api.models.voice_example import FeedbackType, VoiceExample
from apps.api.services import slack_notifier
from apps.api.services.company_exclusion import draft_is_company_excluded
from apps.api.services.sender import send_draft as _default_send_draft
from apps.api.services.slack_messages import OBJECT_DRAFT

logger = structlog.get_logger()

# Values for Draft.rejection_reason — why a draft ended up `rejected`.
REJECTION_USER = "user_rejected"
REJECTION_AUTO_SIBLING = "auto_rejected_sibling"

VIA_DASHBOARD = "dashboard"
VIA_SLACK = "slack"

SendFn = Callable[[AsyncSession, Draft], Awaitable[bool]]


class DraftAlreadyHandled(Exception):
    """The draft was no longer pending when the claim ran (double click, retry,
    or approved/rejected elsewhere). Nothing was changed or sent."""


class DraftCompanyExcluded(Exception):
    """The draft's visitor belongs to an excluded company. Draft stays pending."""


# ── Draft approve ────────────────────────────────────────


async def claim_draft_for_approval(db: AsyncSession, draft: Draft, *, via: str) -> bool:
    """Atomically move pending -> approved. True only for the single winner."""
    won = (
        await db.execute(
            update(Draft)
            .where(Draft.id == draft.id, Draft.status == DraftStatus.pending)
            .values(status=DraftStatus.approved, approved_via=via)
            .returning(Draft.id)
            .execution_options(synchronize_session=False)
        )
    ).scalar_one_or_none()
    await db.commit()
    await db.refresh(draft)
    if won is None:
        logger.info("draft_approve_claim_lost", draft_id=str(draft.id), via=via)
        return False
    logger.info("draft_approved", draft_id=str(draft.id), via=via)
    return True


async def finish_approved_draft(db: AsyncSession, draft: Draft, *, send_fn: Optional[SendFn] = None) -> bool:
    """After a won claim: auto-reject siblings, record the voice example, send.

    Returns the send result. Re-raises ``SocialTokenExpiredError`` and
    ``CompanyExcludedError`` from the send path (the caller maps them); the
    Slack message is updated in every case.
    """
    send = send_fn or _default_send_draft
    await auto_reject_siblings(db, draft)
    await save_voice_example(db, draft)
    success = False
    try:
        success = await send(db, draft)
        return success
    finally:
        try:
            await db.refresh(draft)
            outcome = slack_notifier.draft_outcome(draft.status)
        except Exception:
            logger.exception("draft_refresh_after_send_failed", draft_id=str(draft.id))
            outcome = "sent" if success else "failed"
        await slack_notifier.refresh_message(db, OBJECT_DRAFT, draft.id, outcome)


async def approve_draft(
    db: AsyncSession, draft: Draft, *, via: str, send_fn: Optional[SendFn] = None
) -> bool:
    """Company exclusion -> atomic claim -> siblings -> voice example -> send.

    Raises DraftCompanyExcluded (nothing changed) or DraftAlreadyHandled
    (nothing changed, nothing sent). Otherwise returns the send result.
    """
    if settings.company_exclusion_enabled and await draft_is_company_excluded(db, draft):
        raise DraftCompanyExcluded("company_excluded")
    if not await claim_draft_for_approval(db, draft, via=via):
        raise DraftAlreadyHandled(str(draft.id))
    return await finish_approved_draft(db, draft, send_fn=send_fn)


# ── Draft reject ─────────────────────────────────────────


async def reject_pending_draft(db: AsyncSession, draft: Draft) -> bool:
    """Atomic pending -> rejected (Slack path). True if this call rejected it."""
    won = (
        await db.execute(
            update(Draft)
            .where(Draft.id == draft.id, Draft.status == DraftStatus.pending)
            .values(status=DraftStatus.rejected, rejection_reason=REJECTION_USER)
            .returning(Draft.id)
            .execution_options(synchronize_session=False)
        )
    ).scalar_one_or_none()
    await db.commit()
    await db.refresh(draft)
    if won is None:
        return False
    await save_voice_example(db, draft)
    logger.info("draft_rejected", draft_id=str(draft.id), via=VIA_SLACK)
    return True


# ── Campaign approve / reject ────────────────────────────


async def claim_campaign_approval(db: AsyncSession, campaign: Campaign, *, via: str) -> bool:
    """Atomic draft -> approved. NEVER starts or sends the campaign."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)  # TIMESTAMP WITHOUT TZ
    won = (
        await db.execute(
            update(Campaign)
            .where(Campaign.id == campaign.id, Campaign.status == "draft")
            .values(status="approved", approved_at=now, approved_via=via)
            .returning(Campaign.id)
            .execution_options(synchronize_session=False)
        )
    ).scalar_one_or_none()
    await db.commit()
    await db.refresh(campaign)
    logger.info("campaign_approve_claim", campaign_id=str(campaign.id), via=via, won=won is not None)
    return won is not None


async def archive_draft_campaign(db: AsyncSession, campaign: Campaign) -> bool:
    """Slack "Reject" on a campaign: atomic draft -> archived (the dashboard's
    existing way to shelve a campaign; unarchive restores it to draft)."""
    won = (
        await db.execute(
            update(Campaign)
            .where(Campaign.id == campaign.id, Campaign.status == "draft")
            .values(status="archived")
            .returning(Campaign.id)
            .execution_options(synchronize_session=False)
        )
    ).scalar_one_or_none()
    await db.commit()
    await db.refresh(campaign)
    return won is not None


# ── Siblings + voice examples (moved from routers/drafts.py) ──


async def auto_reject_siblings(db: AsyncSession, approved_draft: Draft) -> None:
    """When a draft is approved, reject other pending drafts for the same post."""
    if not approved_draft.post_id:
        return
    try:
        result = await db.execute(
            select(Draft).where(
                Draft.post_id == approved_draft.post_id,
                Draft.user_id == approved_draft.user_id,
                Draft.id != approved_draft.id,
                Draft.status == DraftStatus.pending,
            )
        )
        siblings = result.scalars().all()
        for sibling in siblings:
            sibling.status = DraftStatus.rejected
            sibling.rejection_reason = REJECTION_AUTO_SIBLING
            await save_voice_example(db, sibling)
            logger.info(
                "sibling_draft_auto_rejected",
                draft_id=str(sibling.id),
                strategy=sibling.strategy,
            )
        if siblings:
            await db.commit()
            for sibling in siblings:
                await slack_notifier.refresh_message(db, OBJECT_DRAFT, sibling.id, "not_used")
    except Exception:
        logger.exception("auto_reject_siblings_failed")


async def save_voice_example(db: AsyncSession, draft: Draft) -> None:
    """Save a voice example from an approved/rejected draft for GBrain learning."""
    try:
        if draft.status == DraftStatus.rejected:
            feedback = FeedbackType.rejected
        elif draft.edited_content and draft.edited_content != draft.ai_content:
            feedback = FeedbackType.edited
        else:
            feedback = FeedbackType.approved

        original_content: Optional[str] = None
        if draft.post_id:
            result = await db.execute(select(Post).where(Post.id == draft.post_id))
            post = result.scalar_one_or_none()
            if post:
                original_content = post.content

        example = VoiceExample(
            id=uuid.uuid4(),
            user_id=draft.user_id,
            platform=draft.platform,
            original_content=original_content,
            ai_draft=draft.ai_content,
            final_content=draft.edited_content or draft.ai_content,
            feedback_type=feedback,
            strategy=draft.strategy,
        )
        db.add(example)
        await db.commit()
        logger.info(
            "voice_example_saved",
            user_id=str(draft.user_id),
            platform=draft.platform.value,
            feedback=feedback.value,
            strategy=draft.strategy,
        )
    except Exception:
        logger.exception("voice_example_save_failed")
        await db.rollback()

