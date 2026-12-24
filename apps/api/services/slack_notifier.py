"""Post pending drafts / draft campaigns to the site's Slack channel, and keep
the posted message in sync once the object is handled.

Contract for every public function here: it NEVER raises into its caller.
Draft and campaign creation must succeed even when Slack is down or
misconfigured. Failures are logged with ids only (no PII, no message text).

Everything is a no-op unless ``settings.slack_approval_enabled`` is on AND the
site has a ``SlackConnection`` in status ``connected``.

DB use on a CALLER's session is wrapped in a SAVEPOINT so a failed read/write
here can never poison the caller's transaction. Callers always commit their
own work before calling in, so the commit issued here only persists Slack rows.
The ``*_bg`` variants open their own session (for FastAPI BackgroundTasks,
which run after the request session is closed).
"""

import uuid
from typing import Optional

import structlog
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.models import database as _database
from apps.api.models.campaign import Campaign
from apps.api.models.draft import Draft, DraftStatus
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.post import Post
from apps.api.models.segment import Segment, SegmentMember
from apps.api.models.slack import SlackConnection, SlackMessage
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.services import slack_client
from apps.api.services.campaign_sender import _first_email_touchpoint
from apps.api.services.encryption import decrypt_token
from apps.api.services.slack_messages import (
    OBJECT_CAMPAIGN,
    OBJECT_DRAFT,
    CampaignCard,
    DraftCard,
    build_campaign_blocks,
    build_draft_blocks,
    build_resolved_blocks,
)
from apps.api.services.suppression import is_email_suppressed_any

logger = structlog.get_logger()

# Any of these suppression scopes keeps a visitor out of Slack entirely.
_SUPPRESSION_SCOPES = ("do_not_email", "do_not_process", "erased")


def _frontend() -> str:
    return settings.frontend_url.rstrip("/")


def draft_edit_url(draft_id: object) -> str:
    return f"{_frontend()}/dashboard/drafts"


def campaign_edit_url(campaign_id: object) -> str:
    return f"{_frontend()}/dashboard/campaigns/{campaign_id}"


def edit_url_for(object_type: str, object_id: object) -> str:
    return campaign_edit_url(object_id) if object_type == OBJECT_CAMPAIGN else draft_edit_url(object_id)


async def get_connected(db: AsyncSession, site_id: Optional[str]) -> Optional[SlackConnection]:
    """The site's live Slack connection, or None. Caller handles savepoints."""
    if not site_id:
        return None
    return (
        await db.execute(
            select(SlackConnection).where(
                SlackConnection.site_id == site_id,
                SlackConnection.status == "connected",
            )
        )
    ).scalar_one_or_none()


def _token(conn: SlackConnection) -> Optional[str]:
    return decrypt_token(conn.access_token) if conn.access_token else None


async def _mark_broken(db: AsyncSession, conn: SlackConnection, exc: Exception) -> None:
    """Slack says the token/channel is dead: flag the connection so the UI asks
    the owner to reconnect. Best-effort."""
    if not (isinstance(exc, slack_client.SlackApiError) and exc.error in slack_client.CONNECTION_BROKEN_ERRORS):
        return
    try:
        async with db.begin_nested():
            conn.status = "error"
        await db.commit()
        logger.warning("slack_connection_marked_error", site_id=conn.site_id, error=exc.error)
    except Exception:
        logger.exception("slack_connection_mark_error_failed", site_id=conn.site_id)


# ── Card builders (DB reads) ─────────────────────────────


async def _draft_card(db: AsyncSession, draft: Draft) -> Optional[DraftCard]:
    """Build the full-context card, or None when the visitor must stay out of
    Slack (do_not_resolve or suppressed)."""
    name = company = email = None
    context_parts: list[str] = []

    if draft.visitor_id and draft.site_id:
        visitor = (
            await db.execute(
                select(Visitor).where(
                    Visitor.site_id == draft.site_id, Visitor.visitor_id == draft.visitor_id
                )
            )
        ).scalars().first()
        if visitor is not None and visitor.do_not_resolve:
            return None
        iv = (
            await db.execute(
                select(IdentifiedVisitor).where(
                    IdentifiedVisitor.site_id == draft.site_id,
                    IdentifiedVisitor.visitor_id == draft.visitor_id,
                )
            )
        ).scalars().first()
        if iv is not None and iv.email and await is_email_suppressed_any(db, iv.email, _SUPPRESSION_SCOPES):
            return None
        ep = (
            await db.execute(
                select(EnrichmentProfile).where(
                    EnrichmentProfile.site_id == draft.site_id,
                    EnrichmentProfile.visitor_id == draft.visitor_id,
                )
            )
        ).scalars().first()
        if iv is not None:
            name, email = iv.full_name, iv.email
        if ep is not None:
            company = ep.company_name
            if ep.job_title:
                context_parts.append(f"Role: {ep.job_title}")
            if ep.linkedin_headline:
                context_parts.append(ep.linkedin_headline)
        if not company and visitor is not None:
            company = visitor.company_domain
        if draft.context_summary:
            context_parts.append(draft.context_summary)
    elif draft.post_id:
        post = (await db.execute(select(Post).where(Post.id == draft.post_id))).scalar_one_or_none()
        if post is not None:
            name = post.author_name or (f"@{post.author_username}" if post.author_username else None)
            author = post.author_username or post.author_name or "them"
            context_parts.append(f"Replying to @{author}: {post.content or ''}")

    return DraftCard(
        draft_id=str(draft.id),
        site_id=draft.site_id or "",
        platform=draft.platform.value if hasattr(draft.platform, "value") else str(draft.platform),
        draft_text=draft.edited_content or draft.ai_content or "",
        edit_url=draft_edit_url(draft.id),
        visitor_name=name,
        company=company,
        email=email,
        context="\n".join(p for p in context_parts if p) or None,
    )


