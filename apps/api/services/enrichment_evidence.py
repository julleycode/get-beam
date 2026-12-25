"""Where each enriched value came from, and which one is shown.

One row per visitor, field and source. ``record`` stores what a source said and
returns the profile columns the caller should change; ``load_evidence`` returns
everything the page and the subject export show.

Rules that are easy to break:

- ``record`` locks the visitor row and the lock lasts until the caller commits.
  Commit before any network call. Erasure takes the same lock, so either it waits
  and then deletes these rows, or ``record`` finds no visitor and writes nothing.
- Nothing may be written for a visitor when ``record`` answers ``gone``, not even
  a profile row.
- Core statements only inside the savepoint: a rollback expires ORM rows changed
  in it, and reading them afterwards fails.
- A value belongs to the identity it was looked up for. When the visitor's identity
  changes, ``person_change`` moves the old values to history, so the rows here are
  always about today's identity. While it stays the same nothing is ever cleared.
"""

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field as dataclass_field
from datetime import datetime
from itertools import combinations
from typing import Any
from urllib.parse import urlsplit

import structlog
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.enrichment_evidence import EVIDENCE_SOURCES, EnrichmentFieldValue
from apps.api.models.job_change_event import JobChangeEvent
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.services.identity_rule import Identity, same_identity
from apps.api.services.pii_crypto import _get_fernet, decrypt_pii, email_hash, encrypt_pii
from apps.api.services.provider_mapping import number, text

logger = structlog.get_logger()

# Best first.
SOURCE_RANK: dict[str, int] = {source: rank for rank, source in enumerate(EVIDENCE_SOURCES)}

# Fields that also have a column on enrichment_profiles.
PROFILE_FIELDS: tuple[str, ...] = (
    "job_title",
    "company_name",
    "company_size",
    "industry",
    "seniority_level",
    "linkedin_url",
    "linkedin_headline",
    "twitter_handle",
    "facebook_url",
    "github_url",
    "personal_website",
)
# Every profile column that describes the person, as it is when nothing is known.
CLEARED_PROFILE: dict[str, Any] = {
    **dict.fromkeys(PROFILE_FIELDS),
    "linkedin_summary": None,
    "linkedin_follower_count": None,
    "twitter_bio": None,
    "twitter_follower_count": None,
    "twitter_recent_topics": [],
    "avatar_url": None,
    "social_context": None,
}
# Company facts live only here, never on the profile.
COMPANY_FACT_FIELDS: tuple[str, ...] = (
    "company_headcount",
    "company_revenue_range",
    "company_funding_total_usd",
    "company_funding_stage",
    "company_last_funding_date",
    "company_technologies",
)
# Also the order rows are written in, so two writers cannot deadlock.
EVIDENCE_FIELDS: tuple[str, ...] = (*PROFILE_FIELDS, *COMPANY_FACT_FIELDS, "phone")

ENCRYPTED_FIELDS = frozenset(
    {
        "phone",
        "linkedin_url",
        "linkedin_headline",
        "twitter_handle",
        "facebook_url",
        "github_url",
        "personal_website",
    }
)
_URL_FIELDS = frozenset({"linkedin_url", "facebook_url", "github_url", "personal_website"})
_NUMBER_FIELDS = frozenset({"company_headcount", "company_funding_total_usd"})
_LIST_FIELDS = frozenset({"company_technologies"})
_NEVER_CONFLICT = frozenset({"company_technologies", "company_last_funding_date"})
_MAX_TEXT = 500
_MAX_LIST = 100

_row = EnrichmentFieldValue.__table__
_profile = EnrichmentProfile.__table__

_missing_key_logged = False


@dataclass(frozen=True)
class Recorded:
    """``updates`` are the profile columns to set (None clears one).

    status: ``recorded``; ``skipped`` (evidence could not be stored, so ``updates``
    only fills what is empty, unless the owner typed it); ``gone`` (no such visitor,
    or the visitor is now somebody else: write nothing at all).
    """

    status: str
    updates: dict[str, Any] = dataclass_field(default_factory=dict)

    @property
    def gone(self) -> bool:
        return self.status == "gone"


