"""Cross-tenant identity-graph erasure: producer helper + draining sweep.

WHY THIS EXISTS. ``beam_identity_graph`` pools identifications across every
Beam customer. A per-visitor deletion request deletes the requesting tenant's
own rows, but historically never reached the shared graph — so an erased person
stayed live and was still served to every other tenant. This module closes that.

SHAPE. ``enqueue_erasure()`` runs synchronously inside the tenant's DELETE
request and only writes a queue row (never a graph read — see the
existence-oracle rule below). ``run_graph_erasure_sweep()`` drains that queue
out of band on an APScheduler interval.

Only ``_try_acquire_lock`` / ``_release_lock`` / owning our own ``async_session``
are modelled on ``services/referral_activation.py``. NOTHING ELSE is copied from
it: its one-commit-per-row shape is the WRONG shape here. It has no
``processing`` state and no lease, so it is not a state-machine precedent — the
transaction boundaries below are specified from scratch.

PRODUCERS OF ENGAGEMENT DATA run concurrently with this sweep. How the two are
kept apart is described in ``services/engage_memory.py``; the sweep's half is the
lock order in ``_process_claimed``.

THREE BINDING TRANSACTION BOUNDARIES (do not "simplify" these):

1. The claim commits ALONE, before any destructive statement, and its RETURNING
   values are captured into locals. If the claim shared a transaction with the
   work, a crash would roll back the ``attempts`` increment too — so
   ``attempts >= max_attempts`` could never trip, the stale-``processing``
   reclaim would be dead code, and a permanently-failing request would look
   identical to one never attempted.
2. The tombstone INSERT and the graph DELETE share ONE transaction, opened with
   an explicit ``async with db.begin():``, tombstone FIRST, with no intervening
   commit. *Tombstoned-but-not-deleted* is benign (the person is already
   unresolvable and unwritable; the next sweep finishes the job).
   *Deleted-but-not-tombstoned* is the harmful inverse: the rows are gone,
   nothing records the erasure, and the person is silently re-addable.
3. The failure path rolls back and then issues a FRESH update using the
   ``attempts`` captured at claim time (the ORM state is expired by the
   rollback). Without that re-issue every transient error wedges the row at
   ``processing`` for the whole stale window — a 30-minute stall on a ~1-month
   legal clock.

PLAINTEXT-FREE. The queue holds blind indexes and fingerprints only. That is
why ``suppression._cascade_suppress`` is never called here: it needs plaintext
throughout (it matches ``lower(IdentifiedVisitor.email)``), and handing it a
blind index would hash garbage and silently match nothing — false confidence
that a cascade ran. Both tombstone rows are written by the raw insert below,
reusing the stored blind index directly as ``SuppressionEntry.email_hash``
(same HMAC, same key — see ``services/pii_crypto.py``).
"""

import re
import uuid
from collections.abc import Collection
from datetime import datetime, timedelta, timezone

import structlog
from sqlalchemy import String, cast, delete, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.models.beam_identity import BeamIdentityNode
from apps.api.models.database import async_session
from apps.api.models.engage_contact_memory import EngageContactMemory
from apps.api.models.engage_outcome import EngageOutcome
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.erasure_request import ERASURE_TARGETS, ErasureRequest
from apps.api.models.identity_signal import IdentitySignal
from apps.api.models.previous_identity import PreviousIdentity
from apps.api.models.suppression import SuppressionEntry
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.models.visitor_email import VisitorEmail
from apps.api.services.engage_memory import (
    ERASABLE_PLATFORM,
    contact_key,
    lock_contacts_for_erasure,
    visitors_by_email,
)
from apps.api.services.identity_history import remembered
from apps.api.services.pii_crypto import decrypt_pii, email_hash

logger = structlog.get_logger()

_LOCK_KEY = "beam_graph_erasure"

# Both tombstone scopes. "erased" is the durable audit marker AND the scope the
# write-boundary guard checks (so it alone blocks every future graph write).
# "do_not_process" is written for a different reason: it is the scope the
# pre-existing, unmodified upstream opt-out check asks for.
_TOMBSTONE_SCOPES: tuple[str, ...] = ("erased", "do_not_process")

# Scopes the graph write boundary refuses on. "erased" is already here, which is
# why the erased row alone delivers the no-silent-re-creation guarantee.
GRAPH_WRITE_BLOCKING_SCOPES: tuple[str, ...] = ("erased", "do_not_process")

