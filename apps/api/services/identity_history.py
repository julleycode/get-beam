"""What was known about somebody a visitor is no longer taken for.

The live tables only ever describe today's identity. When ``person_change`` sees the
identity change, ``set_aside`` moves everything about the previous one into one
encrypted ``previous_identities`` row, and ``bring_back`` moves it out again when that
identity returns or a member says it is the same person after all. So no reader has
to ask whose value it is looking at, and nothing is destroyed.

Every function needs the visitor lock, a ``Visitor`` read under it, and leaves the commit to the caller. Errors are
not caught here: a change of identity that cannot be set aside must not happen.
"""

import json
import uuid
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

import structlog
from sqlalchemy import DateTime, Table, Uuid, delete, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models.draft import Draft, DraftStatus
from apps.api.models.email_verification import EmailVerification
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.enrichment_evidence import EnrichmentFieldValue
from apps.api.models.job_change_event import JobChangeEvent
from apps.api.models.previous_identity import PreviousIdentity
from apps.api.models.segment import Segment, SegmentMember
from apps.api.models.site import Site
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.services.enrichment_evidence import (
    CLEARED_PROFILE,
    COMPANY_FACT_FIELDS,
    ENCRYPTED_FIELDS,
    EVIDENCE_FIELDS,
    PROFILE_FIELDS,
    SOURCE_RANK,
    decode,
    encryption_ready,
    values_agree,
)
from apps.api.services.identity_rule import normal_name
from apps.api.services.pii_crypto import decrypt_pii, email_hash, encrypt_pii

logger = structlog.get_logger()

# Draft.rejection_reason of a draft written for somebody the visitor no longer is.
DRAFT_SET_ASIDE = "identity_changed"
# What an identity row says about the person besides address and name.
IDENTITY_DETAILS = (
    "phone",
    "city",
    "region",
    "country",
    "gender",
    "age_range",
    "confirmed_at",
)
# Shown with the earlier details although they have no evidence of their own.
_SHOWN_BESIDES_EVIDENCE = ("linkedin_summary", "twitter_bio")

_evidence = EnrichmentFieldValue.__table__
_checks = EmailVerification.__table__
_jobs = JobChangeEvent.__table__
_members = SegmentMember.__table__

# A shown value without evidence probably came from a provider, not from a guess.
_UNBACKED_RANK = SOURCE_RANK["email_domain"] - 0.5


def _bidx(email: str | None) -> str | None:
    return email_hash(email) if email else None


def _plain(row: Any) -> dict[str, Any]:
    """A database row as JSON can hold it."""

    def simple(value: Any) -> Any:
        if isinstance(value, datetime):
            return value.isoformat()
        return str(value) if isinstance(value, uuid.UUID) else value

    return {name: simple(value) for name, value in row._mapping.items() if value is not None}


def _typed(table: Table, saved: dict[str, Any]) -> dict[str, Any]:
    """The reverse of ``_plain``. Columns that no longer exist are left out."""

    def parse(name: str, value: Any) -> Any:
        if isinstance(table.c[name].type, DateTime):
            return datetime.fromisoformat(value)
        return uuid.UUID(value) if isinstance(table.c[name].type, Uuid) else value

    return {name: parse(name, value) for name, value in saved.items() if name in table.c}


def _value(row: Mapping[str, Any]) -> Any | None:
    """What an evidence row says."""
    return decode(row["field"], row.get("value"), row.get("value_ciphertext"))


def _open(entry: PreviousIdentity) -> dict[str, Any] | None:
    """None when it cannot be read. Such an entry is left alone, never deleted."""
    try:
        return json.loads(decrypt_pii(entry.snapshot) or "")
    except ValueError:
        logger.warning("previous_identity_unreadable", visitor_id=entry.visitor_id[:8])
        return None


async def _store(
    db: AsyncSession,
    keys: dict[str, str],
    email_bidx: str | None,
    reason: str,
    snapshot: dict[str, Any],
) -> None:
    await db.execute(
        pg_insert(PreviousIdentity).values(
            **keys,
            id=uuid.uuid4(),
            email_bidx=email_bidx,
            reason=reason,
            snapshot=encrypt_pii(json.dumps(snapshot)),
            # Not now(): two changes in one transaction still have an order.
            created_at=datetime.now(timezone.utc),
        )
    )


def _keys(visitor: Visitor) -> dict[str, str]:
    return {"site_id": visitor.site_id, "visitor_id": visitor.visitor_id}


