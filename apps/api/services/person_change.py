"""When the person behind a visitor turns out to be somebody else.

One rule: values that describe the previous person are cleared, never carried over
to the new one. Showing nothing is better than showing somebody else's job.

The rule is applied in two places:

- ``settle_identity_change`` runs where a stored identity is overwritten (manual
  identify, a new match after a rejected one, a merge). Both people are known there.
- ``describes_someone_else`` runs in the enricher, for profiles whose identity
  changed before this rule existed.
"""

import re
import unicodedata
from typing import Any

import structlog
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.enrichment_evidence import EnrichmentFieldValue
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.services.enrichment_evidence import (
    CLEARED_PROFILE,
    PROFILE_FIELDS,
    current_email,
    encryption_ready,
    lock_visitor,
    values_agree,
)
from apps.api.services.pii_crypto import email_hash

logger = structlog.get_logger()

_IDENTITY_DETAILS = (
    "full_name",
    "phone",
    "city",
    "region",
    "country",
    "gender",
    "age_range",
    "confirmed_at",
)
_LINK_FIELDS = ("linkedin_url", "twitter_handle", "github_url", "facebook_url")

_row = EnrichmentFieldValue.__table__


def _words(value: str | None) -> list[str]:
    plain = unicodedata.normalize("NFKD", value or "")
    plain = "".join(c for c in plain if not unicodedata.combining(c)).casefold()
    return re.findall(r"[^\W\d_]+", plain)


def _local(email: str | None) -> str:
    return (email or "").strip().casefold().rpartition("@")[0]


def _spells(name: str | None, email: str | None) -> bool:
    """Whether the address is this first and last name: jane.doe@, doejane@."""
    words, local = _words(name), _words(_local(email))
    if len(words) < 2:
        return False
    first, last = words[0], words[-1]
    return {first, last} <= set(local) or "".join(local) in (first + last, last + first)


def same_person(
    old_email: str | None, old_name: str | None, new_email: str | None, new_name: str | None
) -> bool:
    """Whether a changed identity is still the same human being.

    Yes only for the same address, the same first and last name, or, when one side
    has no name, an address that spells the other side's name (or the same
    first.last@ at another company). Anything less certain counts as somebody else.
    """
    if old_email and new_email and old_email.strip().casefold() == new_email.strip().casefold():
        return True
    old, new = _words(old_name), _words(new_name)
    if old and new:
        return len(old) > 1 and len(new) > 1 and (old[0], old[-1]) == (new[0], new[-1])
    if old or new:
        return _spells(old_name, new_email) or _spells(new_name, old_email)
    return _local(old_email) == _local(new_email) and len(_words(_local(new_email))) > 1