# Bound on rows drained per pass so one sweep tick can never run unboundedly.
_MAX_ROWS_PER_PASS = 200

# How long one request may wait for a lock before it is put back for the next
# pass. Producers hold theirs for one short write, so this only trips on a stuck
# transaction, which must not hold up every other person's erasure.
_LOCK_TIMEOUT_MS = 2000
_LOCK_NOT_AVAILABLE = "55P03"

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def sanitize_error(exc: BaseException | str) -> str:
    """Render an exception for ``last_error`` with no PII and a hard length cap.

    Provider/driver errors routinely echo the offending row back, so an
    unsanitised message is a realistic way to leak an address into a table that
    exists precisely to hold no addresses.
    """
    raw = str(exc)
    return _EMAIL_RE.sub("[email-redacted]", raw)[:500]


async def _try_acquire_lock(db: AsyncSession) -> bool | None:
    """True = acquired, False = held elsewhere, None = unsupported (SQLite)."""
    try:
        result = await db.execute(
            text("SELECT pg_try_advisory_lock(hashtext(:key))"), {"key": _LOCK_KEY}
        )
        return bool(result.scalar())
    except Exception as exc:  # noqa: BLE001
        logger.warning("graph_erasure_lock_unavailable", error=str(exc))
        return None


async def _release_lock(db: AsyncSession) -> None:
    try:
        await db.execute(
            text("SELECT pg_advisory_unlock(hashtext(:key))"), {"key": _LOCK_KEY}
        )
    except Exception:  # noqa: BLE001
        pass


# ─────────────────────────── producer ───────────────────────────


def _handle_keys(rows) -> list[str]:
    """Contact keys for (twitter_handle, twitter_handle_ciphertext) rows."""
    keys = (
        contact_key(ERASABLE_PLATFORM, handle)
        for plain, ciphertext in rows
        for handle in (plain, decrypt_pii(ciphertext))
    )
    return [k for k in keys if k]


async def _collect_match_keys(
    db: AsyncSession, site_id: str, visitor_id: str
) -> tuple[list[str], list[str], list[str]]:
    """Read the visitor's fingerprints, email and social blind indexes.

    ORDERING-CRITICAL: this MUST run before the caller's DELETE loop. Those rows
    are the only source of the match keys, so enqueuing afterwards would always
    produce an empty-keyed, useless request. Emails are hashed immediately and
    the plaintext is never returned or persisted.
    """
    fingerprints: list[str] = []
    bidx: list[str] = []

    row = (
        await db.execute(
            select(Visitor.fingerprint, Visitor.fingerprint_v3).where(
                Visitor.site_id == site_id, Visitor.visitor_id == visitor_id
            )
        )
    ).first()
    if row is not None:
        fingerprints.extend(v for v in row if v)

    for stmt in (
        select(IdentifiedVisitor.email).where(
            IdentifiedVisitor.site_id == site_id,
            IdentifiedVisitor.visitor_id == visitor_id,
        ),
        select(VisitorEmail.email).where(
            VisitorEmail.site_id == site_id,
            VisitorEmail.visitor_id == visitor_id,
        ),
    ):
        for email in (await db.execute(stmt)).scalars().all():
            if email:
                bidx.append(email_hash(email))

    handles = (
        await db.execute(
            select(
                EnrichmentProfile.twitter_handle,
                EnrichmentProfile.twitter_handle_ciphertext,
            ).where(
                EnrichmentProfile.site_id == site_id,
                EnrichmentProfile.visitor_id == visitor_id,
            )
        )
    ).all()
    authors = _handle_keys(handles)
    if bidx:
        # Handles other sites already linked to the same email.
        known = select(EngageContactMemory.author_bidx).where(
            EngageContactMemory.email_bidx.in_(bidx)
        )
        authors.extend((await db.execute(known)).scalars().all())

    # Earlier identities of this visitor are erased with them, wherever they are.
    for _, person in await remembered(db, site_id, visitor_id):
        if person["email_bidx"]:
            bidx.append(person["email_bidx"])
        authors.extend(_handle_keys((handle, None) for handle in person["handles"]))

    # Dedupe, order-stable.
    return (
        list(dict.fromkeys(fingerprints)),
        list(dict.fromkeys(bidx)),
        list(dict.fromkeys(authors)),
    )


