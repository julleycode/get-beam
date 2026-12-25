"""Email click-tracking redirect — the ESP-compatible, day-zero de-anon link.

A customer drops a Beam link into their OWN ESP emails (Klaviyo/Mailchimp/etc.)
with a per-recipient token merge field:

    https://api.getbeam.fyi/c/{site_id}?t={{ beam_token }}&u=https://theirsite.com/x

A recipient click hits this endpoint on the REAL device (residential IP, and —
unlike an email OPEN — not proxied by Apple Mail Privacy), so we bind their email
to their Beam visitor cookie and then 302 to the destination. When they next land
on the Beam-pixel'd site, the durable _rta_svid cookie set here reconciles them
(own-data P1) and the resolver picks up the captured email for free.

PII-safe: the token is the Fernet-encrypted email (opaque) — the plaintext email
never appears in the URL. Open-redirect-safe: only ever redirects to the site's
own host, never a foreign domain.
"""
from urllib.parse import urlsplit

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models.database import get_db
from apps.api.models.site import Site
from apps.api.models.visitor_email import VisitorEmail, mark_verified
from apps.api.services.link_decorator import decode_bid
from apps.api.services.rate_limiter import limiter

router = APIRouter()
logger = structlog.get_logger()


def _bare_host(netloc: str) -> str:
    """Lowercased host from a URL netloc, minus userinfo/port and a www. prefix."""
    h = netloc.lower().split("@")[-1].split(":")[0]
    return h[4:] if h.startswith("www.") else h


def build_click_url(
    api_base: str,
    site_id: str,
    dest_url: str,
    email: str,
    cta_type: str | None = None,
    campaign_id: str | None = None,
    touchpoint_id: str | None = None,
) -> str:
    """Build one recipient's Beam click-tracking link. The email is carried as the
    opaque Fernet _bid token (never plaintext). The customer imports these per-
    recipient links (or the token as an ESP profile property) into their ESP.

    Optional ``cta_type`` / ``campaign_id`` / ``touchpoint_id`` add ``ct=`` /
    ``cid=`` / ``tp=`` (signal-creative-cta). With all three None the output is
    byte-identical to before."""
    from urllib.parse import quote

    from apps.api.services.link_decorator import generate_bid

    token = generate_bid(email)
    url = f"{api_base.rstrip('/')}/c/{site_id}?t={token}&u={quote(dest_url, safe='')}"
    if cta_type:
        url += f"&ct={quote(cta_type, safe='')}"
    if campaign_id:
        url += f"&cid={quote(campaign_id, safe='')}"
    if touchpoint_id:
        url += f"&tp={quote(touchpoint_id, safe='')}"
    return url


def _parse_uuid(value: str | None):
    import uuid

    if not value:
        return None
    try:
        return uuid.UUID(value)
    except (ValueError, AttributeError, TypeError):
        return None


async def _cta_destination(
    db: AsyncSession,
    site_id: str,
    site_url: str,
    cta,
    campaign_id,
    touchpoint_id,
    email: str | None,
    legacy_dest: str,
) -> str:
    """Flag-ON + valid ``ct`` only. Records one cta_click_events row, then
    returns the owner-STORED URL for that type (never a query-string URL),
    falling back to the legacy ``safe_dest(u)`` target when there is none."""
    from datetime import datetime, timezone

    from sqlalchemy import update

    from apps.api.models.campaign import Campaign, CampaignTouchpoint
    from apps.api.models.cta_click_event import CtaClickEvent
    from apps.api.services.signal_angle import SITE_HOST_CTA_TYPES, cta_url

    try:
        db.add(CtaClickEvent(site_id=site_id, cta_type=cta.value, campaign_id=campaign_id))
        await db.commit()
        logger.info("cta_click_recorded", site_id=site_id, cta_type=cta.value)
    except Exception as exc:
        await db.rollback()
        logger.warning("cta_click_record_failed", site_id=site_id, error=str(exc))

    row = (
        await db.execute(
            select(Site.cta_config, Site.booking_url).where(Site.site_id == site_id)
        )
    ).first()
    stored = cta_url(row[0] if row else None, cta, row[1] if row else None)
    if not stored:
        return legacy_dest
    is_site_host = cta in SITE_HOST_CTA_TYPES
    if is_site_host and safe_dest(stored, site_url) != stored:
        return legacy_dest

    tp_valid = False
    if touchpoint_id is not None:
        try:
            site_campaign_ids = select(Campaign.id).where(Campaign.site_id == site_id)
            tp_valid = (
                await db.execute(
                    select(CampaignTouchpoint.id).where(
                        CampaignTouchpoint.id == touchpoint_id,
                        CampaignTouchpoint.campaign_id.in_(site_campaign_ids),
                    )
                )
            ).scalar_one_or_none() is not None
            if tp_valid:
                await db.execute(
                    update(CampaignTouchpoint)
                    .where(
                        CampaignTouchpoint.id == touchpoint_id,
                        CampaignTouchpoint.clicked_at.is_(None),
                    )
                    .values(clicked_at=datetime.now(timezone.utc).replace(tzinfo=None))
                )
                await db.commit()
        except Exception as exc:
            await db.rollback()
            tp_valid = False
            logger.warning("cta_click_tp_stamp_failed", site_id=site_id, error=str(exc))

    # Restore the _bid/_tp params decorate_links would have added — only on the
    # site's own host, so the encrypted token never leaks cross-domain.
    if is_site_host and email:
        from apps.api.services.link_decorator import decorate_links

        return decorate_links(
            stored,
            email,
            urlsplit(site_url).netloc,
            touchpoint_id=str(touchpoint_id) if tp_valid else None,
        )
    if is_site_host and tp_valid:
        return stored + ("&" if "?" in stored else "?") + f"_tp={touchpoint_id}"
    return stored