async def _campaign_card(db: AsyncSession, campaign: Campaign) -> CampaignCard:
    audience_name: Optional[str] = None
    audience_size: Optional[int] = None
    if campaign.segment_id is not None:
        segment = (
            await db.execute(select(Segment).where(Segment.id == campaign.segment_id))
        ).scalar_one_or_none()
        if segment is not None:
            audience_name = segment.name
        audience_size = int(
            (
                await db.execute(
                    select(func.count()).select_from(SegmentMember).where(
                        SegmentMember.segment_id == campaign.segment_id
                    )
                )
            ).scalar()
            or 0
        )
    tp = _first_email_touchpoint(campaign.plan or {})
    return CampaignCard(
        campaign_id=str(campaign.id),
        site_id=campaign.site_id,
        name=campaign.name,
        channel=campaign.campaign_type or "email",
        edit_url=campaign_edit_url(campaign.id),
        audience_name=audience_name,
        audience_size=audience_size,
        email_subject=(tp or {}).get("subject"),
        email_body=(tp or {}).get("body"),
    )


# ── Posting ──────────────────────────────────────────────


async def _post_and_record(
    db: AsyncSession,
    conn: SlackConnection,
    object_type: str,
    object_id: str,
    blocks: list[dict],
    text: str,
) -> None:
    token = _token(conn)
    if not token or not conn.channel_id:
        logger.warning("slack_notify_no_token_or_channel", site_id=conn.site_id)
        return
    try:
        resp = await slack_client.post_message(token, conn.channel_id, blocks, text)
    except Exception as exc:  # noqa: BLE001 — Slack must never break creation
        logger.warning(
            "slack_notify_post_failed",
            site_id=conn.site_id,
            object_type=object_type,
            object_id=object_id,
            error_type=type(exc).__name__,
            error=getattr(exc, "error", None),
        )
        await _mark_broken(db, conn, exc)
        return
    async with db.begin_nested():
        await db.execute(
            pg_insert(SlackMessage)
            .values(
                id=uuid.uuid4(),
                site_id=conn.site_id,
                object_type=object_type,
                object_id=object_id,
                channel_id=str(resp.get("channel") or conn.channel_id),
                message_ts=str(resp.get("ts") or ""),
            )
            .on_conflict_do_nothing(constraint="uq_slack_messages_object")
        )
    await db.commit()
    logger.info("slack_notify_posted", site_id=conn.site_id, object_type=object_type, object_id=object_id)


async def _already_posted(db: AsyncSession, object_type: str, object_id: str) -> bool:
    return (
        await db.execute(
            select(SlackMessage.id).where(
                SlackMessage.object_type == object_type, SlackMessage.object_id == object_id
            )
        )
    ).scalar_one_or_none() is not None


async def notify_draft_ready(db: AsyncSession, draft: Draft) -> None:
    """Post a pending draft to the site's Slack channel. Never raises."""
    if not settings.slack_approval_enabled:
        return
    draft_id = str(getattr(draft, "id", ""))
    try:
        async with db.begin_nested():
            if draft.status != DraftStatus.pending:
                return
            conn = await get_connected(db, draft.site_id)
            if conn is None or await _already_posted(db, OBJECT_DRAFT, draft_id):
                return
            card = await _draft_card(db, draft)
        if card is None:
            logger.info("slack_notify_skipped_privacy", draft_id=draft_id)
            return
        blocks, text = build_draft_blocks(card)
        await _post_and_record(db, conn, OBJECT_DRAFT, draft_id, blocks, text)
    except Exception:
        logger.exception("slack_notify_draft_failed", draft_id=draft_id)


