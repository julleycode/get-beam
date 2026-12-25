"""Ask Hunter whether a mailbox exists.

Only published field names are used, from excerpts of Hunter's documentation; no
live answer has been seen. ``GET /v2/email-verifier``:

- ``data.status`` (text): valid, invalid, accept_all, webmail, disposable, unknown.
  ``data.result`` is deprecated and never read.
- ``data.verification.date`` (text): when Hunter last checked, up to a month ago.
- HTTP 202: still checking. One credit per call.
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import httpx
import structlog

from apps.api.config import settings
from apps.api.services.daily_cap import claim_daily_call

logger = structlog.get_logger()

# httpx logs every request line at INFO, and here it holds the address and the key.
logging.getLogger("httpx").setLevel(logging.WARNING)

_URL = "https://api.hunter.io/v2/email-verifier"
_TIMEOUT_S = 25.0
_ATTEMPTS = 2

# Hunter's word -> (Beam's status, reason). Only a definite "invalid" is invalid.
_STATUSES: dict[str, tuple[str, str | None]] = {
    "valid": ("valid", None),
    "invalid": ("invalid", "provider_invalid"),
    "accept_all": ("catch_all", None),
    "webmail": ("unknown", "webmail_unconfirmed"),
    "disposable": ("unknown", "disposable_domain"),
}


@dataclass(frozen=True)
class ProviderAnswer:
    status: str
    reason: str | None = None
    # When the answer was true, if the provider said.
    checked_at: datetime | None = None


_UNAVAILABLE = ProviderAnswer("unknown", "provider_unavailable")


async def verify(email: str) -> ProviderAnswer | None:
    """The provider's answer, or None when it was not asked: switched off, no key,
    or today's cap is spent. Every request sent takes one from the cap."""
    if not settings.email_verify_provider_enabled:
        return None
    if settings.mock_external_apis:
        return ProviderAnswer("valid")
    if not settings.hunter_api_key:
        return None

    for attempt in range(_ATTEMPTS):
        if not await claim_daily_call("email_verify", settings.email_verify_daily_cap):
            return _UNAVAILABLE if attempt else None
        if attempt:
            await asyncio.sleep(1)
        # The type and status only: an httpx error can repeat the URL.
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT_S) as client:
                resp = await client.get(
                    _URL, params={"email": email, "api_key": settings.hunter_api_key}
                )
        except httpx.HTTPError as exc:
            logger.warning("email_verify_provider_error", error_type=type(exc).__name__)
            continue
        if resp.status_code == 202:
            return ProviderAnswer("unknown", "provider_pending")
        if resp.status_code == 200:
            return _read(resp)
        logger.warning("email_verify_provider_error", status=resp.status_code)
        if resp.status_code < 500:
            break
    return _UNAVAILABLE


def _read(resp: httpx.Response) -> ProviderAnswer:
    try:
        body = resp.json()
    except ValueError:
        body = None
    data = body.get("data") if isinstance(body, dict) else None
    if not isinstance(data, dict):
        logger.warning("email_verify_provider_error", error_type="unreadable")
        return _UNAVAILABLE
    said = data.get("status")
    if not isinstance(said, str):
        logger.warning("email_verify_unmapped_response", response_keys=sorted(data)[:25])
        said = ""
    status, reason = _STATUSES.get(said, ("unknown", "provider_unknown"))
    return ProviderAnswer(status, reason, _date(data.get("verification")))


def _date(verification: Any) -> datetime | None:
    raw = verification.get("date") if isinstance(verification, dict) else None
    if not isinstance(raw, str):
        return None
    try:
        when = datetime.fromisoformat(raw.strip().removesuffix(" UTC"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return min(when, datetime.now(timezone.utc))