# ─────────────────────────── values ───────────────────────────


def _clean(field: str, value: Any) -> Any | None:
    """The value in the one type its field allows, or None.

    PDL's cheaper plans send true/false where the documentation shows text.
    """
    if value is None or isinstance(value, bool):
        return None
    if field in _NUMBER_FIELDS:
        return number(value)
    if field in _LIST_FIELDS:
        if not isinstance(value, (list, tuple)):
            return None
        names = [name[:_MAX_TEXT] for v in value if (name := text(v))]
        return names[:_MAX_LIST] or None
    if field == "company_size" and isinstance(value, int):
        value = str(value)
    if (value := text(value)) is None:
        return None
    limit = _profile.c[field].type.length if field in PROFILE_FIELDS else _MAX_TEXT
    if len(value) > limit:
        # Half a URL points somewhere else.
        return None if field in _URL_FIELDS else value[:limit]
    return value


def _clean_all(values: dict[str, Any], source: str) -> dict[str, Any]:
    cleaned = {f: _clean(f, values.get(f)) for f in EVIDENCE_FIELDS}
    dropped = [f for f, v in cleaned.items() if v is None and values.get(f)]
    if dropped:
        logger.warning("enrichment_value_dropped", source=source, fields=dropped)
    return {f: v for f, v in cleaned.items() if v is not None}


def _size_range(value: Any) -> tuple[float, float] | None:
    """'11-50' -> (11, 50), '10001+' -> (10001, inf), '40' -> (40, 40)."""
    text = re.sub(r"[,\s]", "", str(value))
    if match := re.fullmatch(r"(\d+)(?:-|–|to)(\d+)", text):
        return float(match[1]), float(match[2])
    if match := re.fullmatch(r"(\d+)(\+?)", text):
        low = float(match[1])
        return low, float("inf") if match[2] else low
    return None


def normalize_for_compare(field: str, value: Any) -> Any:
    """The form in which two spellings of one value are equal."""
    if field == "company_name":
        # Imported here: the detector imports the enricher, which imports this.
        from apps.api.services.job_change_detector import _normalize_company

        return _normalize_company(str(value)) or str(value).casefold()
    if field in _URL_FIELDS:
        text = str(value).strip()
        try:
            parts = urlsplit(text if "//" in text else f"//{text}")
        except ValueError:
            return text.casefold()
        host = parts.netloc.lower().removeprefix("www.")
        return host + parts.path.rstrip("/")
    if field == "twitter_handle":
        return str(value).strip().rstrip("/").rsplit("/", 1)[-1].lstrip("@").casefold()
    if field == "phone":
        return re.sub(r"\D", "", str(value))
    if field in _LIST_FIELDS:
        return tuple(sorted(str(v).casefold() for v in value))
    if field in _NUMBER_FIELDS:
        return float(value)
    if field == "company_size" and (size := _size_range(value)):
        return size
    return " ".join(str(value).casefold().split())


def values_agree(field: str, a: Any, b: Any) -> bool:
    left, right = normalize_for_compare(field, a), normalize_for_compare(field, b)
    if left == right:
        return True
    if field == "company_size" and isinstance(left, tuple) and isinstance(right, tuple):
        # A single number agrees with the range it falls in.
        for point, span in ((left, right), (right, left)):
            if point[0] == point[1] and span[0] <= point[0] <= span[1]:
                return True
    return False


def has_conflict(field: str, values: Iterable[Any]) -> bool:
    """Whether real answers disagree. Leave out ``email_domain``: a name guessed from
    an address ("Getbeam") is not a second opinion about the company ("Beam")."""
    if field in _NEVER_CONFLICT:
        return False
    return any(not values_agree(field, a, b) for a, b in combinations(list(values), 2))


def decode(field: str, value: Any, ciphertext: str | None) -> Any | None:
    if ciphertext is None:
        return value
    try:
        return json.loads(decrypt_pii(ciphertext) or "null")
    except ValueError:
        logger.warning("enrichment_evidence_unreadable", field=field)
        return None


