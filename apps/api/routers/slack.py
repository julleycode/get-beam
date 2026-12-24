"""Slack approval router — connect a site's Slack workspace and handle the
Approve / Reject buttons on posted drafts and campaigns.

Mounted at /api/v1/slack. Every route 404s while ``slack_approval_enabled`` is
off. Site-scoped routes use ``get_current_user`` + ``verify_site_access``
(foreign site -> 404). ``/callback`` is validated by the OAuth state token and
``/interactions`` by Slack's request signature.

Who may click: ONLY the Slack user who completed the install from an
authenticated Beam session (``owner_slack_user_id``). Anyone else gets an
ephemeral refusal and nothing changes.

Never auto-send: Approve acts on the one draft/campaign whose id is in the
clicked button. A social draft is sent after the atomic claim; a campaign only
moves draft -> approved and is never started or sent from here.
"""

import json
import uuid
from urllib.parse import parse_qs, urlencode

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.dependencies import get_current_user, verify_site_access
from apps.api.models import database as _database
from apps.api.models.campaign import Campaign
from apps.api.models.database import get_db
from apps.api.models.draft import Draft, DraftStatus
from apps.api.models.site import Site
from apps.api.models.slack import SlackConnection
from apps.api.models.user import User
from apps.api.schemas.slack import SlackConnectionStatus, SlackConnectResponse, SlackOkResponse
from apps.api.services import slack_client, slack_notifier
from apps.api.services.company_exclusion import draft_is_company_excluded
from apps.api.services.draft_approval import (
    VIA_SLACK,
    archive_draft_campaign,
    claim_campaign_approval,
    claim_draft_for_approval,
    finish_approved_draft,
    reject_pending_draft,
)
from apps.api.services.encryption import encrypt_token
from apps.api.services.oauth_state import store_oauth_state, validate_oauth_state
from apps.api.services.rate_limiter import limiter
from apps.api.services.slack_messages import (
    ACTION_APPROVE,
    ACTION_REJECT,
    OBJECT_CAMPAIGN,
    OBJECT_DRAFT,
    parse_action_value,
)

logger = structlog.get_logger()

router = APIRouter()

SLACK_AUTHORIZE_URL = "https://slack.com/oauth/v2/authorize"
SLACK_SCOPES = "chat:write,incoming-webhook"
MAX_INTERACTION_BYTES = 256 * 1024

MSG_NOT_OWNER = "Only the site owner can approve this in Beam."
MSG_ALREADY_HANDLED = "This was already handled in Beam."
MSG_UNAVAILABLE = "This is no longer available in Beam."
MSG_EXCLUDED = "This contact's company is on your exclusion list, so it can't be approved."


def _require_enabled() -> None:
    if not settings.slack_approval_enabled:
        raise HTTPException(status_code=404, detail="Not found")


async def _get_connection(db: AsyncSession, site_id: str) -> SlackConnection | None:
    return (
        await db.execute(select(SlackConnection).where(SlackConnection.site_id == site_id))
    ).scalar_one_or_none()


# ── Connection status ────────────────────────────────────


