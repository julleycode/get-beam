"""Why to contact someone now, each reason with its evidence. No model involved.

``build_reasons`` is pure: the same signals always give the same list, in a fixed
order. It answers with an empty list for anyone Beam may not contact, and for bots
and agents.

The owner sees all of the evidence. A draft does not: ``draft_facts`` leaves out
pages, dates and visit counts, so the model cannot tell a person what they were
seen doing.
"""

from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.agents.prompt_safety import strip_url
from apps.api.config import settings
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.enrichment_evidence import EnrichmentFieldValue
from apps.api.models.job_change_event import JobChangeEvent
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.services.agent_intent_signals import is_commercial_page
from apps.api.services.enrichment_evidence import load_evidence, values_agree, visible_fields
from apps.api.services.identity_classification import (
    is_emailable_identity,
    is_graph_candidate_provider,
    is_verified_identity,
)
from apps.api.services.pii_crypto import email_hash
from apps.api.services.signal_angle import (
    JOB_CHANGE_WINDOW_DAYS,
    REPEAT_VISIT_SESSIONS,
    _page_urls,
)
from apps.api.services.suppression import is_email_suppressed_any

logger = structlog.get_logger()

RECENT_VISIT_DAYS = 14
MAX_PAGES = 5
FACT_FIELDS = (
    "company_headcount",
    "company_funding_total_usd",
    "company_funding_stage",
    "company_last_funding_date",
)
# One name for every commercial page the intent signals know.
PAGE_NAMES = {
    "/pricing": "pricing",
    "/plans": "plans",
    "/demo": "demo",
    "/signup": "sign-up",
    "/trial": "trial",
    "/compare": "comparison",
    "/vs": "comparison",
}
_SUPPRESSED_SCOPES = ("do_not_email", "do_not_process", "do_not_sell", "erased")
_STOP_FLAGS = (
    "do_not_resolve",
    "is_abuse_flagged",
    "is_bot_suspect",
    "is_agent_operated",
    "is_agent_derived",
)
_VISITOR_COLUMNS = (
    "visitor_id",
    "canonical_visitor_id",
    "identity_status",
    "pages_visited",
    "ai_source",
    "total_sessions",
    "first_seen",
    "last_seen",
    *_STOP_FLAGS,
)


# ─────────────────────────── deciding ───────────────────────────


def _may_contact(visitor: Any, identity: Any | None, merged_into: Any | None) -> bool:
    people = [row for row in (visitor, identity, merged_into) if row is not None]
    if any(getattr(row, flag, False) for row in people for flag in _STOP_FLAGS):
        return False
    if identity is None or identity.do_not_email:
        return False
    provider = identity.resolution_provider
    if not is_emailable_identity(
        provider, identity.source_agent_visit_id, identity.is_abuse_flagged
    ):
        return False
    # Same rule as the campaign sender: an unconfirmed guess waits for a human.
    status = (merged_into or visitor).identity_status
    return (
        not is_graph_candidate_provider(provider)
        or settings.candidate_outreach_enabled
        or is_verified_identity(status)
    )


def _utc(value: datetime) -> datetime:
    """Visitor timestamps are stored as UTC without a zone."""
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _evidence(kind: str, value: Any, source: str, observed_at: datetime | None) -> dict[str, Any]:
    return {"kind": kind, "value": value, "source": source, "observed_at": observed_at}


def _reason(code: str, label: str, evidence: list[dict[str, Any]]) -> dict[str, Any]:
    return {"code": code, "label": label, "evidence": evidence}


def _commercial_pages(pages: Any) -> dict[str, str]:
    """{stripped URL: page name}, sorted so the result does not depend on order."""
    found = {}
    for url in _page_urls(pages):
        try:
            path = urlsplit(url).path
        except ValueError:
            continue
        if is_commercial_page(path):
            found[strip_url(url)] = PAGE_NAMES["/" + path.lower().split("/")[1]]
    return dict(sorted(found.items())[:MAX_PAGES])