def encryption_ready() -> bool:
    """False without a working key: encrypt_pii would then store plain text."""
    global _missing_key_logged
    if (settings.pii_hmac_key or settings.encryption_key) and _get_fernet() is not None:
        return True
    if not _missing_key_logged:
        logger.warning("enrichment_evidence_off_no_encryption_key")
        _missing_key_logged = True
    return False


# ─────────────────────────── visitor ───────────────────────────


async def lock_visitor(db: AsyncSession, site_id: str, visitor_id: str) -> bool:
    """Hold the visitor row until commit. False when the visitor was erased.

    Autoflush is off so that waiting for the lock never happens with half-written
    rows of our own in the way.
    """
    with db.no_autoflush:
        found = await db.execute(
            select(Visitor.id)
            .where(Visitor.site_id == site_id, Visitor.visitor_id == visitor_id)
            .with_for_update(key_share=True)
        )
    return found.first() is not None


async def current_identity(db: AsyncSession, site_id: str, visitor_id: str) -> Identity:
    """Address and name that say who this visitor is now: their own, or those of the
    visitor they were merged into."""
    merged_into = (
        select(Visitor.canonical_visitor_id)
        .where(Visitor.site_id == site_id, Visitor.visitor_id == visitor_id)
        .scalar_subquery()
    )
    row = IdentifiedVisitor
    found = (
        await db.execute(
            select(row.email, row.full_name)
            .where(
                row.site_id == site_id,
                or_(row.visitor_id == visitor_id, row.visitor_id == merged_into),
            )
            .order_by((row.visitor_id == visitor_id).desc())
            .limit(1)
        )
    ).first()
    return (found.email, found.full_name) if found else (None, None)


async def current_email(db: AsyncSession, site_id: str, visitor_id: str) -> str | None:
    return (await current_identity(db, site_id, visitor_id))[0]


async def _rows(db: AsyncSession, site_id: str, visitor_id: str) -> list[Any]:
    return list(
        (
            await db.execute(
                select(_row).where(_row.c.site_id == site_id, _row.c.visitor_id == visitor_id)
            )
        ).all()
    )


async def _columns(db: AsyncSession, site_id: str, visitor_id: str) -> dict[str, Any]:
    found = (
        await db.execute(
            select(*(_profile.c[f] for f in PROFILE_FIELDS)).where(
                _profile.c.site_id == site_id, _profile.c.visitor_id == visitor_id
            )
        )
    ).first()
    return {f: v for f, v in found._mapping.items() if v} if found else {}


# ─────────────────────────── writing ───────────────────────────


async def record(
    db: AsyncSession,
    *,
    site_id: str,
    visitor_id: str,
    source: str,
    values: dict[str, Any],
    subject_email: str | None,
    subject_name: str | None = None,
    fetched_at: datetime | None = None,
    confidence: float | None = None,
    confidence_basis: str | None = None,
    source_url: str | None = None,
    corroborated_change: bool = False,
) -> Recorded:
    """Store what ``source`` said and work out which profile columns change.

    ``values`` may hold any keys; only evidence fields are used, and an empty value
    never removes an existing one. ``subject_email`` and ``subject_name`` are the
    identity the source was asked about. ``corroborated_change`` is for a confirmed job
    change, which outranks every source except what the owner typed.

    Holds the visitor lock on return. The caller applies ``updates`` and commits.
    """
    if not await lock_visitor(db, site_id, visitor_id):
        logger.info("enrichment_evidence_visitor_gone", visitor_id=visitor_id[:8])
        return Recorded("gone")

    with db.no_autoflush:
        now = await current_identity(db, site_id, visitor_id)
    # What the owner typed is about this visitor whoever they are.
    if source != "manual" and subject_email:
        if not same_identity((subject_email, subject_name), now):
            logger.info("enrichment_evidence_other_person", visitor_id=visitor_id[:8])
            return Recorded("gone")
    email = now[0] or subject_email

    cleaned = _clean_all(values, source)
    if not encryption_ready():
        return await _without_evidence(db, site_id, visitor_id, cleaned, source, corroborated_change)
    try:
        with db.no_autoflush:
            async with db.begin_nested():
                if email:
                    # Imported here: it imports this module.
                    from apps.api.services.identity_history import set_strays_aside

                    await set_strays_aside(db, site_id, visitor_id, email)
                updates = await _store(
                    db,
                    keys={"site_id": site_id, "visitor_id": visitor_id},
                    source=source,
                    cleaned=cleaned,
                    subject=email_hash(email) if email else None,
                    identity=(email, now[1] or subject_name),
                    details={
                        "fetched_at": fetched_at,
                        "confidence": confidence,
                        "confidence_basis": confidence_basis,
                        "source_url": source_url,
                    },
                    corroborated_change=corroborated_change,
                )
    except Exception as exc:
        # The type only: a driver error repeats the row, which holds personal data.
        logger.warning(
            "enrichment_evidence_write_failed",
            visitor_id=visitor_id[:8],
            error_type=type(exc).__name__,
        )
        return await _without_evidence(
            db, site_id, visitor_id, cleaned, source, corroborated_change
        )
    return Recorded("recorded", updates)


