"""The only writer of per-contact engage memory, and the only maker of its keys.

Gates come first and a blocked contact leaves no trace: no row, no counter, no log.
A contact whose email cannot be found on the site is blocked too, because the
suppression list cannot be checked without one.

X/Twitter only. LinkedIn profiles are stored as URLs, so an erasure request could not
rebuild a LinkedIn key, and a key that cannot be erased must not be written (KG-3).

Racing the erasure sweep. Checking "was this contact erased?" and then writing is only
safe if no erasure can finish in between. So a producer takes a SHARED transaction lock
on the contact before checking and keeps it until its caller commits, and the sweep
takes the same lock EXCLUSIVELY before it deletes:

- the producer got it first: the sweep waits for that commit, and only then looks for
  rows, so it removes what the producer wrote;
- the sweep got it first: the producer does not wait. The contact is being erased right
  now, so "no key" is already the right answer. Public ingest therefore never blocks on
  a sweep, and producers, which never wait, cannot deadlock.

This relies on READ COMMITTED (the engine default): each statement sees what was
committed before it started, so lock and check MUST stay separate statements.
"""

import uuid
from datetime import datetime, timezone
from typing import NamedTuple

import structlog
from sqlalchemy import and_, func, select, union_all
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.models.draft import Draft
from apps.api.models.engage_contact_memory import FACT_KINDS, EngageContactMemory
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.erasure_request import ErasureRequest
from apps.api.models.post import Post
from apps.api.models.social_account import Platform
from apps.api.models.suppression import SuppressionEntry
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.models.visitor_email import VisitorEmail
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


def _contact_lock_id(key: str):
    return func.hashtextextended(key, 0)


async def _try_hold_contact(db: AsyncSession, key: str) -> bool:
    """Keep the sweep off this contact until the caller's transaction ends.

    ``key`` is a contact or an email blind index. False means a sweep holds the
    contact or is queued for it.
    """
    return bool(
        (
            await db.execute(
                select(func.pg_try_advisory_xact_lock_shared(_contact_lock_id(key)))
            )
        ).scalar()
    )


async def lock_contacts_for_erasure(db: AsyncSession, keys: list[str]) -> None:
    """Wait for every producer writing about these contacts, and block new ones.

    Sorted, so two sweeps with overlapping keys queue up instead of deadlocking.
    """
    for key in sorted(set(keys)):
        await db.execute(select(func.pg_advisory_xact_lock(_contact_lock_id(key))))


def visitors_by_email():
    """(site_id, visitor_id, email_bidx) for every address held for a visitor."""
    return union_all(
        *(
            select(m.site_id, m.visitor_id, m.email_bidx).where(
                m.email_bidx.isnot(None)
            )
            for m in (IdentifiedVisitor, VisitorEmail)
        )
    ).subquery()


async def _linked_to_erased_email(db: AsyncSession, handle: str | None) -> bool:
    """Does any site's enrichment tie this handle to an erased email?

    Covers an erasure whose request does not name the handle: before the sweep has
    run, or when the enrichment arrived after it did. A handle can be shared (a
    company account). One erased person behind it is enough to refuse the key for all
    of them, because the key cannot tell them apart.
    """
    linked = visitors_by_email()
    stored = func.lower(func.ltrim(func.btrim(EnrichmentProfile.twitter_handle), "@"))
    return (
        await db.execute(
            select(SuppressionEntry.id)
            .join(linked, linked.c.email_bidx == SuppressionEntry.email_hash)
            .join(
                EnrichmentProfile,
                and_(
                    EnrichmentProfile.site_id == linked.c.site_id,
                    EnrichmentProfile.visitor_id == linked.c.visitor_id,
                ),
            )
            .where(
                SuppressionEntry.scope.in_(("erased", "all")),
                stored == _clean(handle),
            )
            .limit(1)
        )
    ).scalar_one_or_none() is not None


async def _was_erased(db: AsyncSession, bidx: str) -> bool:
    """Whether anyone asked to erase this contact. The request row is the tombstone."""
    return (
        await db.execute(
            select(ErasureRequest.id)
            .where(ErasureRequest.author_bidx_list.contains([bidx]))
            .limit(1)
        )
    ).scalar_one_or_none() is not None


async def _may_key(db: AsyncSession, handle: str | None, bidx: str) -> bool:
    """Whether a key for this contact may be stored. True also takes the lock."""
    return (
        await _try_hold_contact(db, bidx)
        and not await _was_erased(db, bidx)
        and not await _linked_to_erased_email(db, handle)
    )


async def contact_for_draft(db: AsyncSession, draft_id: uuid.UUID) -> Contact | None:
    """The author of the post a draft replied to. None when off, unknown or erased.

    A returned contact stays locked against the erasure sweep until the caller
    commits, so write the outcome in the same transaction.
    """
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
    if bidx is None or not await _may_key(db, row.author_username, bidx):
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
    # The row is also keyed by email, and the sweep may know only that. Before the
    # suppression check, so no erasure can complete in between.
    if not await _try_hold_contact(db, email_hash(email)):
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
            if not await _may_key(db, author_identifier, bidx):
                return False
            email = await _permitted_email(db, site_id, platform, author_identifier)
            if email is None:
                return False
            # Without a usable key encrypt_pii returns its input unchanged, which
            # here would store the handle in the clear.
            ciphertext = encrypt_pii(author_identifier)
            if not ciphertext or ciphertext == author_identifier:
                return False
            stmt = pg_insert(EngageContactMemory).values(
                id=uuid.uuid4(),
                site_id=site_id,
                platform=platform,
                author_bidx=bidx,
                handle_ciphertext=ciphertext,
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