def build_reasons(
    visitor: Any,
    identity: Any | None,
    *,
    merged_into: Any | None = None,
    suppressed: bool = False,
    job_change: Any | None = None,
    company_now: str | None = None,
    facts: dict[str, dict[str, Any]] | None = None,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """``[{code, label, evidence: [{kind, value, source, observed_at}]}]``.

    ``merged_into`` is the visitor that holds the identity when this one was merged.
    ``company_now`` is the employer on the profile; ``facts`` comes from
    ``load_evidence``.
    """
    if suppressed or not _may_contact(visitor, identity, merged_into):
        return []
    now = now or datetime.now(timezone.utc)
    reasons = []

    if (
        job_change is not None
        and now - _utc(job_change.detected_at) <= timedelta(days=JOB_CHANGE_WINDOW_DAYS)
        and job_change.new_company
        and company_now
        # An event outlives its person: when the visitor turns out to be somebody
        # else, or the owner corrects the employer, the profile no longer matches.
        and values_agree("company_name", job_change.new_company, company_now)
    ):
        when = _utc(job_change.detected_at)
        source = job_change.corroboration_signal or "job_change_check"
        companies = (
            ("previous_company", job_change.prior_company),
            ("new_company", job_change.new_company),
        )
        reasons.append(
            _reason(
                "job_change",
                "Changed employer recently",
                [_evidence(kind, name, source, when) for kind, name in companies if name],
            )
        )

    last_seen = _utc(visitor.last_seen)
    if now - last_seen <= timedelta(days=RECENT_VISIT_DAYS):
        day = last_seen.date().isoformat()
        last_visit = _evidence("last_visit", day, "site_visits", last_seen)
        if pages := _commercial_pages(visitor.pages_visited):
            names = ", ".join(dict.fromkeys(pages.values()))
            reasons.append(
                _reason(
                    "commercial_pages",
                    f"Viewed {names}; last visit on {day}",
                    # No time per page is stored, so none is claimed.
                    [*(_evidence("page", url, "site_visits", None) for url in pages), last_visit],
                )
            )
        if visitor.ai_source:
            arrived = _evidence(
                "ai_source", visitor.ai_source, "site_visits", _utc(visitor.first_seen)
            )
            reasons.append(
                _reason("ai_referral", "Arrived from an AI assistant", [arrived, last_visit])
            )
        if (visitor.total_sessions or 0) >= REPEAT_VISIT_SESSIONS:
            sessions = _evidence("sessions", visitor.total_sessions, "site_visits", None)
            reasons.append(_reason("repeat_visits", "Keeps coming back", [sessions, last_visit]))

    if reasons and facts:
        # Every source, not only the one shown: they may disagree.
        known = [
            _evidence(field, source["value"], source["source"], source["fetched_at"])
            for field in FACT_FIELDS
            for source in facts.get(field, {}).get("sources", [])
        ]
        if known:
            reasons.append(_reason("company_fact", "Company size or funding", known))
    return reasons


# ─────────────────────────── drafting ───────────────────────────

_DRAFT_NOTES = {
    "job_change": "They recently changed employer.",
    "commercial_pages": "They may be weighing up cost or how to get started.",
    "ai_referral": "They have probably read a summary of what we offer already.",
    "repeat_visits": "They seem to have a continuing interest in this topic.",
    "company_fact": "Background on their company.",
}
_DRAFT_KINDS = frozenset({"previous_company", "new_company", *FACT_FIELDS})


def draft_facts(reasons: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The part of the reasons a draft may know. Company values come from providers
    and are hostile until cleaned and fenced, which ``generate_draft`` does."""
    facts = []
    for reason in reasons:
        fact = {"note": _DRAFT_NOTES[reason["code"]]}
        for item in reason["evidence"]:
            kind = item["kind"]
            if kind not in _DRAFT_KINDS:
                continue
            values = [e["value"] for e in reason["evidence"] if e["kind"] == kind]
            # Sources that disagree: leave it out rather than state a wrong figure.
            if all(value == values[0] for value in values):
                fact[kind] = values[0]
        if reason["code"] != "company_fact" or len(fact) > 1:
            facts.append(fact)
    return facts


# ─────────────────────────── reading ───────────────────────────


async def load_reasons(db: AsyncSession, visitor: Visitor) -> list[dict[str, Any]]:
    """Read the signals for one visitor and build the reasons."""
    site_id, visitor_id = visitor.site_id, visitor.visitor_id
    # Fresh values: an opt-out may have arrived after this object was loaded.
    seen = await _visitor(db, site_id, visitor_id)
    if seen is None:
        return []
    owner_id = seen.canonical_visitor_id or visitor_id
    merged_into = await _visitor(db, site_id, owner_id) if owner_id != visitor_id else None

    def of_owner(*columns: Any) -> Any:
        model = columns[0].class_
        return select(*columns).where(model.site_id == site_id, model.visitor_id == owner_id)

    identity = (
        await db.execute(
            of_owner(
                IdentifiedVisitor.email,
                IdentifiedVisitor.do_not_email,
                IdentifiedVisitor.resolution_provider,
                IdentifiedVisitor.source_agent_visit_id,
                IdentifiedVisitor.is_abuse_flagged,
                IdentifiedVisitor.is_bot_suspect,
                IdentifiedVisitor.is_agent_operated,
            )
        )
    ).first()
    if not _may_contact(seen, identity, merged_into):
        return []
    if identity.email and await is_email_suppressed_any(db, identity.email, _SUPPRESSED_SCOPES):
        return []
    if settings.company_exclusion_enabled:
        from apps.api.services.company_exclusion import excluded_visitor_ids

        if await excluded_visitor_ids(db, site_id, [visitor_id]):
            return []

    job_change = (
        await db.execute(
            of_owner(
                JobChangeEvent.prior_company,
                JobChangeEvent.new_company,
                JobChangeEvent.detected_at,
                JobChangeEvent.corroboration_signal,
            )
            .order_by(JobChangeEvent.detected_at.desc())
            .limit(1)
        )
    ).first()
    if job_change and not await _same_person_since(
        db, site_id, owner_id, identity.email, job_change.detected_at
    ):
        job_change = None
    company_now = (
        await db.execute(of_owner(EnrichmentProfile.company_name))
    ).scalar_one_or_none()
    allowed = visible_fields().intersection(FACT_FIELDS)
    return build_reasons(
        seen,
        identity,
        merged_into=merged_into,
        job_change=job_change,
        company_now=company_now,
        facts=await load_evidence(db, site_id, owner_id, fields=allowed) if allowed else None,
    )


async def _same_person_since(
    db: AsyncSession, site_id: str, visitor_id: str, email: str | None, since: datetime
) -> bool:
    """Whether the visitor already had this address at ``since``.

    A job-change event does not say whose it is. Recording one also stores evidence
    under the person's address. Both move to history together when the identity
    changes, but events from before that rule may still be about somebody else. So a
    row for today's address that is as old as the event is the proof; without one,
    nothing is claimed. The owner's own entries are no proof: they are recorded for
    whoever the visitor is when they are typed.
    """
    if not email:
        return False
    row = EnrichmentFieldValue
    return bool(
        await db.scalar(
            select(row.id)
            .where(
                row.site_id == site_id,
                row.visitor_id == visitor_id,
                row.source != "manual",
                row.subject_bidx == email_hash(email),
                row.created_at <= since,
            )
            .limit(1)
        )
    )


async def _visitor(db: AsyncSession, site_id: str, visitor_id: str) -> Any | None:
    return (
        await db.execute(
            select(*(getattr(Visitor, name) for name in _VISITOR_COLUMNS)).where(
                Visitor.site_id == site_id, Visitor.visitor_id == visitor_id
            )
        )
    ).first()


async def reasons_if_enabled(db: AsyncSession, visitor: Visitor) -> list[dict[str, Any]] | None:
    """Reasons, or None when the feature is off or could not be read. Never raises,
    and a failed read leaves the caller's transaction usable."""
    if not settings.reach_out_reasons_enabled:
        return None
    try:
        async with db.begin_nested():
            return await load_reasons(db, visitor)
    except Exception as exc:
        # The type only: a driver error can repeat the row.
        logger.warning(
            "reach_out_reasons_failed",
            visitor_id=visitor.visitor_id[:8],
            error_type=type(exc).__name__,
        )
        return None