async def _without_evidence(
    db: AsyncSession,
    site_id: str,
    visitor_id: str,
    cleaned: dict[str, Any],
    source: str,
    corroborated_change: bool,
) -> Recorded:
    """Without evidence a replaced value would be lost, so a provider only fills gaps."""
    shown: dict[str, Any] = {}
    if source != "manual" and not corroborated_change:
        with db.no_autoflush:
            shown = await _columns(db, site_id, visitor_id)
    return Recorded(
        "skipped",
        {f: v for f, v in cleaned.items() if f in PROFILE_FIELDS and not shown.get(f)},
    )


async def _store(
    db: AsyncSession,
    *,
    keys: dict[str, str],
    source: str,
    cleaned: dict[str, Any],
    subject: str | None,
    identity: Identity,
    details: dict[str, Any],
    corroborated_change: bool,
) -> dict[str, Any]:
    columns = await _columns(db, **keys)
    updates: dict[str, Any] = {}
    # known[field][source] = value
    known: dict[str, dict[str, Any]] = {}
    for row in await _rows(db, **keys):
        if (value := decode(row.field, row.value, row.value_ciphertext)) is not None:
            known.setdefault(row.field, {})[row.source] = value

    if corroborated_change:
        from apps.api.services.identity_history import set_company_facts_aside

        await set_company_facts_aside(db, **keys, email=identity[0], full_name=identity[1])

    held_back = (
        frozenset()
        if corroborated_change or source == "manual"
        else await _replaced_by_job_change(db, keys, cleaned, columns)
    )

    for name in EVIDENCE_FIELDS:
        if name not in cleaned:
            continue
        value, shown = cleaned[name], columns.get(name)
        before = known.get(name, {})
        others = {s: v for s, v in before.items() if s != source}
        if name in PROFILE_FIELDS:
            wins = name not in held_back and _wins(
                name, source, others, shown, before.get(source), corroborated_change
            )
            # Keep a shown value that no stored source accounts for. When this source
            # simply corrects itself there is nothing to keep.
            backing = before if wins else others
            if shown and shown != value:
                if not any(values_agree(name, v, shown) for v in backing.values()):
                    await _upsert(db, keys, name, "unrecorded", shown, subject, {})
            if wins:
                updates[name] = value
        await _upsert(db, keys, name, source, value, subject, details)
    return updates


def _wins(
    field: str,
    source: str,
    others: dict[str, Any],
    shown: Any,
    own: Any,
    corroborated_change: bool,
) -> bool:
    """Whether this source's value is the one to show."""
    if corroborated_change:
        return "manual" not in others
    if source == "email_domain":
        # A company guessed from a domain replaces only an earlier guess. A shown
        # value of unknown origin probably came from a provider.
        return not others and (
            not shown or (own is not None and values_agree(field, own, shown))
        )
    return all(SOURCE_RANK[source] < SOURCE_RANK[other] for other in others)


async def _replaced_by_job_change(
    db: AsyncSession, keys: dict[str, str], cleaned: dict[str, Any], columns: dict[str, Any]
) -> frozenset[str]:
    """Columns this answer may not move back to the employer the person has left."""
    if not cleaned.get("company_name") or not columns.get("company_name"):
        return frozenset()
    latest = await latest_job_change(db, **keys)
    if (
        latest is not None
        and latest.prior_company
        and latest.new_company
        and values_agree("company_name", latest.prior_company, cleaned["company_name"])
        and values_agree("company_name", latest.new_company, columns["company_name"])
    ):
        return frozenset({"company_name", "job_title"})
    return frozenset()


