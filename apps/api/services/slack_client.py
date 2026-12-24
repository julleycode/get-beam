"""Thin async Slack Web API client (raw httpx, no slack_sdk dependency).

Every call has a 10s timeout and retries transient failures (timeouts,
connection errors, HTTP 429/5xx) with exponential backoff, the same policy as
services/crm/base.py. Slack reports most errors as HTTP 200 with
``{"ok": false, "error": "..."}``; those raise :class:`SlackApiError` and are not
retried.

Logging: ids and Slack error codes only — never tokens, message text, names or
emails.

``settings.mock_external_apis`` short-circuits every call here with deterministic
fakes so dev/test/demo run keyless.
"""

import hashlib
import hmac
import time
from typing import Any
from urllib.parse import urlsplit

import httpx
import structlog
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from apps.api.config import settings

logger = structlog.get_logger()

SLACK_API = "https://slack.com/api"
HTTP_TIMEOUT = 10.0
_TRANSIENT_STATUSES = {429, 500, 502, 503, 504}

# Deterministic fakes for mock mode.
MOCK_TEAM_ID = "TMOCK00001"
MOCK_TEAM_NAME = "Mock Workspace"
MOCK_CHANNEL_ID = "CMOCK00001"
MOCK_CHANNEL_NAME = "#beam-approvals"
MOCK_BOT_USER_ID = "UBOTMOCK01"
MOCK_OWNER_USER_ID = "UOWNERMOCK"
MOCK_TS = "1700000000.000100"

# Slack errors that mean the connection itself is broken (reconnect needed).
CONNECTION_BROKEN_ERRORS = {
    "invalid_auth",
    "not_authed",
    "token_revoked",
    "token_expired",
    "account_inactive",
    "channel_not_found",
    "not_in_channel",
    "is_archived",
    "missing_scope",
}


class SlackApiError(Exception):
    """Slack answered ``ok: false``. ``error`` is Slack's error code."""

    def __init__(self, error: str) -> None:
        self.error = error
        super().__init__(error)


def _is_transient(exc: BaseException) -> bool:
    if isinstance(exc, (httpx.TimeoutException, httpx.TransportError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in _TRANSIENT_STATUSES
    return False


_retry = retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=8),
    retry=retry_if_exception(_is_transient),
    reraise=True,
)


@_retry
async def _call(method: str, *, token: str | None = None, json: dict | None = None,
                data: dict | None = None) -> dict[str, Any]:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as client:
        resp = await client.post(f"{SLACK_API}/{method}", headers=headers, json=json, data=data)
    resp.raise_for_status()
    body = resp.json()
    if not body.get("ok"):
        error = str(body.get("error") or "unknown_error")
        logger.warning("slack_api_error", method=method, error=error)
        raise SlackApiError(error)
    return body


async def oauth_access(code: str) -> dict[str, Any]:
    """Exchange an OAuth code (oauth.v2.access). Returns Slack's response body."""
    if settings.mock_external_apis:
        return {
            "ok": True,
            "access_token": "xoxb-mock-token",
            "bot_user_id": MOCK_BOT_USER_ID,
            "team": {"id": MOCK_TEAM_ID, "name": MOCK_TEAM_NAME},
            "authed_user": {"id": MOCK_OWNER_USER_ID},
            "incoming_webhook": {"channel": MOCK_CHANNEL_NAME, "channel_id": MOCK_CHANNEL_ID},
        }
    return await _call(
        "oauth.v2.access",
        data={
            "client_id": settings.slack_client_id,
            "client_secret": settings.slack_client_secret,
            "code": code,
            "redirect_uri": settings.slack_redirect_uri,
        },
    )


async def post_message(token: str, channel: str, blocks: list[dict], text: str) -> dict[str, Any]:
    """chat.postMessage. Returns ``{"ok", "channel", "ts"}``."""
    if settings.mock_external_apis:
        return {"ok": True, "channel": channel, "ts": MOCK_TS}
    body = await _call(
        "chat.postMessage",
        token=token,
        json={
            "channel": channel,
            "blocks": blocks,
            "text": text,
            # Visitor text can contain URLs; never let Slack fetch them.
            "unfurl_links": False,
            "unfurl_media": False,
        },
    )
    logger.info("slack_message_posted", channel=channel)
    return body


async def update_message(token: str, channel: str, ts: str, blocks: list[dict], text: str) -> dict[str, Any]:
    """chat.update an existing message."""
    if settings.mock_external_apis:
        return {"ok": True, "channel": channel, "ts": ts}
    body = await _call(
        "chat.update",
        token=token,
        json={"channel": channel, "ts": ts, "blocks": blocks, "text": text},
    )
    logger.info("slack_message_updated", channel=channel)
    return body


def is_slack_response_url(url: str) -> bool:
    """Only ever POST to Slack's own response_url host (no SSRF via payload)."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme == "https" and parts.hostname == "hooks.slack.com"


async def post_ephemeral_via_response_url(url: str, text: str) -> bool:
    """Reply only to the clicking user. Returns False (and logs) on failure."""
    if not is_slack_response_url(url):
        logger.warning("slack_response_url_rejected")
        return False
    if settings.mock_external_apis:
        return True
    try:
        await _post_response_url(url, text)
        return True
    except Exception as exc:  # noqa: BLE001 — best-effort UX reply
        logger.warning("slack_ephemeral_failed", error_type=type(exc).__name__)
        return False


@_retry
async def _post_response_url(url: str, text: str) -> None:
    async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as client:
        resp = await client.post(
            url,
            json={"response_type": "ephemeral", "replace_original": False, "text": text},
        )
    resp.raise_for_status()


# ── Request signing (interactivity endpoint) ─────────────

SIGNATURE_MAX_AGE_SECONDS = 300


def verify_signature(
    signing_secret: str,
    timestamp: str | None,
    body: bytes,
    signature: str | None,
    *,
    now: float | None = None,
) -> bool:
    """Slack v0 request signature check, with a 5-minute replay window.

    ``v0=`` + hex(HMAC-SHA256(signing_secret, "v0:{timestamp}:{raw body}")),
    compared in constant time. Missing secret/headers, a non-numeric or stale
    timestamp, or a mismatch all return False.
    """
    if not signing_secret or not timestamp or not signature:
        return False
    try:
        ts = int(timestamp)
    except (TypeError, ValueError):
        return False
    current = time.time() if now is None else now
    if abs(current - ts) > SIGNATURE_MAX_AGE_SECONDS:
        return False
    base = b"v0:" + timestamp.encode() + b":" + body
    expected = "v0=" + hmac.new(signing_secret.encode(), base, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
