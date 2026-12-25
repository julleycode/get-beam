"""The only writer of per-contact engage memory, and the only maker of its keys.

Gates come first and a blocked contact leaves no trace: no row, no counter, no log.
A contact whose email cannot be found on the site is blocked too, because the
suppression list cannot be checked without one.

X/Twitter only. LinkedIn profiles are stored as URLs, so an erasure request could not
rebuild a LinkedIn key, and a key that cannot be erased must not be written (KG-3).
"""

import uuid
from datetime import datetime, timezone
from typing import NamedTuple

import structlog
from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.models.draft import Draft
from apps.api.models.engage_contact_memory import FACT_KINDS, EngageContactMemory
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.erasure_request import ErasureRequest
from apps.api.models.post import Post
from apps.api.models.social_account import Platform
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.services.identity_signals import _visitor_do_not_resolve
from apps.api.services.pii_crypto import blind_index, email_hash, encrypt_pii
from apps.api.services.suppression import is_email_suppressed_any

logger = structlog.get_logger()

# Shared by the write side and the erasure enqueue. If the two ever spelled the
# platform differently, every erasure would miss and still report "done".
ERASABLE_PLATFORM = Platform.twitter

_BLOCKING_SCOPES = ("do_not_email", "do_not_process", "erased")


class Contact(NamedTuple):
    platform: Platform
    handle: str
    bidx: str


def _clean(handle: str | None) -> str:
    return (handle or "").strip().lstrip("@").lower()


def contact_key(platform: Platform, handle: str | None) -> str | None:
    """Blind index of a social contact, or None when it could not be erased later."""
    clean = _clean(handle)
    if platform != ERASABLE_PLATFORM or not clean:
        return None
    return blind_index(f"{ERASABLE_PLATFORM.value}:{clean}")


async def _was_erased(db: AsyncSession, bidx: str) -> bool:
    """Whether anyone asked to erase this contact. The request row is the tombstone."""
    return (
        await db.execute(
            select(ErasureRequest.id)
            .where(ErasureRequest.author_bidx_list.contains([bidx]))
            .limit(1)
        )
    ).scalar_one_or_none() is not None


async def contact_for_draft(db: AsyncSession, draft_id: uuid.UUID) -> Contact | None:
    """The author of the post a draft replied to. None when off, unknown or erased."""
    if not settings.engage_memory_enabled:
        return None
    row = (
        await db.execute(
            select(Post.platform, Post.author_username)
            .join(Draft, Draft.post_id == Post.id)
            .where(Draft.id == draft_id)
        )
    ).first()
    if row is None:
        return None
    bidx = contact_key(row.platform, row.author_username)
    if bidx is None or await _was_erased(db, bidx):
        return None
    return Contact(row.platform, row.author_username, bidx)


async def _permitted_email(
    db: AsyncSession, site_id: str, platform: Platform, handle: str
) -> str | None:
    """The contact's email on this site, or None when memory may not be kept."""
    bidx = contact_key(platform, handle)
    rows = (
        await db.execute(
            select(
                EnrichmentProfile.twitter_handle,
                IdentifiedVisitor.email,
                Visitor.do_not_resolve,
            )
            .outerjoin(
                IdentifiedVisitor,
                and_(
                    IdentifiedVisitor.site_id == EnrichmentProfile.site_id,
                    IdentifiedVisitor.visitor_id == EnrichmentProfile.visitor_id,
                ),
            )
            .outerjoin(
                Visitor,
                and_(
                    Visitor.site_id == EnrichmentProfile.site_id,
                    Visitor.visitor_id == EnrichmentProfile.visitor_id,
                ),
            )
            .where(
                EnrichmentProfile.site_id == site_id,
                EnrichmentProfile.twitter_handle.icontains(
                    _clean(handle), autoescape=True
                ),
            )
        )
    ).all()
    matches = [r for r in rows if contact_key(platform, r.twitter_handle) == bidx]
    # The handle column is not unique: more than one match means we cannot tell
    # whose opt-outs apply.
    if len(matches) != 1:
        return None
    _, email, held = matches[0]
    if not email or held is not False:
        return None
    if await is_email_suppressed_any(db, email, _BLOCKING_SCOPES):
        return None
    if await _visitor_do_not_resolve(db, email):
        return None
    return email


async def record_engage_outcome(
    db: AsyncSession,
    *,
    site_id: str | None,
    platform: Platform,
    author_identifier: str,
    fact_kind: str,
    observed_at: datetime | None = None,
) -> bool:
    """Count one outcome against a contact. True when a row was written.

    Never raises; the savepoint keeps a failure here from losing the caller's own
    outcome row. The caller commits.
    """
    if not settings.engage_memory_enabled or not site_id or fact_kind not in FACT_KINDS:
        return False
    try:
        bidx = contact_key(platform, author_identifier)
        if bidx is None:
            return False
        async with db.begin_nested():
            if await _was_erased(db, bidx):
                return False
            email = await _permitted_email(db, site_id, platform, author_identifier)
            if email is None:
                return False
            stmt = pg_insert(EngageContactMemory).values(
                id=uuid.uuid4(),
                site_id=site_id,
                platform=platform,
                author_bidx=bidx,
                handle_ciphertext=encrypt_pii(author_identifier),
                email_bidx=email_hash(email),
                fact_kind=fact_kind,
                fact_count=1,
                last_observed_at=observed_at or datetime.now(timezone.utc),
            )
            await db.execute(
                stmt.on_conflict_do_update(
                    index_elements=["site_id", "platform", "author_bidx", "fact_kind"],
                    set_={
                        "fact_count": EngageContactMemory.fact_count + 1,
                        "email_bidx": stmt.excluded.email_bidx,
                        "last_observed_at": func.greatest(
                            EngageContactMemory.last_observed_at,
                            stmt.excluded.last_observed_at,
                        ),
                        "updated_at": func.now(),
                    },
                )
            )
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("engage_memory_write_failed", error_type=type(exc).__name__)
        return False
