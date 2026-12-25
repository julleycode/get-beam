"""Cached answers about one person, and how to forget them.

Every key is a hash, so an erasure has to work out which keys a person could have.
``person_cache_keys`` does that from the stored rows, so it must run before they are
deleted; delete the keys only after that delete has committed.

A lookup that is still running can write its answer after the erasure has cleared
the keys. ``forget_if_erased`` closes that gap: call it right after writing. Either
the write came first and the erasure clears it, or the visitor is already gone and
this does.
"""

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable
from itertools import islice
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.enrichment_evidence import EnrichmentFieldValue
from apps.api.models.job_change_event import JobChangeEvent
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.models.visitor_email import VisitorEmail
from apps.api.services.pii_crypto import decrypt_pii
from apps.api.services.redis_client import get_redis

logger = structlog.get_logger()

_DELETE_BATCH = 500


def provider_cache_key(provider: str, scope: str | None, email: str) -> str:
    """Redis key of one person record. ``scope=None`` is the old shared shape,
    which is never read any more but still has to be cleared on erasure."""
    digest = hashlib.sha256(email.strip().lower().encode()).hexdigest()
    return ":".join(part for part in ("enrich", provider, scope, digest) if part)


def twitter_cache_key(handle: str) -> str:
    return f"enrich:twitter:{handle.strip().lower().lstrip('@')}"


async def forget_keys(keys: Iterable[str]) -> None:
    """Delete cached records. Never raises."""
    left = iter(keys)
    try:
        while batch := list(islice(left, _DELETE_BATCH)):
            await get_redis().delete(*batch)
    except Exception as exc:
        logger.warning("person_cache_clear_failed", error_type=type(exc).__name__)


async def forget_if_erased(
    db: AsyncSession, site_id: str, visitor_id: str, *keys: str | None
) -> None:
    """Drop what was just cached when its visitor has been deleted meanwhile."""
    # The caller may hold half-finished changes to the profile.
    with db.no_autoflush:
        found = await db.execute(
            select(Visitor.id).where(
                Visitor.site_id == site_id, Visitor.visitor_id == visitor_id
            )
        )
    if found.first() is None:
        await forget_keys(key for key in keys if key)


async def _read(db: AsyncSession, stmt) -> list[Any]:
    """The rows, or nothing when they cannot be read: a cache must never be the
    reason an erasure fails."""
    try:
        async with db.begin_nested():
            return list((await db.execute(stmt)).all())
    except Exception as exc:
        logger.warning("person_cache_keys_read_failed", error_type=type(exc).__name__)
        return []


def _stored(value: Any, ciphertext: str | None) -> Any:
    if ciphertext is None:
        return value
    try:
        return json.loads(decrypt_pii(ciphertext) or "null")
    except ValueError:
        return None


async def person_cache_keys(
    db: AsyncSession, site_id: str, owner_id: Any, visitor_id: str | None = None
) -> set[str]:
    """Every key that may hold a record about this visitor, or about every visitor
    of the site when none is named."""
    # Imported here: both import the enrichment modules.
    from apps.api.services import osint_scanner, paid_osint
    from apps.api.services.tinyfish_reader import cache_key as web_cache_key
    from apps.api.services.tinyfish_reader import domain_company

    def rows(model, *columns, where=()):
        scope = [model.site_id == site_id, *where]
        if visitor_id is not None:
            scope.append(model.visitor_id == visitor_id)
        return _read(db, select(model.visitor_id, *columns).where(*scope))

    emails: set[str] = set()
    handles: set[str] = set()
    names: dict[str, set[str]] = defaultdict(set)
    companies: dict[str, set[str]] = defaultdict(set)

    for vid, email, name in await rows(
        IdentifiedVisitor, IdentifiedVisitor.email, IdentifiedVisitor.full_name
    ):
        names[vid].add(name or "")
        companies[vid].add(domain_company(email)[0] or "")
        emails.add(email or "")
    for _, email in await rows(VisitorEmail, VisitorEmail.email):
        emails.add(email or "")
    for vid, company, handle in await rows(
        EnrichmentProfile, EnrichmentProfile.company_name, EnrichmentProfile.twitter_handle
    ):
        companies[vid].add(company or "")
        handles.add(handle or "")
    field = EnrichmentFieldValue
    for vid, name, value, ciphertext in await rows(
        field,
        field.field,
        field.value,
        field.value_ciphertext,
        where=[field.field.in_(("company_name", "twitter_handle"))],
    ):
        known = str(_stored(value, ciphertext) or "")
        if name == "company_name":
            companies[vid].add(known)
        else:
            handles.add(known)
    for vid, *employers in await rows(
        JobChangeEvent, JobChangeEvent.prior_company, JobChangeEvent.new_company
    ):
        companies[vid].update(e or "" for e in employers)

    keys = {
        provider_cache_key(provider, scope, email)
        for email in emails
        if email
        for provider in ("pdl", "apollo")
        for scope in (None, str(owner_id), f"site:{site_id}")
    }
    keys.update(
        module._cache_key(email)
        for email in emails
        if email
        for module in (osint_scanner, paid_osint)
    )
    keys.update(twitter_cache_key(handle) for handle in handles if handle)
    keys.update(
        web_cache_key(name, company)
        for vid, known_names in names.items()
        for name in known_names
        if name.strip()
        for company in companies[vid]
        if company.strip()
    )
    return keys