def svid_cookie_name(site_id: str) -> str:
    """Per-site durable cookie name — must match events.py so a click and a pixel
    visit share the same _rta_svid and reconcile (own-data P1)."""
    return "_rta_svid_" + "".join(c for c in site_id if c.isalnum() or c == "_")


def safe_dest(dest: str, site_url: str) -> str:
    """Return `dest` only if it's an http(s) URL on the site's own host (or a
    subdomain); otherwise fall back to the site homepage. Prevents Beam from being
    turned into an open redirector / phishing hop."""
    if not (dest.startswith("https://") or dest.startswith("http://")):
        return site_url
    # Browsers treat backslash as '/' in the authority (WHATWG URL) but Python's
    # urlsplit does not — a parser differential that would let
    # "https://evil.com\.acme.com" pass the host check below. Reject any backslash,
    # whitespace, or control char so the parser can't disagree with the browser.
    if any(c in dest for c in "\\ \t\n\r") or any(ord(c) < 0x20 for c in dest):
        return site_url
    site_host = _bare_host(urlsplit(site_url).netloc)
    dest_host = _bare_host(urlsplit(dest).netloc)
    if site_host and dest_host and (dest_host == site_host or dest_host.endswith("." + site_host)):
        return dest
    return site_url


@router.get("/{site_id}")
@limiter.limit("120/minute")
async def click_redirect(
    site_id: str, request: Request, db: AsyncSession = Depends(get_db)
) -> RedirectResponse:
    site_url = (
        await db.execute(select(Site.url).where(Site.site_id == site_id))
    ).scalar_one_or_none()
    if not site_url:
        raise HTTPException(status_code=404, detail="Unknown site")

    dest = safe_dest(request.query_params.get("u") or "", site_url)

    token = request.query_params.get("t")
    email = decode_bid(token) if token else None
    email = email.strip().lower() if email else None
    if email and "@" not in email:
        email = None

    # Structured CTA click (signal-creative-cta). Honored ONLY with the flag ON
    # and a valid ct — otherwise ct/cid/tp are ignored and the query sequence is
    # byte-identical to the legacy path.
    from apps.api.config import settings

    if settings.cta_types_enabled:
        from apps.api.services.signal_angle import parse_cta_type

        cta = parse_cta_type(request.query_params.get("ct"))
        if cta is not None:
            dest = await _cta_destination(
                db,
                site_id,
                site_url,
                cta,
                _parse_uuid(request.query_params.get("cid")),
                _parse_uuid(request.query_params.get("tp")),
                email,
                dest,
            )

    # Bind the recipient's email to their Beam visitor. Reuse the durable per-site
    # cookie (P1): if they visited the pixel'd site before, we already know their
    # visitor_id. Otherwise, with a valid email, derive a STABLE per-email id (not
    # a fresh uuid) so a forwarded link replayed cookielessly dedupes on the unique
    # constraint instead of inserting a new row each time — and set it as the cookie
    # so the later pixel visit reconciles this person.
    cookie_name = svid_cookie_name(site_id)
    cookie_vid = request.cookies.get(cookie_name)
    visitor_id = cookie_vid
    if email and not visitor_id:
        from apps.api.services.pii_crypto import email_hash

        visitor_id = "ec" + email_hash(email)[:30]

    if email and visitor_id:
        try:
            from apps.api.services.pii_crypto import email_hash, encrypt_pii

            await db.execute(
                mark_verified(
                    pg_insert(VisitorEmail).values(
                        site_id=site_id,
                        visitor_id=visitor_id,
                        email=email,
                        source="email_click",
                        server_verified=True,
                        email_ciphertext=encrypt_pii(email),
                        email_bidx=email_hash(email),
                    )
                )
            )
            await db.commit()
            logger.info(
                "email_click_captured",
                site_id=site_id,
                visitor_id=visitor_id[:8],
                email_domain=email.split("@")[-1],
            )
        except Exception as exc:
            logger.warning("email_click_capture_failed", error=str(exc))

    resp = RedirectResponse(url=dest, status_code=302)
    # Set the durable cookie only when we minted an id (no prior cookie + a valid
    # email); a bare/invalid click just redirects with no state.
    if not cookie_vid and visitor_id:
        resp.set_cookie(
            key=cookie_name,
            value=visitor_id,
            max_age=365 * 86400,
            httponly=True,
            secure=True,
            samesite="none",
            path="/",
        )
    return resp
