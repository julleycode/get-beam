"""Headcount, revenue, funding and technologies from one paid company lookup.

Runs only when the person lookup brought none of them. Off by default: each answer
costs a provider credit.
"""

import hashlib
import json
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.models.visitor import Visitor
from apps.api.services.daily_cap import claim_daily_call
from apps.api.services.enrichment_evidence import COMPANY_FACT_FIELDS, load_evidence, record
from apps.api.services.identity_providers.base import ProviderUnavailableError
from apps.api.services.identity_providers.pdl import enrich_company_facts_by_domain
from apps.api.services.redis_client import get_redis
from apps.api.services.usage_logger import log_api_call

logger = structlog.get_logger()

CACHE_SECONDS = 30 * 86400


def _hostname(domain: Any) -> str | None:
    """'https://www.acme.com/about' -> 'acme.com'."""
    if not isinstance(domain, str) or not domain.strip():
        return None
    text = domain.strip().lower()
    try:
        host = urlsplit(text if "//" in text else f"//{text}").hostname
    except ValueError:
        return None
    return (host or "").removeprefix("www.") or None


async def add_company_facts(
    db: AsyncSession,
    visitor: Visitor,
    *,
    email: str,
    full_name: str | None = None,
    domain: str | None,
    cache_scope: str | None,
) -> None:
    """Look up and store facts about a visitor's company. Never raises.

    Call with nothing uncommitted: this makes a network call and commits.
    """
    # Imported here: the enricher imports this module.
    from apps.api.services.enricher import _FREE_MAIL_DOMAINS

    if not (settings.enrichment_extended_fields_enabled and settings.company_facts_lookup_enabled):
        return
    host = _hostname(domain)
    if not host or host in _FREE_MAIL_DOMAINS or not cache_scope:
        return
    try:
        if await load_evidence(
            db, visitor.site_id, visitor.visitor_id, fields=COMPANY_FACT_FIELDS
        ):
            return
        await db.commit()  # hold no connection during the lookup
        found = await _look_up(visitor, host, cache_scope)
        if not found:
            return
        await record(
            db,
            site_id=visitor.site_id,
            visitor_id=visitor.visitor_id,
            source="pdl",
            values=found["facts"],
            subject_email=email,
            subject_name=full_name,
            fetched_at=datetime.fromisoformat(found["fetched_at"]),
        )
        await db.commit()
    except Exception as exc:
        logger.warning(
            "company_facts_failed",
            visitor_id=visitor.visitor_id[:8],
            error_type=type(exc).__name__,
        )


async def _look_up(visitor: Visitor, host: str, cache_scope: str) -> dict | None:
    if not (settings.people_data_labs_api_key or settings.mock_external_apis):
        return None
    # Per owner: provider terms do not allow one customer's record to serve another.
    key = f"enrich:company_facts:{cache_scope}:{hashlib.sha256(host.encode()).hexdigest()}"
    try:
        cached = await get_redis().get(key)
        if cached is not None:
            return json.loads(cached)
    except Exception as exc:
        logger.debug("company_facts_cache_get_failed", error_type=type(exc).__name__)

    if not await claim_daily_call("company_facts", settings.company_facts_lookup_daily_cap):
        logger.info("company_facts_daily_cap_reached")
        return None
    try:
        facts = await enrich_company_facts_by_domain(host)
    except ProviderUnavailableError:
        # Already logged there. Not cached, so a later visitor tries again.
        return None
    found = (
        {"facts": facts, "fetched_at": datetime.now(timezone.utc).isoformat()} if facts else None
    )
    if not settings.mock_external_apis:
        await log_api_call(
            site_id=visitor.site_id,
            visitor_id=visitor.visitor_id,
            provider="pdl_company",
            category="enrichment",
            operation="company_enrich",
            success=facts is not None,
        )
    try:
        await get_redis().set(key, json.dumps(found), ex=CACHE_SECONDS)
    except Exception as exc:
        logger.debug("company_facts_cache_set_failed", error_type=type(exc).__name__)
    return found