async def _volume_marker_tripped(db: AsyncSession, site_id: str) -> bool:
    """Whether this site's recent enqueue volume exceeded the forensic marker.

    RECORDS, DOES NOT PREVENT (see config's inline note, and the flag column's
    docstring). A trip changes no execution path: the row is written anyway and
    the sweep claims and processes it identically.
    """
    since = datetime.now(timezone.utc) - timedelta(minutes=1)
    recent = (
        await db.execute(
            select(func.count(ErasureRequest.id)).where(
                ErasureRequest.requesting_site_id == site_id,
                ErasureRequest.created_at >= since,
            )
        )
    ).scalar() or 0
    return int(recent) >= settings.graph_erasure_max_per_minute


async def daily_cap_exceeded(db: AsyncSession, site_id: str) -> bool:
    """Whether ``site_id`` has hit the ENFORCED cumulative 24h erasure cap (KG-8).

    Unlike ``_volume_marker_tripped`` this one is acted on: the caller refuses
    the whole request with 429 before enqueuing or deleting anything. Counts only
    the site's own queue rows — never the graph — so the answer leaks nothing
    about other tenants. ``graph_erasure_max_per_day <= 0`` disables it.
    """
    cap = settings.graph_erasure_max_per_day
    if cap <= 0:
        return False
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    count = (
        await db.execute(
            select(func.count(ErasureRequest.id)).where(
                ErasureRequest.requesting_site_id == site_id,
                ErasureRequest.created_at >= since,
            )
        )
    ).scalar() or 0
    return int(count) >= cap


async def enqueue_erasure(
    db: AsyncSession, *, site_id: str, visitor_id: str
) -> ErasureRequest | None:
    """Queue a cross-tenant graph erasure for one visitor. Returns the row.

    Performs NO graph read: the caller's response must be byte-shape-identical
    whether or not a matching graph row exists, otherwise the deletion endpoint
    becomes a probe for testing whether an arbitrary person is in the shared
    graph — a cross-tenant PII disclosure introduced by a privacy feature.

    Commits its own insert so the queued request survives even if the caller's
    subsequent local deletion partially fails.

    The suppression tombstone is written HERE, not at sweep, so no re-resolve can
    slip through the sweep-interval window and mint a permanent cross-tenant row
    for a person who has already asked to be forgotten.
    """
    fingerprints, bidx, author_bidxs = await _collect_match_keys(db, site_id, visitor_id)

    flagged = await _volume_marker_tripped(db, site_id)
    if flagged:
        # Forensic record only. Never a rejection, never a 429, never a filter.
        logger.warning(
            "erasure_enqueue_throttled", site_id=site_id, visitor_id=visitor_id[:8]
        )

    row = ErasureRequest(
        requesting_site_id=site_id,
        visitor_id=visitor_id,
        email_bidx_list=bidx or None,
        fingerprint_list=fingerprints or None,
        author_bidx_list=author_bidxs or None,
        targets=list(ERASURE_TARGETS),
        status="pending",
        attempts=0,
        throttle_flagged=flagged,
    )
    db.add(row)
    # SAVEPOINT is load-bearing, do NOT "simplify" to a bare try/except: execute()
    # autoflushes the ErasureRequest INSERT into this same transaction, so a
    # DB-level tombstone failure would abort the whole transaction and the commit
    # below would silently lose the queued request (a false compliance receipt).
    # begin_nested() flushes ahead of the SAVEPOINT, so a rollback here discards
    # only the tombstone and behaviour degrades to exactly today's (sweep writes it).
    if bidx:
        try:
            async with db.begin_nested():
                await db.execute(_tombstone_stmt(bidx))
        except Exception:  # noqa: BLE001 — never fail an erasure request on this
            logger.warning("tombstone_write_failed", site_id=site_id)  # no PII
    await db.commit()
    logger.info(
        "erasure_enqueued",
        site_id=site_id,
        visitor_id=visitor_id[:8],
        fingerprint_count=len(fingerprints),
        email_bidx_count=len(bidx),
        author_bidx_count=len(author_bidxs),
        throttle_flagged=flagged,
    )
    return row


# ─────────────────────────── sweep ───────────────────────────