async def notify_campaign_ready(db: AsyncSession, campaign: Campaign) -> None:
    """Post a draft campaign to the site's Slack channel. Never raises."""
    if not settings.slack_approval_enabled:
        return
    campaign_id = str(getattr(campaign, "id", ""))
    try:
        async with db.begin_nested():
            if campaign.status != "draft":
                return
            conn = await get_connected(db, campaign.site_id)
            if conn is None or await _already_posted(db, OBJECT_CAMPAIGN, campaign_id):
                return
            card = await _campaign_card(db, campaign)
        blocks, text = build_campaign_blocks(card)
        await _post_and_record(db, conn, OBJECT_CAMPAIGN, campaign_id, blocks, text)
    except Exception:
        logger.exception("slack_notify_campaign_failed", campaign_id=campaign_id)


# ── Stale-button sync ────────────────────────────────────


async def refresh_message(db: AsyncSession, object_type: str, object_id: object, outcome: str) -> None:
    """Replace a posted message with its resolved variant (no buttons).

    Best-effort: no-op when the flag is off, nothing was posted, or the site is
    no longer connected. Never raises.
    """
    if not settings.slack_approval_enabled:
        return
    oid = str(object_id)
    try:
        async with db.begin_nested():
            msg = (
                await db.execute(
                    select(SlackMessage).where(
                        SlackMessage.object_type == object_type, SlackMessage.object_id == oid
                    )
                )
            ).scalar_one_or_none()
            if msg is None or not msg.message_ts:
                return
            conn = await get_connected(db, msg.site_id)
            if conn is None:
                return
            label = await _label(db, object_type, oid)
            channel, ts = msg.channel_id, msg.message_ts
        token = _token(conn)
        if not token:
            return
        blocks, text = build_resolved_blocks(label, outcome, edit_url_for(object_type, oid))
        try:
            await slack_client.update_message(token, channel, ts, blocks, text)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "slack_refresh_failed",
                object_type=object_type,
                object_id=oid,
                error_type=type(exc).__name__,
                error=getattr(exc, "error", None),
            )
            await _mark_broken(db, conn, exc)
            return
        logger.info("slack_refresh_done", object_type=object_type, object_id=oid, outcome=outcome)
    except Exception:
        logger.exception("slack_refresh_error", object_type=object_type, object_id=oid)


async def _label(db: AsyncSession, object_type: str, oid: str) -> str:
    try:
        uid = uuid.UUID(oid)
    except ValueError:
        return "Beam"
    if object_type == OBJECT_CAMPAIGN:
        name = (await db.execute(select(Campaign.name).where(Campaign.id == uid))).scalar_one_or_none()
        return f"Campaign: {name}" if name else "Campaign"
    platform = (await db.execute(select(Draft.platform).where(Draft.id == uid))).scalar_one_or_none()
    if platform is None:
        return "Reply draft"
    value = platform.value if hasattr(platform, "value") else str(platform)
    return f"{value.capitalize()} reply draft"


def draft_outcome(status: DraftStatus | str) -> str:
    """Map a draft's current status to a resolved-message outcome."""
    value = status.value if hasattr(status, "value") else str(status)
    return {
        "sent": "sent",
        "failed": "failed",
        "rejected": "rejected",
        "approved": "approved",
    }.get(value, "already_handled")


def campaign_outcome(status: str) -> str:
    return {
        "approved": "campaign_approved",
        "active": "campaign_started",
        "completed": "campaign_started",
        "paused": "campaign_started",
        "archived": "campaign_archived",
    }.get(status, "already_handled")


# ── Own-session variants for BackgroundTasks ─────────────


async def notify_draft_ready_bg(draft_id: uuid.UUID | str) -> None:
    if not settings.slack_approval_enabled:
        return
    try:
        async with _database.async_session() as db:
            draft = (
                await db.execute(select(Draft).where(Draft.id == uuid.UUID(str(draft_id))))
            ).scalar_one_or_none()
            if draft is not None:
                await notify_draft_ready(db, draft)
    except Exception:
        logger.exception("slack_notify_draft_bg_failed", draft_id=str(draft_id))


async def notify_campaign_ready_bg(campaign_id: uuid.UUID | str) -> None:
    if not settings.slack_approval_enabled:
        return
    try:
        async with _database.async_session() as db:
            campaign = (
                await db.execute(select(Campaign).where(Campaign.id == uuid.UUID(str(campaign_id))))
            ).scalar_one_or_none()
            if campaign is not None:
                await notify_campaign_ready(db, campaign)
    except Exception:
        logger.exception("slack_notify_campaign_bg_failed", campaign_id=str(campaign_id))


async def refresh_message_bg(object_type: str, object_id: object, outcome: str) -> None:
    if not settings.slack_approval_enabled:
        return
    try:
        async with _database.async_session() as db:
            await refresh_message(db, object_type, object_id, outcome)
    except Exception:
        logger.exception("slack_refresh_bg_failed", object_type=object_type, object_id=str(object_id))