async def _take(db: AsyncSession, table: Table, keys: dict[str, str], *where: Any) -> list[dict]:
    """Remove this visitor's rows and return them."""
    taken = await db.execute(
        delete(table).filter_by(**keys).where(*where).returning(*table.c)
    )
    return [_plain(row) for row in taken.all()]


async def _profile(db: AsyncSession, visitor: Visitor) -> EnrichmentProfile | None:
    # Through the ORM: its hooks keep the encrypted copies in step.
    return await db.scalar(
        select(EnrichmentProfile)
        .filter_by(**_keys(visitor))
        .execution_options(populate_existing=True)
    )


# ─────────────────────────── setting aside ───────────────────────────


async def set_aside(
    db: AsyncSession,
    visitor: Visitor,
    known: IdentifiedVisitor | None,
    *,
    email: str | None,
    full_name: str | None,
    address_changes: bool = True,
    email_bidx: str | None = None,
) -> None:
    """Move what is known about ``email`` / ``full_name`` out of the live tables.

    ``known`` is the visitor's own identity row, if it has one; its address is left
    for the caller to replace. An address check stays when the address does. Pass
    ``email_bidx`` when only the blind index of the old address is known.
    """
    keys = _keys(visitor)
    snapshot: dict[str, Any] = {
        "email": email,
        "full_name": full_name,
        "enrichment_status": visitor.enrichment_status,
        "icp_fit": visitor.icp_fit,
        "evidence": await _take(db, _evidence, keys),
        "job_changes": await _take(db, _jobs, keys),
        "segments": [m["segment_id"] for m in await _take(db, _members, keys)],
        "drafts": await _set_drafts_aside(db, visitor),
        "email_checks": await _take(db, _checks, keys) if address_changes else [],
    }
    if known is not None:
        details = {name: getattr(known, name) for name in IDENTITY_DETAILS}
        if details["confirmed_at"]:
            details["confirmed_at"] = details["confirmed_at"].isoformat()
        snapshot["details"] = {name: value for name, value in details.items() if value}
        snapshot["do_not_email"] = known.do_not_email
        for name in ("full_name", *IDENTITY_DETAILS):
            setattr(known, name, None)

    profile = await _profile(db, visitor)
    if profile is not None:
        snapshot["profile"] = {
            name: value for name in CLEARED_PROFILE if (value := getattr(profile, name))
        }
        if context := snapshot["profile"].get("social_context"):
            # A scan for this identity never finishes now, so it must not return as one
            # in progress: that would block every new scan.
            snapshot["profile"]["social_context"] = {
                key: value
                for key, value in context.items()
                if not (isinstance(value, dict) and value.get("status") == "scanning")
            }
        snapshot["completeness"] = profile.enrichment_completeness
        # social_context_updated_at stays: it holds no personal data and meters the
        # daily research budget.
        for name, empty in CLEARED_PROFILE.items():
            setattr(profile, name, empty)
        profile.enrichment_completeness = 0.0
    visitor.enrichment_status = "pending"
    visitor.icp_fit = None
    await db.flush()
    await _store(db, keys, email_bidx or _bidx(email), "identity_change", snapshot)
    logger.info("previous_identity_set_aside", visitor_id=visitor.visitor_id[:8])


async def name_the_address(db: AsyncSession, visitor: Visitor, email: str) -> None:
    """The address of somebody known only by name was learned: evidence gets it too."""
    await db.execute(
        update(_evidence)
        .filter_by(**_keys(visitor))
        .where(_evidence.c.subject_bidx.is_(None))
        .values(subject_bidx=email_hash(email))
    )


def _drafts_of(visitor: Visitor) -> tuple[Any, ...]:
    owner = select(Site.user_id).where(Site.site_id == visitor.site_id).scalar_subquery()
    return (
        Draft.visitor_id == visitor.visitor_id,
        # A draft may not name its site; visitor ids are not unique across sites.
        or_(
            Draft.site_id == visitor.site_id,
            Draft.site_id.is_(None) & (Draft.user_id == owner),
        ),
    )


async def _set_drafts_aside(db: AsyncSession, visitor: Visitor) -> list[str]:
    drafts = await db.scalars(
        update(Draft)
        .where(*_drafts_of(visitor), Draft.status == DraftStatus.pending)
        .values(status=DraftStatus.rejected, rejection_reason=DRAFT_SET_ASIDE)
        .returning(Draft.id)
        .execution_options(synchronize_session=False)
    )
    return [str(draft_id) for draft_id in drafts]