@router.get("/{site_id}/connection", response_model=SlackConnectionStatus)
async def get_connection(
    site_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SlackConnectionStatus:
    _require_enabled()
    await verify_site_access(db, site_id, user, min_role="viewer")
    conn = await _get_connection(db, site_id)
    if conn is None or conn.status == "disconnected":
        return SlackConnectionStatus(connected=False, status="not_connected")
    status = "connected" if conn.status == "connected" else "error"
    return SlackConnectionStatus(
        connected=status == "connected",
        status=status,
        team_name=conn.team_name,
        channel_name=conn.channel_name,
        owner_linked=bool(conn.owner_slack_user_id),
        connected_at=conn.updated_at or conn.created_at,
    )


# ── OAuth: start ─────────────────────────────────────────


@router.post("/{site_id}/connect", response_model=SlackConnectResponse)
async def connect(
    site_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SlackConnectResponse:
    _require_enabled()
    await verify_site_access(db, site_id, user, min_role="owner")
    if not settings.mock_external_apis and not (
        settings.slack_client_id and settings.slack_client_secret and settings.slack_redirect_uri
    ):
        raise HTTPException(status_code=501, detail="Slack is not configured on the server yet.")
    state = uuid.uuid4().hex
    # The state store holds one string: pack the initiating user + site.
    await store_oauth_state(state, f"{user.id}:{site_id}")
    query = urlencode(
        {
            "client_id": settings.slack_client_id or "mock-client-id",
            "scope": SLACK_SCOPES,
            "redirect_uri": settings.slack_redirect_uri,
            "state": state,
        }
    )
    return SlackConnectResponse(authorize_url=f"{SLACK_AUTHORIZE_URL}?{query}")


# ── OAuth: callback (no auth — validated by state) ───────


@router.get("/callback")
async def oauth_callback(
    code: str = "",
    state: str = "",
    error: str = "",
    db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    _require_enabled()
    dest = f"{settings.frontend_url.rstrip('/')}/dashboard/connectors"

    def redirect(outcome: str) -> RedirectResponse:
        return RedirectResponse(f"{dest}?{urlencode({'slack': outcome})}", status_code=302)

    if error or not code:
        logger.info("slack_oauth_denied_or_no_code")
        return redirect("error")
    packed = await validate_oauth_state(state) if state else None
    if not packed or ":" not in packed:
        logger.warning("slack_oauth_state_invalid")
        return redirect("error")
    user_id_str, site_id = packed.split(":", 1)
    try:
        user_id = uuid.UUID(user_id_str)
    except ValueError:
        return redirect("error")

    # The initiating user must still own the site.
    site = (
        await db.execute(select(Site).where(Site.site_id == site_id, Site.user_id == user_id))
    ).scalar_one_or_none()
    if site is None:
        logger.warning("slack_oauth_site_not_owned", site_id=site_id)
        return redirect("error")

    try:
        data = await slack_client.oauth_access(code)
    except Exception as exc:  # noqa: BLE001 — generic redirect, ids-only log
        logger.warning(
            "slack_oauth_exchange_failed",
            site_id=site_id,
            error_type=type(exc).__name__,
            error=getattr(exc, "error", None),
        )
        return redirect("error")

    token = data.get("access_token")
    team = data.get("team") or {}
    hook = data.get("incoming_webhook") or {}
    owner = (data.get("authed_user") or {}).get("id")
    if not token or not team.get("id") or not hook.get("channel_id"):
        logger.warning("slack_oauth_incomplete_response", site_id=site_id)
        return redirect("error")

    conn = await _get_connection(db, site_id)
    if conn is None:
        conn = SlackConnection(id=uuid.uuid4(), site_id=site_id, user_id=user_id)
        db.add(conn)
    conn.user_id = user_id
    conn.team_id = str(team.get("id"))[:32]
    conn.team_name = (team.get("name") or None) and str(team.get("name"))[:255]
    conn.channel_id = str(hook.get("channel_id"))[:32]
    conn.channel_name = (hook.get("channel") or None) and str(hook.get("channel"))[:255]
    conn.bot_user_id = (data.get("bot_user_id") or None) and str(data.get("bot_user_id"))[:32]
    conn.owner_slack_user_id = str(owner)[:32] if owner else None
    conn.access_token = encrypt_token(token)
    conn.status = "connected"
    await db.commit()
    logger.info("slack_connected", site_id=site_id, owner_linked=bool(owner))
    return redirect("connected")


# ── Test message ─────────────────────────────────────────


@router.post("/{site_id}/test", response_model=SlackOkResponse)
async def send_test_message(
    site_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SlackOkResponse:
    _require_enabled()
    await verify_site_access(db, site_id, user)
    conn = await _get_connection(db, site_id)
    if conn is None or conn.status == "disconnected" or not conn.access_token or not conn.channel_id:
        return SlackOkResponse(ok=False)
    from apps.api.services.encryption import decrypt_token

    text = "Beam is connected. New outreach drafts will appear here for approval."
    blocks = [{"type": "section", "text": {"type": "mrkdwn", "text": text}}]
    try:
        await slack_client.post_message(decrypt_token(conn.access_token), conn.channel_id, blocks, text)
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "slack_test_failed",
            site_id=site_id,
            error_type=type(exc).__name__,
            error=getattr(exc, "error", None),
        )
        if isinstance(exc, slack_client.SlackApiError) and exc.error in slack_client.CONNECTION_BROKEN_ERRORS:
            conn.status = "error"
            await db.commit()
        return SlackOkResponse(ok=False)
    if conn.status != "connected":
        conn.status = "connected"
        await db.commit()
    return SlackOkResponse(ok=True)


# ── Disconnect ───────────────────────────────────────────


@router.delete("/{site_id}/connection", response_model=SlackOkResponse)
async def disconnect(
    site_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SlackOkResponse:
    _require_enabled()
    await verify_site_access(db, site_id, user, min_role="owner")
    conn = await _get_connection(db, site_id)
    if conn is not None:
        conn.status = "disconnected"
        conn.access_token = None
        await db.commit()
        logger.info("slack_disconnected", site_id=site_id)
    return SlackOkResponse(ok=True)


# ── Interactivity (Approve / Reject buttons) ─────────────


async def _finish_slack_draft(draft_id: uuid.UUID) -> None:
    """Background: siblings, voice example, send, message update. Own session."""
    try:
        async with _database.async_session() as db:
            draft = (await db.execute(select(Draft).where(Draft.id == draft_id))).scalar_one_or_none()
            if draft is None or draft.status != DraftStatus.approved:
                return
            try:
                await finish_approved_draft(db, draft)
            except Exception as exc:  # noqa: BLE001 — token expired / excluded / send error
                logger.warning(
                    "slack_draft_send_failed",
                    draft_id=str(draft_id),
                    error_type=type(exc).__name__,
                )
    except Exception:
        logger.exception("slack_finish_draft_failed", draft_id=str(draft_id))


def _ephemeral(background_tasks: BackgroundTasks, response_url: str | None, text: str) -> None:
    if response_url:
        background_tasks.add_task(slack_client.post_ephemeral_via_response_url, response_url, text)


def _parse_payload(body: bytes) -> dict | None:
    try:
        form = parse_qs(body.decode("utf-8"), keep_blank_values=True)
        raw = (form.get("payload") or [None])[0]
        payload = json.loads(raw) if raw else None
    except (UnicodeDecodeError, ValueError, TypeError):
        return None
    return payload if isinstance(payload, dict) else None


@router.post("/interactions")
@limiter.limit("120/minute")
async def interactions(
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Slack interactivity endpoint. Must answer within 3 seconds: the atomic
    claim runs inline, the send and the chat.update run after the response."""
    _require_enabled()
    body = await request.body()
    if len(body) > MAX_INTERACTION_BYTES:
        return Response(status_code=413)
    if not slack_client.verify_signature(
        settings.slack_signing_secret,
        request.headers.get("X-Slack-Request-Timestamp"),
        body,
        request.headers.get("X-Slack-Signature"),
    ):
        logger.warning("slack_interaction_bad_signature")
        return Response(status_code=401)

    ok = Response(status_code=200)
    payload = _parse_payload(body)
    if payload is None or payload.get("type") != "block_actions":
        return ok
    actions = payload.get("actions") or []
    action = actions[0] if actions and isinstance(actions[0], dict) else {}
    action_id = action.get("action_id")
    if action_id not in (ACTION_APPROVE, ACTION_REJECT):
        return ok  # e.g. the "Edit in Beam" URL button
    target = parse_action_value(action.get("value"))
    team_id = (payload.get("team") or {}).get("id")
    clicker = (payload.get("user") or {}).get("id")
    response_url = payload.get("response_url")
    if target is None or not team_id:
        return ok

    site_id = target["s"]
    conn = (
        await db.execute(
            select(SlackConnection).where(
                SlackConnection.site_id == site_id,
                SlackConnection.team_id == team_id,
                SlackConnection.status == "connected",
            )
        )
    ).scalar_one_or_none()
    if conn is None:
        logger.info("slack_interaction_no_connection", site_id=site_id)
        return ok
    site_owned = (
        await db.execute(select(Site.id).where(Site.site_id == site_id, Site.user_id == conn.user_id))
    ).scalar_one_or_none()
    if site_owned is None:
        return ok

    if not conn.owner_slack_user_id or clicker != conn.owner_slack_user_id:
        logger.info("slack_interaction_not_owner", site_id=site_id, object_type=target["t"])
        _ephemeral(background_tasks, response_url, MSG_NOT_OWNER)
        return ok

    try:
        object_id = uuid.UUID(target["id"])
    except ValueError:
        return ok

    if target["t"] == OBJECT_DRAFT:
        await _handle_draft(db, background_tasks, conn, object_id, action_id, response_url)
    else:
        await _handle_campaign(db, background_tasks, conn, object_id, action_id, response_url)
    return ok


async def _handle_draft(
    db: AsyncSession,
    background_tasks: BackgroundTasks,
    conn: SlackConnection,
    draft_id: uuid.UUID,
    action_id: str,
    response_url: str | None,
) -> None:
    draft = (
        await db.execute(
            select(Draft).where(
                Draft.id == draft_id,
                Draft.user_id == conn.user_id,
                Draft.site_id == conn.site_id,
            )
        )
    ).scalar_one_or_none()
    if draft is None:
        _ephemeral(background_tasks, response_url, MSG_UNAVAILABLE)
        background_tasks.add_task(slack_notifier.refresh_message_bg, OBJECT_DRAFT, draft_id, "unavailable")
        return

    if action_id == ACTION_APPROVE:
        if settings.company_exclusion_enabled and await draft_is_company_excluded(db, draft):
            _ephemeral(background_tasks, response_url, MSG_EXCLUDED)
            return
        if await claim_draft_for_approval(db, draft, via=VIA_SLACK):
            background_tasks.add_task(_finish_slack_draft, draft.id)
            return
    elif await reject_pending_draft(db, draft):
        background_tasks.add_task(slack_notifier.refresh_message_bg, OBJECT_DRAFT, draft.id, "rejected")
        return

    # Lost the claim: someone (or a retry/double click) already handled it.
    _ephemeral(background_tasks, response_url, MSG_ALREADY_HANDLED)
    if draft.status != DraftStatus.approved:  # approved = a send is in flight; it updates itself
        background_tasks.add_task(
            slack_notifier.refresh_message_bg, OBJECT_DRAFT, draft.id, slack_notifier.draft_outcome(draft.status)
        )


async def _handle_campaign(
    db: AsyncSession,
    background_tasks: BackgroundTasks,
    conn: SlackConnection,
    campaign_id: uuid.UUID,
    action_id: str,
    response_url: str | None,
) -> None:
    campaign = (
        await db.execute(
            select(Campaign).where(Campaign.id == campaign_id, Campaign.site_id == conn.site_id)
        )
    ).scalar_one_or_none()
    if campaign is None:
        _ephemeral(background_tasks, response_url, MSG_UNAVAILABLE)
        background_tasks.add_task(slack_notifier.refresh_message_bg, OBJECT_CAMPAIGN, campaign_id, "unavailable")
        return

    if action_id == ACTION_APPROVE:
        # draft -> approved ONLY. Never starts or sends the campaign.
        if await claim_campaign_approval(db, campaign, via=VIA_SLACK):
            background_tasks.add_task(
                slack_notifier.refresh_message_bg, OBJECT_CAMPAIGN, campaign.id, "campaign_approved"
            )
            return
    elif await archive_draft_campaign(db, campaign):
        background_tasks.add_task(
            slack_notifier.refresh_message_bg, OBJECT_CAMPAIGN, campaign.id, "campaign_archived"
        )
        return

    _ephemeral(background_tasks, response_url, MSG_ALREADY_HANDLED)
    background_tasks.add_task(
        slack_notifier.refresh_message_bg,
        OBJECT_CAMPAIGN,
        campaign.id,
        slack_notifier.campaign_outcome(campaign.status),
    )