async def _reclaim_stale(db: AsyncSession) -> int:
    """Return rows abandoned mid-flight (process died) to ``pending``.

    Reachable only because the claim commits separately (Boundary 1) — under a
    shared transaction the claim would simply have rolled back and this step
    would be dead code.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(
        minutes=settings.graph_erasure_stale_processing_minutes
    )
    result = await db.execute(
        update(ErasureRequest)
        .where(
            ErasureRequest.status == "processing",
            ErasureRequest.updated_at < cutoff,
        )
        .values(status="pending", updated_at=func.now())
    )
    await db.commit()
    n = result.rowcount or 0
    if n:
        logger.warning("erasure_stale_reclaimed", count=n)
    return n


async def _claim_next(
    db: AsyncSession, skip: Collection[uuid.UUID] = ()
) -> dict | None:
    """Boundary 1: claim ONE pending row and COMMIT that claim on its own.

    The claim query filters on ``status='pending'`` and MUST NOT grow a
    ``throttle_flagged`` filter — a flagged row is claimed and processed exactly
    like any other, by design. ``skip`` holds the ids this pass already put back
    because a producer was still busy with the contact.
    """
    candidate = (
        await db.execute(
            select(ErasureRequest.id)
            .where(
                ErasureRequest.status == "pending", ErasureRequest.id.notin_(skip)
            )
            .order_by(ErasureRequest.created_at.asc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if candidate is None:
        return None

    claimed = (
        await db.execute(
            update(ErasureRequest)
            .where(
                ErasureRequest.id == candidate,
                ErasureRequest.status == "pending",
            )
            .values(
                status="processing",
                attempts=ErasureRequest.attempts + 1,
                updated_at=func.now(),
            )
            .returning(
                ErasureRequest.id,
                ErasureRequest.attempts,
                ErasureRequest.email_bidx_list,
                ErasureRequest.fingerprint_list,
                ErasureRequest.targets,
                ErasureRequest.author_bidx_list,
            )
        )
    ).first()
    # Commit the claim BEFORE any destructive statement, and capture RETURNING
    # into plain locals — they are the only state that survives a work rollback.
    await db.commit()
    if claimed is None:
        return None  # another worker won the race
    return {
        "id": claimed[0],
        "attempts": int(claimed[1] or 0),
        "email_bidx_list": list(claimed[2] or []),
        "fingerprint_list": list(claimed[3] or []),
        "targets": list(claimed[4] or ERASURE_TARGETS),
        "author_bidx_list": list(claimed[5] or []),
    }


def _tombstone_stmt(bidx_list: list[str]):
    """Both tombstone rows for every blind index, as ONE raw insert.

    ``_cascade_suppress`` is deliberately not used — it requires plaintext and
    the queue holds none by design.
    """
    values = [
        {
            "email_hash": b,
            "scope": scope,
            "reason": "graph_erasure",
            "requested_by": None,
        }
        for b in bidx_list
        for scope in _TOMBSTONE_SCOPES
    ]
    return (
        pg_insert(SuppressionEntry)
        .values(values)
        .on_conflict_do_nothing(index_elements=["email_hash", "scope"])
    )


def _graph_delete_stmt(bidx_list: list[str], fingerprints: list[str]):
    """Delete matching shared-graph rows. NO ``source_site_id`` filter — that
    absence is the whole cross-tenant mechanism."""
    b = cast(bidx_list, ARRAY(String))
    f = cast(fingerprints, ARRAY(String))
    return BeamIdentityNode.__table__.delete().where(
        or_(
            BeamIdentityNode.email_bidx == func.any(b),
            BeamIdentityNode.fingerprint == func.any(f),
            BeamIdentityNode.fingerprint_v3 == func.any(f),
        )
    )


def _identity_signals_delete_stmt(bidx_list: list[str]):
    """Delete corroborating signal rows for every erased blind index (H6).

    Matches on ``email_bidx`` only — ``identity_signals`` has no fingerprint
    column, and the blind index is the same HMAC the queue already carries.
    Mirrors ``_graph_delete_stmt``'s bound parametrized-array style; caller must
    guard against an empty ``bidx_list`` (an empty ``= ANY('{}')`` matches
    nothing, but skipping avoids a pointless statement)."""
    b = cast(bidx_list, ARRAY(String))
    return IdentitySignal.__table__.delete().where(
        IdentitySignal.email_bidx == func.any(b)
    )


async def _author_bidxs_for_emails(
    db: AsyncSession, bidx_list: list[str]
) -> list[str]:
    """Contact keys that memory or enrichment ties to these emails, on any site.

    ``engage_outcomes`` carries no email key, so for a request without a handle these
    are the only routes to that person's outcome rows. The site asking for the erasure
    is often not the one that knows the handle. If several people share it they all
    lose their key: erasing too much is the safe error.
    """
    b = cast(bidx_list, ARRAY(String))
    remembered = (
        await db.execute(
            select(EngageContactMemory.author_bidx)
            .where(EngageContactMemory.email_bidx == func.any(b))
            .distinct()
        )
    ).scalars().all()
    linked = visitors_by_email()
    enriched = (
        await db.execute(
            select(
                EnrichmentProfile.twitter_handle,
                EnrichmentProfile.twitter_handle_ciphertext,
            )
            .join(
                linked,
                (EnrichmentProfile.site_id == linked.c.site_id)
                & (EnrichmentProfile.visitor_id == linked.c.visitor_id),
            )
            .where(linked.c.email_bidx == func.any(b))
        )
    ).all()
    return list(dict.fromkeys([*remembered, *_handle_keys(enriched)]))


def _is_lock_timeout(exc: BaseException) -> bool:
    return getattr(getattr(exc, "orig", None), "sqlstate", None) == _LOCK_NOT_AVAILABLE


def _engage_memory_delete_stmt(bidx_list: list[str], author_bidxs: list[str]):
    """Delete contact memory on every site, by social or email blind index."""
    return EngageContactMemory.__table__.delete().where(
        or_(
            EngageContactMemory.author_bidx == func.any(cast(author_bidxs, ARRAY(String))),
            EngageContactMemory.email_bidx == func.any(cast(bidx_list, ARRAY(String))),
        )
    )


def _engage_outcomes_unlink_stmt(author_bidxs: list[str]):
    """Drop the contact key on every site but keep the rows: what remains is Beam's
    own post facts, which the track record is computed from."""
    return (
        update(EngageOutcome.__table__)
        .where(EngageOutcome.contact_bidx == func.any(cast(author_bidxs, ARRAY(String))))
        .values(contact_bidx=None)
    )


def _closed_won_delete_stmt(bidx_list: list[str]):
    """Delete closed-won seed contacts for every erased blind index."""
    from apps.api.models.crm_closed_won import CrmClosedWonContact

    b = cast(bidx_list, ARRAY(String))
    return CrmClosedWonContact.__table__.delete().where(
        CrmClosedWonContact.email_bidx == func.any(b)
    )


async def _process_claimed(db: AsyncSession, claimed: dict) -> bool:
    """Run one claimed row's destructive work. Never raises.

    Contact keys found through memory or enrichment are saved back onto the request
    in the SAME transaction as the deletes: ``engage_memory`` reads that column as the
    do-not-key list, and the rows they came from may be gone afterwards.

    ORDER MATTERS, against producers running at the same time:

    1. Commit the email tombstone. A producer that checks after this refuses. One
       that checked before it used an email-to-handle link that was already
       committed, so step 3 finds that handle too. (Usually a no-op: enqueue wrote
       the tombstone. It is the backstop for when that failed.)
    2. Lock the emails, waiting for any memory row being written under them.
    3. Look up the handles, then lock those. Emails always before handles, so
       concurrent sweeps cannot deadlock.
    4. Delete. Every earlier producer has committed, so its rows are visible.
    """
    bidx = claimed["email_bidx_list"]
    fps = claimed["fingerprint_list"]
    stored = list(claimed.get("author_bidx_list") or [])
    # The engage targets always run: a process still on the previous release can
    # enqueue the shorter list after the migration has extended the older rows.
    targets = dict.fromkeys(
        [*claimed["targets"], "engage_contact_memory", "engage_outcomes"]
    )
    try:
        if bidx:
            await db.execute(_tombstone_stmt(bidx))
            await db.commit()
        if bidx or fps or stored:
            # Boundary 2: ONE explicit transaction, tombstone-first, no
            # intervening commit. The `async with` makes that structurally
            # obvious at the call site rather than prose-only.
            async with db.begin():
                await db.execute(
                    text(f"SET LOCAL lock_timeout = {int(_LOCK_TIMEOUT_MS)}")
                )
                await lock_contacts_for_erasure(db, bidx)
                # Read first, whatever the target order: the deletes below remove
                # the rows this lookup depends on.
                found = await _author_bidxs_for_emails(db, bidx) if bidx else []
                author_bidxs = list(dict.fromkeys([*stored, *found]))
                await lock_contacts_for_erasure(db, author_bidxs)
                if bidx:
                    await db.execute(_tombstone_stmt(bidx))
                for target in targets:
                    if target == "beam_identity_graph":
                        await db.execute(_graph_delete_stmt(bidx, fps))
                    elif target == "identity_signals":
                        # H6: matches on blind index only; skip when we have no
                        # bidx (fingerprint-only requests can't touch this table).
                        if bidx:
                            await db.execute(_identity_signals_delete_stmt(bidx))
                    elif target == "engage_contact_memory":
                        await db.execute(_engage_memory_delete_stmt(bidx, author_bidxs))
                    elif target == "engage_outcomes":
                        await db.execute(_engage_outcomes_unlink_stmt(author_bidxs))
                    else:
                        logger.warning("erasure_unknown_target", target=target)
                # closed-won-lookalikes (Gap 8): per-site seed contacts are
                # erased by blind index on every request that carries one.
                # What is kept as history about an address goes with that address,
                # also under a visitor who is somebody else today.
                if bidx:
                    await db.execute(_closed_won_delete_stmt(bidx))
                    await db.execute(
                        delete(PreviousIdentity).where(PreviousIdentity.email_bidx.in_(bidx))
                    )
                if author_bidxs != stored:
                    await db.execute(
                        update(ErasureRequest)
                        .where(ErasureRequest.id == claimed["id"])
                        .values(author_bidx_list=author_bidxs)
                    )

        await db.execute(
            update(ErasureRequest)
            .where(ErasureRequest.id == claimed["id"])
            .values(
                status="done", processed_at=func.now(), updated_at=func.now()
            )
        )
        await db.commit()
        logger.info("erasure_request_done", request_id=str(claimed["id"]))
        return True
    except Exception as exc:  # noqa: BLE001 — the sweep must never raise out
        # Boundary 3: rollback discards the work only (the claim is already
        # committed), then a FRESH update using the CAPTURED attempts — the ORM
        # attribute is expired by the rollback and must not be read.
        await db.rollback()
        attempts = claimed["attempts"]
        if _is_lock_timeout(exc):
            # Nothing is wrong with the request, it only has to wait. Give the
            # attempt back, or a busy contact could end up "failed" for good.
            claimed["deferred"] = True
            attempts -= 1
            terminal = "pending"
        elif attempts >= settings.graph_erasure_max_attempts:
            terminal = "failed"
        else:
            terminal = "pending"
        try:
            await db.execute(
                update(ErasureRequest)
                .where(ErasureRequest.id == claimed["id"])
                .values(
                    status=terminal,
                    attempts=attempts,
                    last_error=sanitize_error(exc),
                    updated_at=func.now(),
                )
            )
            await db.commit()
        except Exception:  # noqa: BLE001
            await db.rollback()
            logger.exception("erasure_status_writeback_failed")
        logger.warning(
            "erasure_request_failed",
            request_id=str(claimed["id"]),
            attempts=attempts,
            terminal=terminal,
            error=sanitize_error(exc),
        )
        return False


async def queue_health(db: AsyncSession) -> dict:
    """Counts and ages only — never a request row, bidx, fingerprint, or email."""
    rows = (
        await db.execute(
            select(ErasureRequest.status, func.count(ErasureRequest.id)).group_by(
                ErasureRequest.status
            )
        )
    ).all()
    counts = {status: int(n) for status, n in rows}

    oldest_pending = (
        await db.execute(
            select(func.min(ErasureRequest.created_at)).where(
                ErasureRequest.status.in_(("pending", "processing"))
            )
        )
    ).scalar()
    oldest_failed = (
        await db.execute(
            select(func.min(ErasureRequest.created_at)).where(
                ErasureRequest.status == "failed"
            )
        )
    ).scalar()
    flagged = (
        await db.execute(
            select(func.count(ErasureRequest.id)).where(
                ErasureRequest.throttle_flagged.is_(True)
            )
        )
    ).scalar() or 0

    return {
        "pending": counts.get("pending", 0),
        "processing": counts.get("processing", 0),
        "done": counts.get("done", 0),
        "failed": counts.get("failed", 0),
        "oldest_pending_age_hours": _age_hours(oldest_pending),
        "oldest_failed_age_hours": _age_hours(oldest_failed),
        "throttle_flagged_count": int(flagged),
    }


def _age_hours(ts: datetime | None) -> float | None:
    if ts is None:
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return round((datetime.now(timezone.utc) - ts).total_seconds() / 3600.0, 2)


async def _emit_queue_health(db: AsyncSession) -> dict:
    """One structlog line per pass. Warns on a stale queue OR any failed row.

    A permanently-``failed`` erasure is the WORST silent outcome, not a lesser
    one: the caller already got an unconditional 200 while the graph rows are
    retained. It must never be reachable only at ``info``.
    """
    health = await queue_health(db)
    oldest = health["oldest_pending_age_hours"]
    stale = oldest is not None and oldest > settings.graph_erasure_stale_alert_hours
    payload = {
        "pending_count": health["pending"],
        "processing_count": health["processing"],
        "failed_count": health["failed"],
        "oldest_pending_age_hours": oldest,
    }
    if health["failed"]:
        payload["oldest_failed_age_hours"] = health["oldest_failed_age_hours"]
    if stale or health["failed"]:
        logger.warning("erasure_queue_health", **payload)
    else:
        logger.info("erasure_queue_health", **payload)
    return health


async def run_graph_erasure_sweep() -> int:
    """Drain the erasure queue. Owns its session; single-flight via advisory lock."""
    if not settings.graph_erasure_sweep_enabled:
        return 0

    processed = 0
    deferred: set[uuid.UUID] = set()
    async with async_session() as db:
        got = await _try_acquire_lock(db)
        if got is False:
            logger.info("graph_erasure_locked_elsewhere")
            return 0
        try:
            await _reclaim_stale(db)
            while processed < _MAX_ROWS_PER_PASS:
                claimed = await _claim_next(db, deferred)
                if claimed is None:
                    break
                await _process_claimed(db, claimed)
                if claimed.get("deferred"):
                    deferred.add(claimed["id"])
                processed += 1
            await _emit_queue_health(db)
        finally:
            if got:
                await _release_lock(db)

    return processed


# ─────────────────────────── operator lookup ───────────────────────────


async def lookup_graph_identity(
    db: AsyncSession, *, email: str | None = None, fingerprint: str | None = None
) -> dict:
    """Answer "is this person in the shared graph, and who put them there".

    Deliberately an existence oracle — that is its whole purpose — which is why
    every caller must be platform-operator gated. Returns no email, name, or
    ciphertext.
    """
    if bool(email) == bool(fingerprint):
        raise ValueError("exactly one of email or fingerprint is required")

    if email:
        bidx = email_hash(email)
        where = BeamIdentityNode.email_bidx == bidx
        matched_by = "email"
    else:
        bidx = None
        where = or_(
            BeamIdentityNode.fingerprint == fingerprint,
            BeamIdentityNode.fingerprint_v3 == fingerprint,
        )
        matched_by = "fingerprint"

    site_ids = list(
        (
            await db.execute(select(BeamIdentityNode.source_site_id).where(where))
        ).scalars().all()
    )

    # Since S2 the tombstone is written at enqueue, so erased_tombstone now means
    # "erasure requested OR completed", no longer completed-only.
    erased = False
    if bidx is not None:
        erased = (
            await db.execute(
                select(SuppressionEntry.id)
                .where(
                    SuppressionEntry.email_hash == bidx,
                    SuppressionEntry.scope == "erased",
                )
                .limit(1)
            )
        ).scalar_one_or_none() is not None

    # Sites whose own records still name this person. A lower bound: rows whose
    # blind index was never filled in cannot be matched.
    holders: set[str] = set()
    if bidx is not None:
        for model in (IdentifiedVisitor, VisitorEmail):
            holders.update(
                (
                    await db.execute(
                        select(model.site_id).where(model.email_bidx == bidx).distinct()
                    )
                ).scalars()
            )

    return {
        "holding_site_ids": sorted(holders),
        "exists": bool(site_ids),
        "row_count": len(site_ids),
        "contributing_site_ids": sorted(set(site_ids)),
        "erased_tombstone": erased,
        "matched_by": matched_by,
    }