async def set_strays_aside(db: AsyncSession, site_id: str, visitor_id: str, email: str) -> None:
    """Safety net: stored evidence that names another address was left by an identity
    change that did not go through ``person_change``. Nobody knows more about it than
    that address, so it goes to history whole."""
    subject = await db.scalar(
        select(_evidence.c.subject_bidx)
        .where(
            _evidence.c.site_id == site_id,
            _evidence.c.visitor_id == visitor_id,
            _evidence.c.subject_bidx != email_hash(email),
        )
        .limit(1)
    )
    if subject is None:
        return
    visitor = await db.scalar(
        select(Visitor)
        .filter_by(site_id=site_id, visitor_id=visitor_id)
        .execution_options(populate_existing=True)
    )
    if visitor is not None:
        await set_aside(db, visitor, None, email=None, full_name=None, email_bidx=subject)


async def set_company_facts_aside(
    db: AsyncSession, site_id: str, visitor_id: str, *, email: str | None, full_name: str | None
) -> None:
    """The person has a new employer: headcount and funding describe the old one."""
    keys = {"site_id": site_id, "visitor_id": visitor_id}
    facts = await _take(db, _evidence, keys, _evidence.c.field.in_(COMPANY_FACT_FIELDS))
    if facts:
        snapshot = {"email": email, "full_name": full_name, "evidence": facts}
        await _store(db, keys, _bidx(email), "job_change", snapshot)


# ─────────────────────────── bringing back ───────────────────────────


async def returning(
    db: AsyncSession, visitor: Visitor, *, email: str | None, full_name: str | None
) -> list[PreviousIdentity]:
    """History of the identity this visitor is now, newest first.

    Without a name the address decides, but only when it stood for one person: which
    of the people behind a shared inbox this is, nobody can say.
    """
    entries = await db.scalars(
        select(PreviousIdentity)
        .where(
            PreviousIdentity.site_id == visitor.site_id,
            PreviousIdentity.visitor_id == visitor.visitor_id,
            PreviousIdentity.reason == "identity_change",
            PreviousIdentity.email_bidx.is_not_distinct_from(_bidx(email)),
        )
        .order_by(PreviousIdentity.created_at.desc(), PreviousIdentity.id)
    )
    named = [
        (entry, normal_name(saved.get("full_name")))
        for entry in entries
        if (saved := _open(entry)) is not None
    ]
    if wanted := normal_name(full_name):
        return [entry for entry, name in named if name in (wanted, "")]
    names = {name for _, name in named if name}
    return [entry for entry, name in named if not name or len(names) == 1]


async def bring_back(
    db: AsyncSession,
    visitor: Visitor,
    becomes: IdentifiedVisitor | None,
    entry: PreviousIdentity,
    *,
    email: str | None,
    same_identity: bool,
) -> bool:
    """Make an earlier identity's values current for ``email``. True when all of them
    are live again; otherwise some newer value was in the way and only history still
    has the old one.

    What is live stays, except that a better source is shown first, as always.
    ``same_identity``: the identity itself returned, not only its values.
    """
    if (saved := _open(entry)) is None:
        return False
    keys = _keys(visitor)
    complete = True

    profile = await _profile(db, visitor)
    if saved.get("profile"):
        if profile is None:
            profile = EnrichmentProfile(**keys, enrichment_completeness=0.0)
            db.add(profile)
        profile.enrichment_completeness = max(
            profile.enrichment_completeness or 0.0, saved.get("completeness") or 0.0
        )
    complete &= await _merge_values(db, keys, profile, saved, _bidx(email))

    if becomes is not None:
        # Same person, new address: they still have a name.
        details = {"full_name": saved.get("full_name"), **(saved.get("details") or {})}
        if details.get("confirmed_at"):
            details["confirmed_at"] = datetime.fromisoformat(details["confirmed_at"])
        for name, value in details.items():
            if not getattr(becomes, name):
                setattr(becomes, name, value)
        if saved.get("do_not_email") and same_identity:
            becomes.do_not_email = True
    elif saved.get("details"):
        complete = False

    status = saved.get("enrichment_status")
    if status == "enriched" or (same_identity and visitor.enrichment_status == "pending"):
        visitor.enrichment_status = status
    if visitor.icp_fit is None:
        visitor.icp_fit = saved.get("icp_fit")

    tables = [(_jobs, saved.get("job_changes") or [])]
    if same_identity:
        tables.append((_checks, saved.get("email_checks") or []))
    for table, found in tables:
        for row in found:
            await db.execute(
                pg_insert(table).values(**_typed(table, row)).on_conflict_do_nothing()
            )
    if segments := saved.get("segments"):
        still_there = select(Segment.id).where(Segment.id.in_([uuid.UUID(s) for s in segments]))
        for segment_id in (await db.scalars(still_there)).all():
            await db.execute(
                pg_insert(_members).values(**keys, segment_id=segment_id).on_conflict_do_nothing()
            )
    if drafts := saved.get("drafts"):
        await db.execute(
            update(Draft)
            .where(
                *_drafts_of(visitor),
                Draft.id.in_([uuid.UUID(d) for d in drafts]),
                Draft.status == DraftStatus.rejected,
                Draft.rejection_reason == DRAFT_SET_ASIDE,
            )
            .values(status=DraftStatus.pending, rejection_reason=None)
            .execution_options(synchronize_session=False)
        )
    await db.flush()
    return complete


