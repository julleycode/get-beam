"""The single write path for engagement outcomes and per-contact memory (Phase 2).

``record_engage_outcome()`` is what every producer of an outcome calls (reply-back
sweep, metrics poller, ingest attribution). It writes two things with
deliberately different rules:

1. The **outcome row** — Beam's own fact about its own post. Not gated here; the
   producers already sit behind ``engage_outcome_capture_enabled``.
2. **Memory about the contact** — PII, so it is written only when
   ``engage_memory_enabled`` is ON and every privacy gate passes. Any failed gate
   is a silent skip that leaves no trace: no row, no counter, no log line.

``engage_outcomes.contact_bidx`` sits between the two: it is derived from the
contact's handle, so it is minted only while memory is ON and never for someone
who has asked to be erased. Otherwise the outcome row is kept with a NULL key.
Existing rows are never backfilled.

**One derivation.** ``derive_author_bidx`` is used by this module AND by the
erasure enqueue path (``graph_erasure._collect_match_keys``). A second spelling
would make every erasure silently match nothing while still reporting ``done``.

**X/Twitter only (KG-3).** No other platform stores a handle on the enrichment
profile, so a key minted for one could never be erased. Those contacts get no key.

**Known limit (KG-1).** Handles are mutable; see ``models/engage_contact_memory``.
"""

import uuid
from datetime import datetime, timezone
from typing import Optional

import structlog
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.models.draft import Draft
from apps.api.models.engage_contact_memory import FACT_KINDS, EngageContactMemory
from apps.api.models.engage_outcome import record_outcome
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.erasure_request import ErasureRequest
from apps.api.models.post import Post
from apps.api.models.social_account import Platform
from apps.api.models.visitor import IdentifiedVisitor
from apps.api.services.identity_signals import _visitor_do_not_resolve
from apps.api.services.pii_crypto import blind_index, email_hash, encrypt_pii
from apps.api.services.suppression import is_email_suppressed_any

logger = structlog.get_logger()

# The one platform whose contacts can be keyed AND erased. The erasure side
# imports this constant; the literal is never spelled a second time.
ERASABLE_PLATFORM = Platform.twitter

# "erased" is mandatory: an erased person must never re-accrue memory.
_BLOCKING_SCOPES: tuple[str, ...] = ("do_not_email", "do_not_process", "erased")


def normalize_handle(handle: Optional[str]) -> str:
    """Canonical handle: no surrounding space, no leading ``@``, lower-case.

    X handles are case-insensitive and the two sources disagree on form
    (``Post.author_username`` vs a provider-supplied ``twitter_handle``).
    """
    return (handle or "").strip().lstrip("@").lower()


def derive_author_bidx(
    platform: Optional[Platform], handle: Optional[str]
) -> Optional[str]:
    """Blind index of a social contact, or None when it could not be erased later."""
    norm = normalize_handle(handle)
    if platform != ERASABLE_PLATFORM or not norm:
        return None
    return blind_index(f"{ERASABLE_PLATFORM.value}:{norm}")


async def _erasure_requested(db: AsyncSession, author_bidx: str) -> bool:
    """Has an erasure request ever named this contact? Any status counts.

    Without this, the next metrics poll on the same reply would re-mint the key
    the erasure sweep just removed.
    """
    return (
        await db.execute(
            select(ErasureRequest.id)
            .where(ErasureRequest.author_bidx_list.contains([author_bidx]))
            .limit(1)
        )
    ).scalar_one_or_none() is not None


async def _contact_email(
    db: AsyncSession, site_id: str, handle: str
) -> Optional[str]:
    """Resolve a contact to the email of a visitor on THIS site, or None.

    ``twitter_handle`` is not unique, so anything but exactly one match is
    unresolvable — never "pick the first".
    """
    rows = (
        await db.execute(
            select(IdentifiedVisitor.email)
            .join(
                EnrichmentProfile,
                (EnrichmentProfile.site_id == IdentifiedVisitor.site_id)
                & (EnrichmentProfile.visitor_id == IdentifiedVisitor.visitor_id),
            )
            .where(
                EnrichmentProfile.site_id == site_id,
                func.lower(
                    func.ltrim(func.btrim(EnrichmentProfile.twitter_handle), "@")
                )
                == normalize_handle(handle),
            )
            .limit(2)
        )
    ).scalars().all()
    return rows[0] if len(rows) == 1 and rows[0] else None