async def latest_job_change(db: AsyncSession, site_id: str, visitor_id: str) -> Any | None:
    return (
        await db.execute(
            select(JobChangeEvent.prior_company, JobChangeEvent.new_company)
            .where(JobChangeEvent.site_id == site_id, JobChangeEvent.visitor_id == visitor_id)
            .order_by(JobChangeEvent.detected_at.desc())
            .limit(1)
        )
    ).first()


async def _upsert(
    db: AsyncSession,
    keys: dict[str, str],
    field: str,
    source: str,
    value: Any,
    subject: str | None,
    details: dict[str, Any],
) -> None:
    encrypted = field in ENCRYPTED_FIELDS
    stored = {
        "subject_bidx": subject,
        "value": None if encrypted else value,
        "value_ciphertext": encrypt_pii(json.dumps(value)) if encrypted else None,
        "fetched_at": details.get("fetched_at"),
        "confidence": details.get("confidence"),
        "confidence_basis": details.get("confidence_basis"),
        "source_url": details.get("source_url"),
    }
    await db.execute(
        pg_insert(_row)
        .values(**keys, field=field, source=source, **stored)
        .on_conflict_do_update(
            constraint="uq_enrichment_field_value",
            # Core skips the model's onupdate.
            set_={**stored, "updated_at": func.now()},
        )
    )


# ─────────────────────────── reading ───────────────────────────


def visible_fields() -> frozenset[str]:
    """Fields the dashboard may show with today's flags."""
    hidden: set[str] = set()
    if not settings.enrichment_extended_fields_enabled:
        hidden.update((*COMPANY_FACT_FIELDS, "linkedin_headline"))
    if not settings.provider_phone_enabled:
        hidden.add("phone")
    return frozenset(EVIDENCE_FIELDS) - hidden


async def load_evidence(
    db: AsyncSession, site_id: str, visitor_id: str, *, fields: Iterable[str] = EVIDENCE_FIELDS
) -> dict[str, dict[str, Any]]:
    """``{field: {status, conflict, sources}}``, best source first.

    Pass ``fields=visible_fields()`` for the dashboard. The default is everything we
    hold, for the subject export. Evidence about a previous person is left out.
    ``displayed`` marks the source of the value on the profile, or the best source
    for a field with no profile column.
    """
    email = await current_email(db, site_id, visitor_id)
    subject = email_hash(email) if email else None
    columns = await _columns(db, site_id, visitor_id)
    by_field: dict[str, list[dict[str, Any]]] = {}
    for row in await _rows(db, site_id, visitor_id):
        if row.subject_bidx != subject:
            continue
        value = decode(row.field, row.value, row.value_ciphertext)
        if value is None:
            continue
        by_field.setdefault(row.field, []).append(
            {
                "value": value,
                "source": row.source,
                "fetched_at": row.fetched_at,
                "confidence": row.confidence,
                "confidence_basis": row.confidence_basis,
                "source_url": row.source_url,
                "displayed": False,
            }
        )

    evidence: dict[str, dict[str, Any]] = {}
    wanted = frozenset(fields)
    for name in EVIDENCE_FIELDS:
        if name not in wanted:
            continue
        sources = sorted(by_field.get(name, []), key=lambda s: SOURCE_RANK[s["source"]])
        shown = columns.get(name)
        if not sources and not shown:
            continue
        if name not in PROFILE_FIELDS:
            match = sources[0]
        else:
            match = next((s for s in sources if s["value"] == shown), None) or next(
                (s for s in sources if shown and values_agree(name, s["value"], shown)), None
            )
        if match:
            match["displayed"] = True
        evidence[name] = {
            "status": "recorded" if sources else "not_recorded",
            "conflict": has_conflict(
                name, [s["value"] for s in sources if s["source"] != "email_domain"]
            ),
            "sources": sources,
        }
    return evidence