async def _merge_values(
    db: AsyncSession,
    keys: dict[str, str],
    profile: EnrichmentProfile | None,
    saved: dict[str, Any],
    subject: str | None,
) -> bool:
    """Evidence and profile columns. True when nothing of ``saved`` was left out."""
    complete = True
    # live[field][source] = value
    live: dict[str, dict[str, Any]] = {}
    for row in await db.execute(select(_evidence).filter_by(**keys)):
        live.setdefault(row.field, {})[row.source] = _value(row._mapping)
    before: dict[str, dict[str, Any]] = {}

    async def add(row: dict[str, Any]) -> None:
        await db.execute(pg_insert(_evidence).values(**row).on_conflict_do_nothing())

    for row in saved.get("evidence") or []:
        field, source, value = row["field"], row["source"], _value(row)
        before.setdefault(field, {})[source] = value
        if source in live.get(field, {}):
            # The same source has said something newer about this very visitor.
            complete &= live[field][source] == value
        else:
            await add({**_typed(_evidence, row), "id": uuid.uuid4(), "subject_bidx": subject})

    def rank(field: str, value: Any, sources: dict[str, Any]) -> float:
        return min(
            (SOURCE_RANK[s] for s, v in sources.items() if v and values_agree(field, v, value)),
            default=_UNBACKED_RANK,
        )

    async def keep_unbacked(field: str, value: Any) -> bool:
        """Keep a value that is not shown and that no source accounts for."""
        sources = {**before.get(field, {}), **live.get(field, {})}
        if any(v and values_agree(field, v, value) for v in sources.values()):
            return True
        if "unrecorded" in sources or not encryption_ready():
            return False
        secret = field in ENCRYPTED_FIELDS
        await add(
            {
                **keys,
                "id": uuid.uuid4(),
                "field": field,
                "source": "unrecorded",
                "subject_bidx": subject,
                "value": None if secret else value,
                "value_ciphertext": encrypt_pii(json.dumps(value)) if secret else None,
            }
        )
        return True

    for field, value in (saved.get("profile") or {}).items():
        if field not in CLEARED_PROFILE:
            continue
        shown = getattr(profile, field)
        if not shown:
            setattr(profile, field, value)
        elif shown == value:
            continue
        elif field == "social_context":
            complete &= all(shown.get(k, v) == v for k, v in value.items())
            profile.social_context = {**value, **shown}
        elif field not in PROFILE_FIELDS:
            complete = False
        elif rank(field, value, before.get(field, {})) < rank(field, shown, live.get(field, {})):
            complete &= await keep_unbacked(field, shown)
            setattr(profile, field, value)
        else:
            complete &= await keep_unbacked(field, value)
    return complete


# ─────────────────────────── reading ───────────────────────────


async def load_history(
    db: AsyncSession, site_id: str, visitor_id: str, *, fields: frozenset[str] | None = None
) -> list[dict[str, Any]]:
    """What the page and the subject export show, newest first. ``fields`` limits the
    evidence fields to what today's flags allow; the default is everything."""
    entries = await db.scalars(
        select(PreviousIdentity)
        .filter_by(site_id=site_id, visitor_id=visitor_id)
        .order_by(PreviousIdentity.created_at.desc(), PreviousIdentity.id)
    )
    history = []
    for entry in entries:
        saved = _open(entry) or {}
        history.append(
            {
                "id": entry.id,
                "email": saved.get("email"),
                "full_name": saved.get("full_name"),
                "reason": entry.reason,
                "recorded_until": entry.created_at,
                "kept_at": entry.kept_at,
                "fields": _shown_fields(saved, fields),
            }
        )
    return history