async def forget_person(db: AsyncSession, visitor: Visitor) -> None:
    """Clear everything stored about the person this visitor was. The caller commits.

    Hold the visitor lock. ``social_context_updated_at`` stays: it holds no personal
    data and meters the daily research budget.
    """
    keys = {"site_id": visitor.site_id, "visitor_id": visitor.visitor_id}
    try:
        async with db.begin_nested():
            await db.execute(delete(_row).filter_by(**keys))
    except Exception as exc:
        logger.warning(
            "enrichment_evidence_clear_failed",
            visitor_id=keys["visitor_id"][:8],
            error_type=type(exc).__name__,
        )
    # Through the ORM: its hooks clear the encrypted copies as well.
    profile = (
        await db.execute(
            select(EnrichmentProfile)
            .filter_by(**keys)
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if profile is not None:
        for column, empty in CLEARED_PROFILE.items():
            setattr(profile, column, empty)
        profile.enrichment_completeness = 0.0
    visitor.enrichment_status = "pending"
    logger.info("previous_person_cleared", visitor_id=keys["visitor_id"][:8])


async def settle_identity_change(
    db: AsyncSession,
    visitor: Visitor,
    known: IdentifiedVisitor,
    *,
    email: str | None,
    full_name: str | None,
) -> bool:
    """Call before ``known`` is replaced by a new identity, with the visitor locked
    and in the transaction that replaces it. True when it is another person: then
    what was known about the old one is gone, including the details on ``known``."""
    if not same_person(known.email, known.full_name, email, full_name):
        await forget_person(db, visitor)
        for column in _IDENTITY_DETAILS:
            setattr(known, column, None)
        return True

    old, new = (email_hash(e) if e else None for e in (known.email, email))
    if old != new:
        # Same person, new address: their evidence follows them.
        try:
            async with db.begin_nested():
                await db.execute(
                    update(_row)
                    .filter_by(site_id=visitor.site_id, visitor_id=visitor.visitor_id)
                    .where(_row.c.subject_bidx.is_not_distinct_from(old))
                    .values(subject_bidx=new, updated_at=func.now())
                )
        except Exception as exc:
            logger.warning(
                "enrichment_evidence_move_failed",
                visitor_id=visitor.visitor_id[:8],
                error_type=type(exc).__name__,
            )
    return False


async def still_current(
    db: AsyncSession, site_id: str, visitor_id: str, email: str | None
) -> bool:
    """Lock the visitor and say whether ``email`` is still who they are. Call after a
    slow lookup and before saving what it found. The lock lasts until commit."""
    if not await lock_visitor(db, site_id, visitor_id):
        return False
    with db.no_autoflush:
        now = await current_email(db, site_id, visitor_id)
    return (now or "").casefold() == (email or "").casefold()


def _tied(
    columns: dict[str, Any], email: str, full_name: str | None, found: dict | None
) -> bool:
    """Whether anything connects these stored values with this person."""
    if found and found.get("linkedin_url") and columns.get("linkedin_url"):
        return values_agree("linkedin_url", found["linkedin_url"], columns["linkedin_url"])
    if any(
        found and found.get(f) and columns.get(f) and values_agree(f, found[f], columns[f])
        for f in ("company_name", *_LINK_FIELDS)
    ):
        return True
    # Imported here: the enricher imports this module.
    from apps.api.services.enricher import _domain_enrichment

    employer = _words((_domain_enrichment(email) or {}).get("company_name"))
    company = "".join(_words(columns.get("company_name")))
    if employer and company and "".join(employer) in company:
        return True
    name, local = _words(full_name), _words(_local(email))
    links = [
        "".join(_words(str(columns[f]).rstrip("/").rsplit("/", 1)[-1]))
        for f in _LINK_FIELDS
        if columns.get(f)
    ]
    # Both names, or the same user name. A first name alone fits too many people.
    return any(
        link == "".join(local)
        or any(len(w) > 1 and w[0] in link and w[-1] in link for w in (name, local))
        for link in links
    )


async def describes_someone_else(
    db: AsyncSession,
    site_id: str,
    visitor_id: str,
    *,
    email: str,
    full_name: str | None,
    found: dict | None,
    answered: bool,
) -> bool:
    """Whether the stored profile is about somebody other than the owner of ``email``.

    Evidence says so directly. A profile from before evidence existed does not say
    whose it is: once the providers have answered about ``email``, it has to be tied
    to this person by employer, link or name, and otherwise counts as someone else's.
    """
    if not encryption_ready():
        return False  # no evidence is kept, so nothing can be told apart
    try:
        async with db.begin_nested():
            subjects = {
                subject
                for (subject,) in await db.execute(
                    select(_row.c.subject_bidx)
                    .filter_by(site_id=site_id, visitor_id=visitor_id)
                    .distinct()
                )
            }
    except Exception as exc:
        logger.warning(
            "enrichment_evidence_read_failed",
            visitor_id=visitor_id[:8],
            error_type=type(exc).__name__,
        )
        return False
    if subjects:
        return subjects != {email_hash(email)}
    if not answered:
        return False
    stored = (
        await db.execute(
            select(*(getattr(EnrichmentProfile, f) for f in PROFILE_FIELDS)).filter_by(
                site_id=site_id, visitor_id=visitor_id
            )
        )
    ).first()
    columns = {f: v for f, v in stored._mapping.items() if v} if stored else {}
    return bool(columns) and not _tied(columns, email, full_name, found)