async def _remember_contact(
    db: AsyncSession,
    *,
    site_id: str,
    handle: str,
    author_bidx: str,
    fact_kind: str,
    observed_at: datetime,
) -> bool:
    """Write one memory fact if every gate passes. Never raises, never half-writes.

    Runs in a SAVEPOINT so a failure here cannot cost the caller its outcome row.
    An error while evaluating a gate means the gate did not pass.
    """
    try:
        async with db.begin_nested():
            email = await _contact_email(db, site_id, handle)
            if not email:
                # Most social contacts. Suppression cannot be evaluated without
                # an address, so fail closed (documented coverage limit).
                return False
            if await is_email_suppressed_any(db, email, _BLOCKING_SCOPES):
                return False
            if await _visitor_do_not_resolve(db, email):
                return False

            # Without a usable key encrypt_pii returns its input unchanged. Other
            # callers rely on that; here it would store the handle in the clear.
            plain = normalize_handle(handle)
            ciphertext = encrypt_pii(plain)
            if not ciphertext or ciphertext == plain:
                return False

            stmt = pg_insert(EngageContactMemory).values(
                id=uuid.uuid4(),
                site_id=site_id,
                platform=ERASABLE_PLATFORM,
                author_bidx=author_bidx,
                handle_ciphertext=ciphertext,
                email_bidx=email_hash(email),
                fact_kind=fact_kind,
                observation_count=1,
                last_observed_at=observed_at,
            )
            await db.execute(
                stmt.on_conflict_do_update(
                    index_elements=["site_id", "platform", "author_bidx", "fact_kind"],
                    set_={
                        "observation_count": EngageContactMemory.observation_count + 1,
                        "last_observed_at": func.greatest(
                            EngageContactMemory.last_observed_at,
                            stmt.excluded.last_observed_at,
                        ),
                        "email_bidx": stmt.excluded.email_bidx,
                        "updated_at": func.now(),
                    },
                )
            )
        return True
    except Exception as exc:  # noqa: BLE001
        # The TYPE only: a driver message can echo the row back.
        logger.warning("engage_memory_write_failed", error_type=type(exc).__name__)
        return False


async def _mintable_author_bidx(
    db: AsyncSession, platform: Optional[Platform], handle: Optional[str]
) -> Optional[str]:
    """The contact key, or None when it may not be stored. Never raises."""
    try:
        author_bidx = derive_author_bidx(platform, handle)
        if author_bidx is None:
            return None
        async with db.begin_nested():
            return None if await _erasure_requested(db, author_bidx) else author_bidx
    except Exception as exc:  # noqa: BLE001 — cannot prove it is allowed, so refuse
        logger.warning("engage_contact_key_failed", error_type=type(exc).__name__)
        return None


async def record_engage_outcome(
    db: AsyncSession,
    *,
    draft_id: uuid.UUID,
    site_id: Optional[str],
    outcome_type: str,
    platform_comment_id: Optional[str] = None,
    platform_ref: Optional[str] = None,
    counts: Optional[dict[str, Optional[int]]] = None,
    strategy: Optional[str] = None,
    observed_at: Optional[datetime] = None,
) -> bool:
    """Record one outcome, plus contact memory when allowed. Does not commit.

    Returns what ``record_outcome`` returns — whether the OUTCOME row was written
    — so producers keep an accurate count. A blocked memory write is silent by
    design and is not reported. Raises only what ``record_outcome`` raises.
    """
    handle: Optional[str] = None
    author_bidx: Optional[str] = None
    # The ingest producer does not know the strategy; without it the row belongs
    # to no playbook and attributed visits never count.
    if strategy is None or settings.engage_memory_enabled:
        row = (
            await db.execute(
                select(Draft.strategy, Post.platform, Post.author_username)
                .outerjoin(Post, Draft.post_id == Post.id)
                .where(Draft.id == draft_id)
            )
        ).first()
        if row is not None:
            strategy = strategy or row[0]
            # NULL-site rows are excluded from every aggregate, so a contact key
            # on one would be PII held for no purpose.
            if settings.engage_memory_enabled and site_id:
                handle = row[2]
                author_bidx = await _mintable_author_bidx(db, row[1], handle)

    written = await record_outcome(
        db,
        draft_id=draft_id,
        site_id=site_id,
        outcome_type=outcome_type,
        platform_comment_id=platform_comment_id,
        platform_ref=platform_ref,
        counts=counts,
        strategy=strategy,
        observed_at=observed_at,
        contact_bidx=author_bidx,
    )

    # `written` is False for a re-observed discrete event, so a replayed sweep
    # cannot inflate the count.
    if written and author_bidx and site_id and handle and outcome_type in FACT_KINDS:
        await _remember_contact(
            db,
            site_id=site_id,
            handle=handle,
            author_bidx=author_bidx,
            fact_kind=outcome_type,
            observed_at=observed_at or datetime.now(timezone.utc),
        )
    return written