def _shown_fields(saved: dict[str, Any], allowed: frozenset[str] | None) -> list[dict[str, Any]]:
    """One line per field: the value that was shown, or the best source's."""
    profile = saved.get("profile") or {}
    sources: dict[str, list[dict[str, Any]]] = {}
    for row in saved.get("evidence") or []:
        if (value := _value(row)) is not None:
            sources.setdefault(row["field"], []).append({**row, "value": value})
    lines = []
    for field in (*EVIDENCE_FIELDS, *_SHOWN_BESIDES_EVIDENCE):
        if allowed is not None and field in EVIDENCE_FIELDS and field not in allowed:
            continue
        ranked = sorted(sources.get(field, []), key=lambda s: SOURCE_RANK[s["source"]])
        value = profile.get(field) or (ranked[0]["value"] if ranked else None)
        if not value:
            continue
        source = next((s for s in ranked if values_agree(field, s["value"], value)), {})
        lines.append(
            {
                "field": field,
                "value": value,
                "source": source.get("source", "unrecorded"),
                "fetched_at": source.get("fetched_at"),
            }
        )
    details = saved.get("details") or {}
    place = ", ".join(v for k in ("city", "region", "country") if (v := details.get(k)))
    for field, value in (("identity_phone", details.get("phone")), ("location", place)):
        if value:
            lines.append(
                {"field": field, "value": value, "source": "unrecorded", "fetched_at": None}
            )
    return lines


async def export_history(db: AsyncSession, site_id: str, visitor_id: str) -> list[dict[str, Any]]:
    """Everything set aside, readable, for the subject access request."""
    entries = await db.scalars(
        select(PreviousIdentity).filter_by(site_id=site_id, visitor_id=visitor_id)
    )
    raw = {entry.id: _open(entry) or {} for entry in entries}
    history = await load_history(db, site_id, visitor_id)
    for entry in history:
        saved = raw[entry["id"]]
        entry["evidence"] = [
            {
                **{k: v for k, v in row.items() if k not in ("subject_bidx", "value_ciphertext")},
                "value": _value(row),
            }
            for row in saved.get("evidence") or []
        ]
        for part in ("details", "profile", "job_changes"):
            entry[part] = saved.get(part)
    return history


async def history_entry(
    db: AsyncSession, site_id: str, visitor_id: str, entry_id: uuid.UUID
) -> PreviousIdentity | None:
    return await db.scalar(
        select(PreviousIdentity).filter_by(id=entry_id, site_id=site_id, visitor_id=visitor_id)
    )


async def keep_as_same_person(
    db: AsyncSession,
    visitor: Visitor,
    known: IdentifiedVisitor | None,
    entry: PreviousIdentity,
    *,
    email: str | None,
) -> None:
    """A member says the earlier identity is this person. Its values become current,
    and the entry stays, so that the earlier identity can still return."""
    await bring_back(db, visitor, known, entry, email=email, same_identity=False)
    entry.kept_at = datetime.now(timezone.utc)


# ─────────────────────────── erasure ───────────────────────────


async def remembered(
    db: AsyncSession, site_id: str, visitor_id: str | None = None
) -> list[tuple[str, dict[str, Any]]]:
    """``(visitor_id, {emails, names, companies, handles, github})`` per entry: what an
    erasure needs to find everything else about these people."""
    wanted = {"site_id": site_id} | ({"visitor_id": visitor_id} if visitor_id else {})
    found = []
    entries = await db.execute(select(PreviousIdentity).filter_by(**wanted))
    for entry in entries.scalars().all():
        saved = _open(entry) or {}
        profile = saved.get("profile") or {}

        def values(field: str) -> set[str]:
            sources = [_value(r) for r in saved.get("evidence") or [] if r["field"] == field]
            return {str(v) for v in (profile.get(field), *sources) if v}

        companies = values("company_name")
        for change in saved.get("job_changes") or []:
            companies.update(change.get(k) or "" for k in ("prior_company", "new_company"))
        found.append(
            (
                entry.visitor_id,
                {
                    "email": saved.get("email"),
                    "email_bidx": entry.email_bidx,
                    "name": saved.get("full_name"),
                    "companies": companies,
                    "handles": values("twitter_handle"),
                    "github": values("github_url"),
                },
            )
        )
    return found
