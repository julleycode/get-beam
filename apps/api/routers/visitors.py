import uuid
from datetime import datetime, timezone

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from sqlalchemy import delete, select, func, or_, update
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.models.api_usage import ApiUsageLog
from apps.api.models.database import get_db
from apps.api.models.email_verification import EmailVerification
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.enrichment_evidence import EnrichmentFieldValue
from apps.api.models.previous_identity import PreviousIdentity
from apps.api.models.site import Site
from apps.api.models.user import User
from apps.api.models.visitor import (
    IdentifiedVisitor,
    ResolutionLog,
    Visitor,
)
from apps.api.models.site import Site
from apps.api.models.visitor_email import VisitorEmail
from apps.api.dependencies import get_current_user, verify_site_access as _verify_site_access
from apps.api.routers.visitors_helpers import (
    _EXPORT_EVENT_CAP,
    _SKIP_REASON_LIMIT_KIND,
    _SKIP_REASON_MESSAGES,
    _build_visitor_filters,
    _compute_visitor_stat_counts,
    _coverage_note,
    _resolution_skip_reason,
    _row_to_dict,
    _run_osint_scan_job,
    _run_resolution_job,
    _run_social_resolution_job,
)
from apps.api.schemas.visitors import (
    AgentTimelineEntry,
    AgentTimelineOut,
    CompanyFactsOut,
    EmailVerificationOut,
    FieldEvidenceOut,
    InternalOverrideRequest,
    ManualIdentifyRequest,
    VisitorAiSourceOut,
    VisitorCountryOut,
    VisitorDetailOut,
    VisitorListResponse,
    VisitorOut,
    VisitorStatsResponse,
)
from apps.api.services.agent_visitor_filters import human_only_visitor_filter
from apps.api.services.billing import check_usage_allowed, increment_usage
from apps.api.services.conviction import build_conviction
from apps.api.services.enricher import Enricher
from apps.api.services.email_verifier import get_statuses
from apps.api.services.enrichment_evidence import (
    COMPANY_FACT_FIELDS,
    current_email,
    load_evidence,
    lock_visitor,
    visible_fields,
)
from apps.api.services.enrichment_evidence import record as record_evidence
from apps.api.services.identity_classification import identity_level, is_unconfirmed_capture
from apps.api.services.identity_history import (
    DRAFT_SET_ASIDE,
    export_history,
    history_entry,
    keep_as_same_person,
    load_history,
)
from apps.api.services.identity_resolver import IdentityResolver
from apps.api.services.known_hash import email_hash
from apps.api.services.person_caches import forget_keys, person_cache_keys
from apps.api.services.person_change import lock_people, settle_identity_change
from apps.api.services.pii_crypto import email_hash as pii_email_hash
from apps.api.services.rate_limiter import limiter
from apps.api.services.reach_out_reasons import reasons_if_enabled
from apps.api.services.resolution_claim import resolution_claim
from apps.api.services.resolution_eligibility import (
    first_win_boost_site_ids,
    is_resolution_candidate,
    resolution_candidate_filter,
    resolution_not_deferred_filter,
    site_resolves_all_us,
)
from apps.api.services.team import get_site_role
from apps.api.services.tinyfish_reader import _FILLABLE, _company_for, enrich_from_web
from apps.api.services.usage_limits import (
    check_enrich_budget,
    check_identify_budget,
    check_osint_budget,
    increment_osint_usage,
)

logger = structlog.get_logger()

_CONFIRM_FIRST = {
    "status": "not_identified",
    "message": "Confirm this person first. The email came from a form and nobody has checked it.",
}

router = APIRouter()


@router.get("/{site_id}", response_model=VisitorListResponse)
async def list_visitors(
    site_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    identity_status: str | None = None,
    enrichment_status: str | None = None,
    country: str | None = Query(None, max_length=5),
    visitor_type: str | None = None,  # "new" | "returning" — by session count
    known: bool | None = None,  # match against the owner's known-contacts list
    ai_source: str | None = None,  # AI-referral label, or "__any__" for any AI source
    first_seen_from: datetime | None = None,
    first_seen_to: datetime | None = None,
    last_seen_from: datetime | None = None,
    last_seen_to: datetime | None = None,
    min_intent: float | None = None,
    sort_by: str = "intent_score",
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> VisitorListResponse:
    await _verify_site_access(db, site_id, user, min_role="viewer")

    # Hide "ghost" rows: zero-pageview fragment visitors created by
    # storage-blocked subframe tracker instances, which only ever emitted
    # interaction events (scroll / time_on_page). Identified visitors are kept
    # even at zero pageviews — an identity row or a captured email
    # (visitor_emails) both mean a real lead whose pageview beacon was lost.
    not_ghost = or_(
        Visitor.total_pageviews > 0,
        select(IdentifiedVisitor.id)
        .where(
            IdentifiedVisitor.site_id == Visitor.site_id,
            IdentifiedVisitor.visitor_id == Visitor.visitor_id,
        )
        .exists(),
        select(VisitorEmail.id)
        .where(
            VisitorEmail.site_id == Visitor.site_id,
            VisitorEmail.visitor_id == Visitor.visitor_id,
        )
        .exists(),
    )

    query = select(Visitor).where(Visitor.site_id == site_id, not_ghost)
    count_query = (
        select(func.count())
        .select_from(Visitor)
        .where(Visitor.site_id == site_id, not_ghost)
    )

    # Build the filter predicates once and apply the same list to both the row
    # query and the count query, so the paginated total always matches the rows.
    # first_seen / last_seen are naive (UTC) timestamps, so bounds cut on UTC days.
    filters = await _build_visitor_filters(
        db,
        site_id,
        identity_status=identity_status,
        enrichment_status=enrichment_status,
        country=country,
        visitor_type=visitor_type,
        known=known,
        ai_source=ai_source,
        first_seen_from=first_seen_from,
        first_seen_to=first_seen_to,
        last_seen_from=last_seen_from,
        last_seen_to=last_seen_to,
        min_intent=min_intent,
    )

    for predicate in filters:
        query = query.where(predicate)
        count_query = count_query.where(predicate)

    sort_col = {
        "intent_score": Visitor.intent_score.desc(),
        "last_seen": Visitor.last_seen.desc(),
        "pageviews": Visitor.total_pageviews.desc(),
    }.get(sort_by, Visitor.intent_score.desc())

    query = query.order_by(sort_col).offset((page - 1) * page_size).limit(page_size)

    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    result = await db.execute(query)
    rows = list(result.scalars().all())
    visitors = [VisitorOut.model_validate(v) for v in rows]

    # Attach email/full_name from the identity table for this page's visitors.
    # One extra query for the whole page (not N) — identified_visitors is 1:1
    # on (site_id, visitor_id), so the map can't fan a visitor into two rows.
    vids = [v.visitor_id for v in rows]
    if vids:
        id_rows = await db.execute(
            select(
                IdentifiedVisitor.visitor_id,
                IdentifiedVisitor.email,
                IdentifiedVisitor.full_name,
                IdentifiedVisitor.resolution_provider,
                # Identity-honesty Phase 1 (AC5): the candidate badge shows the
                # match's confidence, so the list rows need it too — not just
                # the detail response.
                IdentifiedVisitor.confidence_score,
            ).where(
                IdentifiedVisitor.site_id == site_id,
                IdentifiedVisitor.visitor_id.in_(vids),
            )
        )
        id_map = {
            r.visitor_id: (
                r.email,
                r.full_name,
                r.resolution_provider,
                r.confidence_score,
            )
            for r in id_rows
        }

        # Merged visitors carry their identity on the canonical row, not their
        # own — resolve email/name from canonical_visitor_id so deduped
        # duplicates aren't shown blank. Fold into id_map so the display loop
        # and the known-contacts hash below both pick them up.
        canon_of = {
            v.visitor_id: v.canonical_visitor_id
            for v in rows
            if v.identity_status == "merged"
            and v.canonical_visitor_id
            and v.visitor_id not in id_map
        }
        if canon_of:
            canon_rows = await db.execute(
                select(
                    IdentifiedVisitor.visitor_id,
                    IdentifiedVisitor.email,
                    IdentifiedVisitor.full_name,
                    IdentifiedVisitor.resolution_provider,
                    IdentifiedVisitor.confidence_score,
                ).where(
                    IdentifiedVisitor.site_id == site_id,
                    IdentifiedVisitor.visitor_id.in_(set(canon_of.values())),
                )
            )
            canon_id_map = {
                r.visitor_id: (
                    r.email,
                    r.full_name,
                    r.resolution_provider,
                    r.confidence_score,
                )
                for r in canon_rows
            }
            for vid, cvid in canon_of.items():
                if cvid in canon_id_map:
                    id_map[vid] = canon_id_map[cvid]

        for v in visitors:
            if v.visitor_id in id_map:
                v.email, v.full_name, _prov, _conf = id_map[v.visitor_id]
                v.identity_level = identity_level(_prov)
                v.confidence_score = _conf

        # Flag rows whose email is in the owner's known-contacts list (badge).
        # One query for the page: hash this page's emails, look them up by hash.
        page_hashes = {
            vid: email_hash(em) for vid, (em, _fn, _prov, _conf) in id_map.items() if em
        }
        if page_hashes:
            from apps.api.services.known_contacts_match import known_source_map

            known_src = await known_source_map(db, site_id, set(page_hashes.values()))
            for v in visitors:
                h = page_hashes.get(v.visitor_id)
                if h and h in known_src:
                    v.is_known = True
                    v.known_source = known_src[h]

    # Handoff Detection H2: flag which of this page's visitors have a fetch↔click
    # handoff link, for a list-row pill. One query for the whole page (not N) —
    # prefer the strongest confidence when a visitor has multiple links.
    if vids:
        from apps.api.models.agent_handoff_link import AgentHandoffLink

        handoff_rows = await db.execute(
            select(
                AgentHandoffLink.visitor_id,
                AgentHandoffLink.confidence,
            ).where(
                AgentHandoffLink.site_id == site_id,
                AgentHandoffLink.visitor_id.in_(vids),
            )
        )
        handoff_map: dict[str, str] = {}
        for r in handoff_rows:
            # "high" beats "medium" if a visitor has more than one link.
            if handoff_map.get(r.visitor_id) == "high":
                continue
            handoff_map[r.visitor_id] = r.confidence
        for v in visitors:
            if v.visitor_id in handoff_map:
                v.handoff_confidence = handoff_map[v.visitor_id]

    # Company exclusion list badge (flag ON only — zero queries when OFF).
    if settings.company_exclusion_enabled and vids:
        from apps.api.services.company_exclusion import excluded_visitor_ids

        excl = await excluded_visitor_ids(db, site_id, vids)
        for v in visitors:
            if v.visitor_id in excl:
                v.excluded_reason = excl[v.visitor_id]

    for v in visitors:
        v.conviction = build_conviction(v.model_dump())

    return VisitorListResponse(visitors=visitors, total=total, page=page, page_size=page_size)


@router.get("/{site_id}/countries", response_model=list[VisitorCountryOut])
async def list_visitor_countries(
    site_id: str,
    identity_status: str | None = None,
    enrichment_status: str | None = None,
    visitor_type: str | None = None,
    known: bool | None = None,
    first_seen_from: datetime | None = None,
    first_seen_to: datetime | None = None,
    last_seen_from: datetime | None = None,
    last_seen_to: datetime | None = None,
    min_intent: float | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[VisitorCountryOut]:
    """Distinct GeoIP countries for this site's visitors, with counts, ordered
    by count desc. Feeds the country filter dropdown on the Visitors page.

    Counts are FACETED: they honour every other active filter (date ranges,
    visitor type, known, status) so the dropdown reflects what the list will
    actually show. The ``country`` predicate itself is intentionally NOT applied
    here — a facet must not constrain its own counts, otherwise picking one
    country would collapse the dropdown to that single option.
    One GROUP BY — not paginated. Defined before the /{visitor_id} route so
    "countries" isn't swallowed as a visitor id."""
    await _verify_site_access(db, site_id, user, min_role="viewer")
    filters = await _build_visitor_filters(
        db,
        site_id,
        identity_status=identity_status,
        enrichment_status=enrichment_status,
        country=None,  # faceted: don't constrain the facet by itself
        visitor_type=visitor_type,
        known=known,
        first_seen_from=first_seen_from,
        first_seen_to=first_seen_to,
        last_seen_from=last_seen_from,
        last_seen_to=last_seen_to,
        min_intent=min_intent,
    )
    stmt = (
        select(Visitor.country_code, func.count().label("count"))
        .where(Visitor.site_id == site_id, Visitor.country_code.isnot(None))
    )
    for predicate in filters:
        stmt = stmt.where(predicate)
    stmt = stmt.group_by(Visitor.country_code).order_by(func.count().desc())
    rows = await db.execute(stmt)
    return [VisitorCountryOut(country_code=r.country_code, count=r.count) for r in rows]


@router.get("/{site_id}/ai-sources", response_model=list[VisitorAiSourceOut])
async def list_visitor_ai_sources(
    site_id: str,
    identity_status: str | None = None,
    enrichment_status: str | None = None,
    country: str | None = Query(None, max_length=5),
    visitor_type: str | None = None,
    known: bool | None = None,
    first_seen_from: datetime | None = None,
    first_seen_to: datetime | None = None,
    last_seen_from: datetime | None = None,
    last_seen_to: datetime | None = None,
    min_intent: float | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[VisitorAiSourceOut]:
    """Distinct AI answer-engine sources for this site's visitors, with counts,
    ordered by count desc. Feeds the Source filter dropdown on the Visitors page.

    Faceted exactly like the country facet: honours every other active filter but
    NOT the ai_source predicate itself (a facet must not constrain its own
    counts). ``ai_source IS NOT NULL`` excludes non-AI-referred visitors, and
    ``human_only_visitor_filter()`` (inherited at the _build_visitor_filters choke
    point) excludes synthetic agent-derived rows. Attribution-only surface —
    never touches emailability. Defined before /{visitor_id} so "ai-sources"
    isn't swallowed as a visitor id."""
    await _verify_site_access(db, site_id, user, min_role="viewer")
    filters = await _build_visitor_filters(
        db,
        site_id,
        identity_status=identity_status,
        enrichment_status=enrichment_status,
        country=country,
        visitor_type=visitor_type,
        known=known,
        ai_source=None,  # faceted: don't constrain the facet by itself
        first_seen_from=first_seen_from,
        first_seen_to=first_seen_to,
        last_seen_from=last_seen_from,
        last_seen_to=last_seen_to,
        min_intent=min_intent,
    )
    stmt = (
        select(Visitor.ai_source, func.count().label("count"))
        .where(Visitor.site_id == site_id, Visitor.ai_source.isnot(None))
    )
    for predicate in filters:
        stmt = stmt.where(predicate)
    stmt = stmt.group_by(Visitor.ai_source).order_by(func.count().desc())
    rows = await db.execute(stmt)
    return [VisitorAiSourceOut(ai_source=r.ai_source, count=r.count) for r in rows]


@router.get("/{site_id}/stats", response_model=VisitorStatsResponse)
async def get_visitor_stats(
    site_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> VisitorStatsResponse:
    """Get enrichment and identity stats for a site, including the
    segmentation-trigger progress count and the daily identification quota."""
    site = await _verify_site_access(db, site_id, user, min_role="viewer")

    counts = await _compute_visitor_stat_counts(db, site_id)
    # Budget/BYOK entitlement belongs to the site OWNER, not the caller: a
    # team member spends the owner's allowance (same as the quota metering
    # below), so this must never read the requester's own keys/limits.
    budget = await check_identify_budget(db, site_id, site.user_id)

    return VisitorStatsResponse(
        total_visitors=counts["total"],
        identified=counts["identified"],
        enriched=counts["enriched"],
        could_enrich_more=counts["could_enrich_more"],
        enriched_unsegmented=counts["enriched_unsegmented"],
        eligible_for_resolution=counts["eligible_for_resolution"],
        identify_used_today=budget["used"],
        identify_daily_limit=budget["limit"],
        identify_is_byok=budget["is_byok"],
    )


@router.delete("/{site_id}/{visitor_id}/data")
async def delete_visitor_data(
    site_id: str,
    visitor_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Erase ALL data for a single visitor (GDPR / deletion-request compliance).

    Removes the visitor row plus identity, enrichment, events, and resolution
    logs. Site-ownership is enforced so one tenant can't delete another's data.
    """
    from sqlalchemy import text as sql_text

    site = await _verify_site_access(db, site_id, user)

    # KG-8 enforced cumulative cap: refuse the whole request (nothing enqueued,
    # nothing deleted) with an explicit, retryable 429 once this site has queued
    # graph_erasure_max_per_day erasures in the trailing 24h. Counts the site's
    # own queue rows only, so the response leaks nothing about the shared graph.
    from apps.api.services.graph_erasure import daily_cap_exceeded

    if await daily_cap_exceeded(db, site_id):
        logger.warning("erasure_daily_cap_exceeded", site_id=site_id)
        raise HTTPException(
            status_code=429,
            detail="Daily erasure limit reached for this site; retry later.",
            headers={"Retry-After": "3600"},
        )

    # Device fingerprints are the only subject key identity_feedback stores, and
    # the visitors row (their only source) is deleted below — read them first.
    fp_row = (
        await db.execute(
            select(Visitor.fingerprint, Visitor.fingerprint_v3).where(
                Visitor.site_id == site_id, Visitor.visitor_id == visitor_id
            )
        )
    ).first()
    fingerprints = [fp for fp in (fp_row or ()) if fp]
    # Which cached records are theirs can only be worked out from the rows below.
    cached = await person_cache_keys(db, site_id, site.user_id, visitor_id)

    # ORDERING-CRITICAL: enqueue the cross-tenant graph erasure BEFORE any
    # delete statement runs. The visitor/identity rows below are the only source
    # of the match keys (fingerprints + email blind indexes), so enqueuing after
    # the loop would always produce an empty-keyed, useless request.
    #
    # Best-effort by design, matching this endpoint's existing per-table posture:
    # a missing table or transient failure must never break the tenant-facing
    # deletion. Note this performs NO graph read — the response must stay
    # byte-shape-identical whether or not a shared-graph row exists, or this
    # endpoint becomes a probe for the shared graph's contents.
    erasure_request_id: str | None = None
    try:
        from apps.api.services.graph_erasure import enqueue_erasure

        req = await enqueue_erasure(db, site_id=site_id, visitor_id=visitor_id)
        erasure_request_id = str(req.id) if req is not None else None
    except Exception as e:  # noqa: BLE001
        # sanitize_error, not str(e): key collection reads plaintext emails, so a
        # driver error here can echo an address straight into the log.
        from apps.api.services.graph_erasure import sanitize_error

        logger.warning(
            "erasure_enqueue_failed", site_id=site_id, error=sanitize_error(e)
        )
        await db.rollback()

    # Wait for an enrichment in progress, and keep the next one out: it finds no
    # visitor and writes nothing. After enqueue_erasure, whose commit would release
    # this lock.
    await db.execute(
        select(Visitor.id)
        .where(Visitor.site_id == site_id, Visitor.visitor_id == visitor_id)
        .with_for_update()
    )

    deleted: dict[str, int] = {}
    for table in (
        "resolution_logs",
        "identified_visitors",
        "enrichment_profiles",
        "enrichment_field_values",
        "email_verifications",
        "previous_identities",
        "events",
        "segment_members",
        # job_change_events carries no FK onto visitors (string-pair convention),
        # so its rows would survive an otherwise-complete erasure unless listed
        # here explicitly. Table names in this tuple are hardcoded literals, not
        # user input — no injection surface.
        "job_change_events",
        # conversion-apis (N3): outbox rows reference the visitor by id.
        "ad_conversion_deliveries",
        # visitor_emails holds the visitor's PLAINTEXT captured email addresses
        # (no FK cascade onto visitors), so its rows would survive an otherwise-
        # complete erasure and re-identify the person on next visit unless listed
        # here explicitly. Deleted before "visitors" (child rows before parent).
        "visitor_emails",
        "visitors",
    ):
        # A savepoint each: without it one missing table aborts the transaction and
        # every later delete fails while the answer still says "deleted".
        try:
            async with db.begin_nested():
                r = await db.execute(
                    sql_text(f"DELETE FROM {table} WHERE site_id = :sid AND visitor_id = :vid"),
                    {"sid": site_id, "vid": visitor_id},
                )
            deleted[table] = r.rowcount
        except Exception as e:
            logger.warning("visitor_data_delete_partial", table=table, error=str(e))

    # identity_feedback (onboarding/public location-reveal "not quite" answers)
    # has no visitor_id or email — its only subject key is the device
    # fingerprint. Match this site's rows plus site-less rows (the canary and the
    # public funnel run before a site exists). Over-deletion is the safe side:
    # a lost quality-feedback datum vs a retained fingerprint. The count is
    # deliberately NOT in the response — site-less rows are Beam's own funnel
    # data, and reporting a hit would make this an oracle for it.
    if fingerprints:
        try:
            async with db.begin_nested():
                r = await db.execute(
                    sql_text(
                        "DELETE FROM identity_feedback WHERE fingerprint = ANY(:fps) "
                        "AND (site_id = :sid OR site_id IS NULL)"
                    ),
                    {"fps": fingerprints, "sid": site_id},
                )
            logger.info("identity_feedback_erased", site_id=site_id, rows=r.rowcount)
        except Exception as e:
            logger.warning(
                "visitor_data_delete_partial", table="identity_feedback", error=str(e)
            )
    await db.commit()
    # After the commit. A lookup still running can cache its answer after this, and
    # then finds the visitor gone and drops it itself (person_caches).
    await forget_keys(cached)

    logger.info("visitor_data_deleted", site_id=site_id, visitor_id=visitor_id[:8], deleted=deleted)
    # Uniform response shape, always. No match count, no "found" boolean, no
    # differing status or HTTP code — the caller must not be able to infer
    # whether a shared-graph row existed.
    return {
        "status": "deleted",
        "visitor_id": visitor_id,
        "deleted": deleted,
        "erasure_request": {"id": erasure_request_id, "status": "queued"},
    }


async def _export_verification(
    db: AsyncSession, site_id: str, visitor_id: str
) -> dict | None:
    """The stored check of the current address, without its blind index."""
    row = (
        await db.execute(
            select(EmailVerification).where(
                EmailVerification.site_id == site_id,
                EmailVerification.visitor_id == visitor_id,
            )
        )
    ).scalar_one_or_none()
    email = await current_email(db, site_id, visitor_id) if row else None
    if not email or row.email_bidx != pii_email_hash(email):
        return None
    return {k: v for k, v in _row_to_dict(row).items() if k != "email_bidx"}


@router.get("/{site_id}/{visitor_id}/data/export")
async def export_visitor_data(
    site_id: str,
    visitor_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Export ALL data held for one visitor as JSON (GDPR/CCPA access request).

    The symmetric counterpart to DELETE /{site_id}/{visitor_id}/data: gathers
    the visitor row, identity, enrichment, captured emails, events, resolution
    logs, segment memberships, and any crawled social posts matching their
    handle. Site-ownership is enforced so one tenant can't read another's data.
    """
    from fastapi.encoders import jsonable_encoder
    from fastapi.responses import JSONResponse

    from apps.api.models.event import Event as EventRow
    from apps.api.models.post import Post
    from apps.api.models.segment import SegmentMember
    from apps.api.models.visitor_email import VisitorEmail

    await _verify_site_access(db, site_id, user)

    def _scope(model):
        return select(model).where(model.site_id == site_id, model.visitor_id == visitor_id)

    visitor = (await db.execute(_scope(Visitor))).scalar_one_or_none()
    identified = (await db.execute(_scope(IdentifiedVisitor))).scalar_one_or_none()
    enrichment = (await db.execute(_scope(EnrichmentProfile))).scalar_one_or_none()
    emails = (await db.execute(_scope(VisitorEmail))).scalars().all()
    resolution_logs = (await db.execute(_scope(ResolutionLog))).scalars().all()
    segments = (await db.execute(_scope(SegmentMember))).scalars().all()

    events_rows = (
        await db.execute(
            _scope(EventRow).order_by(EventRow.created_at.desc()).limit(_EXPORT_EVENT_CAP + 1)
        )
    ).scalars().all()
    events_truncated = len(events_rows) > _EXPORT_EVENT_CAP
    events_rows = events_rows[:_EXPORT_EVENT_CAP]

    # Crawled social posts tied to this person's Twitter handle (best-effort).
    posts: list = []
    handle = (enrichment.twitter_handle or "").lstrip("@").strip() if enrichment else ""
    if handle:
        # Scope to the requesting user's own social accounts. The posts table is
        # global with no site_id/visitor_id; the only tenancy link is
        # social_account_id -> SocialAccount.user_id. Without this join a DSAR
        # export would include posts another customer imported for the same handle.
        from apps.api.models.social_account import SocialAccount
        posts = (
            await db.execute(
                select(Post)
                .join(SocialAccount, Post.social_account_id == SocialAccount.id)
                .where(
                    SocialAccount.user_id == user.id,
                    func.lower(Post.author_username) == handle.lower(),
                )
            )
        ).scalars().all()

    payload = {
        "site_id": site_id,
        "visitor_id": visitor_id,
        "exported_at": datetime.now(timezone.utc),
        "visitor": _row_to_dict(visitor) if visitor else None,
        "identified": _row_to_dict(identified) if identified else None,
        "enrichment": _row_to_dict(enrichment) if enrichment else None,
        "enrichment_evidence": await load_evidence(db, site_id, visitor_id),
        "email_verification": await _export_verification(db, site_id, visitor_id),
        "earlier_details": await export_history(db, site_id, visitor_id),
        "emails": [_row_to_dict(e) for e in emails],
        "events": [_row_to_dict(e) for e in events_rows],
        "events_truncated": events_truncated,
        "resolution_logs": [_row_to_dict(r) for r in resolution_logs],
        "segments": [_row_to_dict(s) for s in segments],
        "social_posts": [_row_to_dict(p) for p in posts],
    }

    logger.info(
        "visitor_data_exported",
        site_id=site_id,
        visitor_id=visitor_id[:8],
        events=len(events_rows),
        truncated=events_truncated,
    )
    return JSONResponse(
        content=jsonable_encoder(payload),
        headers={
            "Content-Disposition": f'attachment; filename="visitor-{visitor_id}-export.json"'
        },
    )


@router.delete("/{site_id}/cleanup-test")
async def cleanup_test_visitors(
    site_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Delete test/debug visitors and their events from a site."""
    from sqlalchemy import or_
    from apps.api.models.event import Event

    await _verify_site_access(db, site_id, user)

    test_patterns = [
        "test%", "pg-%", "chrome-test-%", "auto-agg-%",
        "mobile-test-%", "real-browser-%", "test-tz-%", "bounce-visitor-%",
    ]

    pattern_conditions = [Visitor.visitor_id.like(p) for p in test_patterns]

    # Get visitor_ids to delete their events too. Locked so that an enrichment in
    # progress cannot add rows behind us.
    vid_result = await db.execute(
        select(Visitor.visitor_id)
        .where(
            Visitor.site_id == site_id,
            or_(*pattern_conditions),
        )
        .order_by(Visitor.visitor_id)
        .with_for_update()
    )
    test_vids = [row[0] for row in vid_result.all()]

    if not test_vids:
        return {"status": "clean", "visitors_deleted": 0, "events_deleted": 0}

    # Delete events for these visitors
    event_del = await db.execute(
        Event.__table__.delete().where(
            Event.site_id == site_id,
            Event.visitor_id.in_(test_vids),
        )
    )
    events_deleted = event_del.rowcount

    # Delete the visitors' satellite rows too (identity, enrichment, captured
    # emails) — deleting only Visitor used to leave these behind as orphans
    # that no page can ever render (2026-07-02: 8 orphan enrichment_profiles
    # found on prod from exactly this gap).
    await db.execute(
        IdentifiedVisitor.__table__.delete().where(
            IdentifiedVisitor.site_id == site_id,
            IdentifiedVisitor.visitor_id.in_(test_vids),
        )
    )
    await db.execute(
        EnrichmentProfile.__table__.delete().where(
            EnrichmentProfile.site_id == site_id,
            EnrichmentProfile.visitor_id.in_(test_vids),
        )
    )
    for model in (EnrichmentFieldValue, EmailVerification, PreviousIdentity, VisitorEmail):
        await db.execute(
            delete(model).where(model.site_id == site_id, model.visitor_id.in_(test_vids))
        )

    # Delete the visitors
    visitor_del = await db.execute(
        Visitor.__table__.delete().where(
            Visitor.site_id == site_id,
            or_(*pattern_conditions),
        )
    )
    visitors_deleted = visitor_del.rowcount

    await db.commit()

    logger.info(
        "test_data_cleaned",
        site_id=site_id,
        visitors_deleted=visitors_deleted,
        events_deleted=events_deleted,
    )

    return {
        "status": "cleaned",
        "visitors_deleted": visitors_deleted,
        "events_deleted": events_deleted,
    }


async def _or_none(db: AsyncSession, visitor_id: str, what: str, read):
    """The answer, or None when it cannot be read: evidence must never cost the
    owner the page. The savepoint keeps the rest of the request working."""
    try:
        async with db.begin_nested():
            return await read()
    except Exception as exc:
        # The type only: a driver error can repeat the row.
        logger.warning(
            "visitor_proof_read_failed",
            what=what,
            visitor_id=visitor_id[:8],
            error_type=type(exc).__name__,
        )
        return None


async def _visitor_proof(db: AsyncSession, visitor: Visitor, email: str | None) -> dict:
    """Where the values came from, whether the address works, and why to write now.

    Stored rows only: opening the page never calls a provider.
    """
    site_id, visitor_id = visitor.site_id, visitor.visitor_id

    async def evidence() -> tuple[dict, CompanyFactsOut | None]:
        found = await load_evidence(db, site_id, visitor_id, fields=visible_fields())
        shown = {
            field.removeprefix("company_"): source["value"]
            for field in COMPANY_FACT_FIELDS
            for source in found.get(field, {}).get("sources", [])
            if source["displayed"]
        }
        return (
            {field: FieldEvidenceOut(**entry) for field, entry in found.items()},
            CompanyFactsOut(**shown) if shown else None,
        )

    async def verification() -> EmailVerificationOut:
        statuses = await get_statuses(db, site_id, [(visitor_id, email)])
        return EmailVerificationOut.model_validate(statuses[visitor_id])

    fields, facts = await _or_none(db, visitor_id, "evidence", evidence) or (None, None)
    return {
        "reach_out_reasons": await reasons_if_enabled(db, visitor),
        "enrichment_evidence": fields,
        "company_facts": facts,
        "email_verification": (
            await _or_none(db, visitor_id, "email_verification", verification)
            if email and settings.email_verification_enabled
            else None
        ),
    }


@router.get("/{site_id}/{visitor_id}", response_model=VisitorDetailOut)
async def get_visitor_detail(
    site_id: str,
    visitor_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> VisitorDetailOut:
    site = await _verify_site_access(db, site_id, user, min_role="viewer")

    result = await db.execute(
        select(Visitor).where(
            Visitor.site_id == site_id,
            Visitor.visitor_id == visitor_id,
            # AC2 (GUARD #2): a synthetic agent-derived row must never render in
            # the human visitor UI even if its id were somehow guessed/enumerated.
            human_only_visitor_filter(),
        )
    )
    visitor = result.scalar_one_or_none()
    if not visitor:
        raise HTTPException(status_code=404, detail="Visitor not found")

    data = VisitorOut.model_validate(visitor).model_dump()
    # DETAIL-ONLY field: `icp_fit` lives on VisitorDetailOut, not VisitorOut, so
    # the seed above does not carry it. Without this line build_conviction()
    # below would never see it AND the response field would be permanently null.
    # It stays OFF VisitorOut deliberately — a field on the wrong schema class
    # is what caused the GET /visitors 500.
    data["icp_fit"] = visitor.icp_fit
    data["web_research_enabled"] = bool(settings.tinyfish_enrichment_enabled)

    # Resolution observability: latest attempt + skip reason for stuck visitors
    logs_result = await db.execute(
        select(ResolutionLog).where(
            ResolutionLog.site_id == site_id,
            ResolutionLog.visitor_id == visitor_id,
        ).order_by(ResolutionLog.created_at.desc()).limit(10)
    )
    logs = list(logs_result.scalars().all())
    if logs:
        data["last_resolution_attempt"] = logs[0].created_at
        data["resolution_providers_tried"] = list(dict.fromkeys(l.provider for l in logs))

    # Provider outages live only in api_usage_logs — by design, since treating an
    # outage as an attempt is the bug this separation fixes. Read them separately
    # so the UI can still show "tried, vendor was down".
    outage_result = await db.execute(
        select(ApiUsageLog).where(
            ApiUsageLog.site_id == site_id,
            ApiUsageLog.visitor_id == visitor_id,
            ApiUsageLog.category == "identity",
            ApiUsageLog.success.is_(False),
            ApiUsageLog.meta["outcome"].astext == "provider_unavailable",
        ).order_by(ApiUsageLog.created_at.desc()).limit(10)
    )
    outages = list(outage_result.scalars().all())
    if outages:
        data["last_outage_at"] = outages[0].created_at
        data["outage_providers"] = list(dict.fromkeys(o.provider for o in outages))

    if visitor.identity_status == "anonymous":
        # Deliberately ResolutionLog-only: the cooldown must NOT count outages,
        # otherwise the 30-day lock returns through the back door.
        data["resolution_skip_reason"] = await _resolution_skip_reason(
            db, site, visitor, logs[0].created_at if logs else None
        )
    elif visitor.identity_status == "unresolvable":
        # Explain a structural miss (non-US residential) instead of a bare badge.
        data["coverage_note"] = _coverage_note(visitor)

    id_result = await db.execute(
        select(IdentifiedVisitor).where(
            IdentifiedVisitor.site_id == site_id,
            IdentifiedVisitor.visitor_id == visitor_id,
        )
    )
    identified = id_result.scalar_one_or_none()
    if identified:
        data.update({
            "email": identified.email,
            "full_name": identified.full_name,
            "phone": identified.phone,
            "city": identified.city,
            "region": identified.region,
            "country": identified.country,
            "resolution_provider": identified.resolution_provider,
            "confidence_score": identified.confidence_score,
            "identity_level": identity_level(identified.resolution_provider),
        })

    enrich_result = await db.execute(
        select(EnrichmentProfile).where(
            EnrichmentProfile.site_id == site_id,
            EnrichmentProfile.visitor_id == visitor_id,
        )
    )
    enriched = enrich_result.scalar_one_or_none()
    if enriched:
        data.update({
            "job_title": enriched.job_title,
            "company_name": enriched.company_name,
            "industry": enriched.industry,
            "linkedin_url": enriched.linkedin_url,
            "twitter_handle": enriched.twitter_handle,
            "linkedin_headline": enriched.linkedin_headline,
            "twitter_bio": enriched.twitter_bio,
            "avatar_url": enriched.avatar_url,
            "enrichment_completeness": enriched.enrichment_completeness,
            "social_context": enriched.social_context,
        })

    # Count auto-generated drafts for this visitor
    from apps.api.models.draft import Draft
    draft_count_result = await db.execute(
        select(func.count()).select_from(Draft).where(
            Draft.visitor_id == visitor_id,
            Draft.auto_generated.is_(True),
            Draft.rejection_reason.is_distinct_from(DRAFT_SET_ASIDE),
        )
    )
    data["auto_draft_count"] = draft_count_result.scalar() or 0
    data["conviction"] = build_conviction(data)

    # Handoff Detection H2 (AC-H2-1/4): surface the latest fetch↔click handoff link
    # for this visitor, if any. Read-only, additive — PROBABILISTIC attribution, and
    # NEVER a factor in emailability (separate write path from source_agent_visit_id).
    from apps.api.models.agent_fetch_event import AgentFetchEvent
    from apps.api.models.agent_handoff_link import AgentHandoffLink

    handoff_result = await db.execute(
        select(AgentHandoffLink, AgentFetchEvent)
        .join(
            AgentFetchEvent,
            AgentFetchEvent.id == AgentHandoffLink.agent_fetch_event_id,
        )
        .where(
            AgentHandoffLink.site_id == site_id,
            AgentHandoffLink.visitor_id == visitor_id,
        )
        .order_by(AgentHandoffLink.created_at.desc())
        .limit(1)
    )
    handoff_row = handoff_result.first()
    if handoff_row is not None:
        link, fetch_event = handoff_row
        data.update({
            "handoff_vendor": fetch_event.vendor,
            "handoff_confidence": link.confidence,
            "handoff_delta_seconds": link.delta_seconds,
            "handoff_matched_page": link.matched_page,
            "handoff_fetch_at": fetch_event.created_at,
        })

    data.update(await _visitor_proof(db, visitor, data.get("email")))
    if await get_site_role(db, site, user) != "viewer":
        data["earlier_details"] = await _or_none(
            db,
            visitor_id,
            "earlier_details",
            lambda: load_history(db, site_id, visitor_id, fields=visible_fields()),
        )
    return VisitorDetailOut(**data)


# Cap on timeline rows returned (oldest first) — bounds payload + query cost.
AGENT_TIMELINE_MAX_ENTRIES = 200


@router.get("/{site_id}/{visitor_id}/agent-timeline", response_model=AgentTimelineOut)
async def get_agent_timeline(
    site_id: str,
    visitor_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AgentTimelineOut:
    """WS1 — chronological AI-agent fetch timeline for a resolved visitor.

    Read-only join over ``agent_handoff_links`` ⋈ ``agent_fetch_events``, widening
    the single-latest handoff link already surfaced by ``get_visitor_detail`` (H2)
    into the full ordered (ASC) list. Additive, tenant-scoped exactly like
    ``get_visitor_detail`` (``_verify_site_access`` → 404-not-403 on a foreign
    ``site_id``, never leaking id existence). PROBABILISTIC attribution — a pure
    SELECT with NO write path, so it can never create/upgrade/mutate an
    ``IdentifiedVisitor`` or touch emailability.

    An empty timeline is a normal state (a valid visitor with no handoff-linked
    fetch events, and a foreign-but-syntactically-valid ``visitor_id``, both look
    identical): returns 200 + ``entries: []``, never a 404.
    """
    await _verify_site_access(db, site_id, user, min_role="viewer")

    from apps.api.models.agent_fetch_event import AgentFetchEvent
    from apps.api.models.agent_handoff_link import AgentHandoffLink

    result = await db.execute(
        select(AgentHandoffLink, AgentFetchEvent)
        .join(
            AgentFetchEvent,
            AgentFetchEvent.id == AgentHandoffLink.agent_fetch_event_id,
        )
        .join(
            Visitor,
            (Visitor.site_id == AgentHandoffLink.site_id)
            & (Visitor.visitor_id == AgentHandoffLink.visitor_id),
        )
        .where(
            AgentHandoffLink.site_id == site_id,
            AgentHandoffLink.visitor_id == visitor_id,
            # [VALIDATE P1 — defense-in-depth] belt-and-suspenders tenant scope on
            # BOTH joined tables. get_visitor_detail's H2 join filters only the
            # link side; the correlation sweep only ever links same-site rows, so
            # this is not a live exploit path today — but it is cheap and correct
            # to close on a 1:1 unique join.
            AgentFetchEvent.site_id == site_id,
            # Same human-only guard as get_visitor_detail (AC2 / GUARD #2): a
            # synthetic agent-derived or phantom imported Visitor never surfaces
            # a timeline, even if its id were guessed/enumerated.
            human_only_visitor_filter(),
        )
        # Order by the timestamp we DISPLAY (the fetch time), not the link's
        # created_at (the sweep time) — the two can diverge.
        .order_by(AgentFetchEvent.created_at.asc(), AgentFetchEvent.id.asc())
        .limit(AGENT_TIMELINE_MAX_ENTRIES)
    )
    entries = [
        AgentTimelineEntry(
            page=fetch_event.page_path,
            vendor=fetch_event.vendor,
            timestamp=fetch_event.created_at,
            confidence=link.confidence,
        )
        for link, fetch_event in result.all()
    ]
    return AgentTimelineOut(entries=entries)


@router.post("/{site_id}/{visitor_id}/enrich")
async def enrich_visitor(
    site_id: str,
    visitor_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Deep-research enrichment via Claude API with web search.

    Daily cap: 3 enrichments/day (free tier). BYOK all APIs to unlock unlimited.
    """
    site = await _verify_site_access(db, site_id, user)

    # Budget/BYOK entitlement belongs to the site OWNER, not the caller: a
    # team member spends the owner's allowance (same as the quota metering
    # below), so this must never read the requester's own keys/limits.
    budget = await check_enrich_budget(db, site_id, site.user_id)
    if not budget["allowed"]:
        return {
            "status": "limit_reached",
            "limit_kind": "daily_enrichment",
            "message": (
                f"Daily enrichment limit reached ({budget['used']}/{budget['limit']}). "
                "Add your own API keys in Settings to unlock unlimited enrichments."
            ),
            "used": budget["used"],
            "limit": budget["limit"],
        }

    result = await db.execute(
        select(Visitor).where(Visitor.site_id == site_id, Visitor.visitor_id == visitor_id)
    )
    visitor = result.scalar_one_or_none()
    if not visitor:
        raise HTTPException(status_code=404, detail="Visitor not found")

    id_result = await db.execute(
        select(IdentifiedVisitor).where(
            IdentifiedVisitor.site_id == site_id,
            IdentifiedVisitor.visitor_id == visitor_id,
        )
    )
    identified = id_result.scalar_one_or_none()
    if not identified:
        return {
            "status": "not_identified",
            "message": "Visitor must be identified (email/name) before enrichment.",
        }
    if is_unconfirmed_capture(identified.resolution_provider):
        return _CONFIRM_FIRST

    enrich_result = await db.execute(
        select(EnrichmentProfile).where(
            EnrichmentProfile.site_id == site_id,
            EnrichmentProfile.visitor_id == visitor_id,
        )
    )
    profile = enrich_result.scalar_one_or_none()

    enricher = Enricher(db)
    return await enricher.deep_research(visitor, identified, profile)


async def _web_research(
    db: AsyncSession, site_id: str, visitor_id: str, user: User
) -> dict:
    """Run TinyFish web research (enricher Step 4c) for ONE identified visitor.

    Undecorated so unit tests can call it without a slowapi Request. Same tenant
    gate as /resolve. Does not meter plan usage (this is not identity
    resolution); spend is bounded by the per-IP limit, the global daily fetch
    cap and the 7-day cache inside enrich_from_web.
    """
    if not settings.tinyfish_enrichment_enabled:
        # Dormant: do not reveal the endpoint exists when disabled.
        raise HTTPException(status_code=404, detail="Not Found")
    await _verify_site_access(db, site_id, user)

    result = await db.execute(
        select(Visitor).where(
            Visitor.site_id == site_id,
            Visitor.visitor_id == visitor_id,
            human_only_visitor_filter(),
        )
    )
    visitor = result.scalar_one_or_none()
    if not visitor:
        raise HTTPException(status_code=404, detail="Visitor not found")
    # Same privacy gate as /resolve: never send this person's name + company to
    # a third party (TinyFish search) when they opted out (GPC/DNT sticky).
    if visitor.do_not_resolve:
        raise HTTPException(status_code=409, detail="privacy_opt_out")

    id_result = await db.execute(
        select(IdentifiedVisitor).where(
            IdentifiedVisitor.site_id == site_id,
            IdentifiedVisitor.visitor_id == visitor_id,
        )
    )
    identified = id_result.scalar_one_or_none()
    if not identified:
        raise HTTPException(status_code=409, detail="not_identified")

    # Suppression list (do_not_process / erased / all), same scope the resolver
    # honours — checked on the identified email and every captured email.
    # Fail CLOSED: if the check itself errors, nothing is sent out.
    from apps.api.services.suppression import is_email_suppressed_any

    try:
        email_rows = await db.execute(
            select(VisitorEmail.email).where(
                VisitorEmail.site_id == site_id,
                VisitorEmail.visitor_id == visitor_id,
            )
        )
        emails = {e for e in email_rows.scalars().all() if e}
        if getattr(identified, "email", None):
            emails.add(identified.email)
        suppressed = False
        for email in emails:
            if await is_email_suppressed_any(db, email, ("do_not_process", "erased")):
                suppressed = True
                break
    except Exception as exc:
        logger.warning("web_research_suppression_check_failed", error_type=type(exc).__name__)
        raise HTTPException(status_code=503, detail="privacy_check_unavailable") from exc
    if suppressed:
        raise HTTPException(status_code=409, detail="suppressed")

    prof_result = await db.execute(
        select(EnrichmentProfile).where(
            EnrichmentProfile.site_id == site_id,
            EnrichmentProfile.visitor_id == visitor_id,
        )
    )
    profile = prof_result.scalar_one_or_none()
    if not profile:
        raise HTTPException(status_code=409, detail="no_profile")

    if not (getattr(identified, "full_name", None) or "").strip():
        raise HTTPException(status_code=422, detail="missing_name")
    company, _domain = _company_for(identified, profile)
    if not company:
        raise HTTPException(status_code=422, detail="missing_company")

    before = {k: getattr(profile, k, None) for k in _FILLABLE}
    ok = await enrich_from_web(visitor, identified, profile, db)
    status = "updated" if ok else "no_results"
    logger.info("web_research_requested", site_id=site_id, visitor_id=visitor_id[:8], status=status)
    if not ok:
        return {"status": "no_results"}

    await db.commit()
    filled = [k for k in _FILLABLE if not before[k] and getattr(profile, k, None)]
    web = (profile.social_context or {}).get("web")
    return {"status": "updated", "filled": filled, "web": web}


@router.post("/{site_id}/{visitor_id}/web-research")
@limiter.limit("10/minute")
async def web_research_visitor(
    request: Request,
    site_id: str,
    visitor_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Flag-gated TinyFish web research for one identified visitor."""
    return await _web_research(db, site_id, visitor_id, user)


@router.post("/{site_id}/{visitor_id}/resolve")
async def resolve_one_visitor(
    site_id: str,
    visitor_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Run the identity-resolution waterfall for ONE visitor (per-row Identify).

    Reuses the exact primitives of the site-wide sweep (`run_resolution_for_site`):
    the monthly plan gate, `IdentityResolver.resolve` (which itself enforces the
    per-site daily budget + 30-day no-retry rule and sets identity_status), a usage
    increment on success, and Tier-1 enrichment. Idempotent: a visitor that's
    already been processed is returned as-is without burning another paid lookup.
    """
    site = await _verify_site_access(db, site_id, user)

    result = await db.execute(
        select(Visitor).where(
            Visitor.site_id == site_id,
            Visitor.visitor_id == visitor_id,
            human_only_visitor_filter(),
        )
    )
    visitor = result.scalar_one_or_none()
    if not visitor:
        raise HTTPException(status_code=404, detail="Visitor not found")

    async with resolution_claim(db, visitor) as claimed:
        if not claimed:
            raise HTTPException(
                status_code=409,
                detail="An identity lookup is already running for this visitor. Try again in a minute.",
            )
        return await _resolve_claimed_visitor(db, site, visitor)


async def _resolve_claimed_visitor(db: AsyncSession, site: Site, visitor: Visitor) -> dict:
    """The per-row Identify itself, run while this request holds the claim."""
    site_id, visitor_id = site.site_id, visitor.visitor_id

    # Already processed → don't re-run (no extra paid lookup), EXCEPT for an
    # `unresolvable` row: a human clicking Retry is deliberately re-running a
    # visitor whose prior attempt may have failed during a provider outage
    # (402/403 look identical to a real no-match). Reset it to anonymous and
    # fall through to the same waterfall with force_retry.
    # `vpn_filtered` stays non-retryable — the IP is still masked.
    is_retry = False
    if visitor.identity_status == "unresolvable":
        is_retry = True
        visitor.identity_status = "anonymous"
    elif visitor.identity_status == "candidate":
        # Identity-honesty Phase 1 (B2), explicit decision: a candidate is NOT
        # re-processed here. Re-running the waterfall on a candidate can only
        # produce another graph guess, and a graph guess can never promote them
        # (see GRAPH_CANDIDATE_PROVIDERS) — so a Retry would spend paid provider
        # budget for a status that cannot change. The correct flow is
        # confirm-candidate (human verifies) or reject-candidate (back to
        # anonymous, after which this endpoint and the sweep both work normally).
        return {
            "status": "candidate",
            "message": (
                "Unconfirmed match awaiting review — confirm or reject this "
                "candidate instead of re-resolving."
            ),
        }
    elif visitor.identity_status != "anonymous":
        return {"status": visitor.identity_status, "message": "Already processed."}

    # Privacy opt-out / intent gates BEFORE the paid waterfall: resolve() would
    # bail on these anyway, but bailing here lets us return the real reason (not
    # a canned "budget used up" line) and avoids burning provider calls on the
    # visitors the auto sweep never touches.
    if visitor.do_not_resolve:
        return {"status": "anonymous", "skip_reason": "privacy_opt_out",
                "message": _SKIP_REASON_MESSAGES["privacy_opt_out"]}
    # Shared candidate gate: intent/all-US/first-win eligibility OR AI referral
    # attribution OR a same-site handoff link.
    boost_ids = await first_win_boost_site_ids(db, [site_id])
    if not await is_resolution_candidate(
        db,
        visitor,
        site_url=site.url,
        no_floor_site_ids=boost_ids,
    ):
        return {"status": "anonymous", "skip_reason": "below_intent_threshold",
                "message": _SKIP_REASON_MESSAGES["below_intent_threshold"]}

    # Monthly plan limit (free=10/mo) — the same gate the auto sweep applies.
    if not await check_usage_allowed(db, site.user_id):
        return {
            "status": "limit_reached",
            "limit_kind": "monthly_plan",
            "message": _SKIP_REASON_MESSAGES["monthly_plan_limit_reached"],
        }

    identified = await IdentityResolver(db).resolve(visitor, force_retry=is_retry)

    if identified:
        if not is_unconfirmed_capture(identified.resolution_provider):
            await increment_usage(db, site.user_id)
        try:
            await Enricher(db).enrich_tier1(visitor, identified)
        except Exception as e:
            logger.warning("resolve_one_enrich_error", visitor_id=visitor_id[:8], error=str(e))
        await db.commit()
        return {
            "status": "identified",
            "email": identified.email,
            "full_name": identified.full_name,
        }

    # resolve() set the terminal status (unresolvable / vpn_filtered) and committed,
    # or left it anonymous when a gate skipped it (recent attempt / daily budget).
    # Re-read the status with a fresh query (avoids lazy-load after commit).
    status = (
        await db.execute(
            select(Visitor.identity_status).where(
                Visitor.site_id == site_id, Visitor.visitor_id == visitor_id
            )
        )
    ).scalar_one()
    if status == "anonymous":
        # Left anonymous by a gate (recent attempt / daily budget / etc.). Report
        # the REAL reason instead of guessing — reuses the same logic the visitor
        # detail page shows. Needs the latest attempt for the 30-day cooldown check.
        last_attempt = (
            await db.execute(
                select(func.max(ResolutionLog.created_at)).where(
                    ResolutionLog.site_id == site_id,
                    ResolutionLog.visitor_id == visitor_id,
                )
            )
        ).scalar_one_or_none()
        reason = await _resolution_skip_reason(db, site, visitor, last_attempt)
        resp = {
            "status": "anonymous",
            "skip_reason": reason,
            "message": _SKIP_REASON_MESSAGES.get(reason, "Not resolved. Try again later."),
        }
        limit_kind = _SKIP_REASON_LIMIT_KIND.get(reason)
        if limit_kind:
            resp["limit_kind"] = limit_kind
        return resp
    messages = {
        "unresolvable": _coverage_note(visitor)
        or "Couldn't identify this visitor from available providers.",
        "vpn_filtered": (
            "Skipped — visitor is behind a VPN, proxy, or privacy relay "
            "(e.g. iCloud Private Relay)."
        ),
    }
    return {"status": status, "message": messages.get(status, "Not resolved.")}


@router.post("/{site_id}/{visitor_id}/internal-override")
async def set_internal_override(
    site_id: str,
    visitor_id: str,
    body: InternalOverrideRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Record the human's call on whether this visitor is internal traffic.

    The automatic outlier scorer is a statistical inference and can be wrong in
    both directions, so the human always wins — permanently. The sweep skips any
    visitor with a non-NULL ``internal_override``, which means:
      * ``"internal"``     — never un-flagged by a later sweep
      * ``"not_internal"`` — never re-flagged by a later sweep
      * ``None``           — clears the manual call, back to automatic

    ``is_internal_suspect`` is written here too, so the dashboard and the
    aggregates reflect the decision immediately rather than waiting for the next
    sweep tick. Clearing genuinely restores the visitor: back into the site-level
    digest aggregate and back to the front of the resolution queue.

    DELIBERATELY UNGATED by ``Site.internal_damping_enabled``. A single-visitor
    manual call has zero blast radius, and a customer wary of the automatic
    scorer must still be able to mark a known team member.
    """
    await _verify_site_access(db, site_id, user)

    result = await db.execute(
        select(Visitor).where(
            Visitor.site_id == site_id, Visitor.visitor_id == visitor_id
        )
    )
    visitor = result.scalar_one_or_none()
    if not visitor:
        raise HTTPException(status_code=404, detail="Visitor not found")

    visitor.internal_override = body.override
    if body.override is not None:
        visitor.is_internal_suspect = body.override == "internal"

    # Keep the mirrored identity row in sync so aggregates reading either table
    # agree. No-op when the visitor has never been identified.
    await db.execute(
        update(IdentifiedVisitor)
        .where(
            IdentifiedVisitor.site_id == site_id,
            IdentifiedVisitor.visitor_id == visitor_id,
        )
        .values(is_internal_suspect=visitor.is_internal_suspect)
    )
    await db.commit()

    return {
        "visitor_id": visitor_id,
        "internal_override": visitor.internal_override,
        "is_internal_suspect": visitor.is_internal_suspect,
    }


@router.post("/{site_id}/{visitor_id}/clear-privacy-hold")
async def clear_privacy_hold(
    site_id: str,
    visitor_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Lift ONE visitor's sticky privacy hold for ONE site — deliberate owner act.

    The aggregator sets ``do_not_resolve`` sticky (BOOL_OR + sticky OR upsert)
    when a visitor sends a privacy signal (GPC/DNT) or is cascaded from a
    suppression opt-out. Sticky is intentional: a "clean" recompute must never
    silently re-enable identifying someone who opted out. This endpoint is the
    ONLY in-product way to clear it, and it is deliberately narrow:

      * It writes ONLY ``Visitor.do_not_resolve = False`` for the matched
        ``(site_id, visitor_id)`` row — no suppression edit, no identity write,
        no aggregate recompute.
      * It provides NO resolve/identify capability. Identify stays the existing
        ``/resolve`` endpoint, whose ``if visitor.do_not_resolve:`` short-circuit
        is unchanged — so a still-held row can never be bypassed.
      * A later opt-out event may legitimately re-set the flag via the aggregator
        (expected; documented in the UI copy).

    Auth mirrors ``/resolve`` and ``set_internal_override``: ``get_current_user``
    + ``_verify_site_access``. A caller without the site gets 404 (not 403 — no
    id-existence leak). Idempotent: clearing a not-held row is a 200 no-op.
    """
    await _verify_site_access(db, site_id, user, min_role="owner")

    result = await db.execute(
        select(Visitor).where(
            Visitor.site_id == site_id,
            Visitor.visitor_id == visitor_id,
            human_only_visitor_filter(),
        )
    )
    visitor = result.scalar_one_or_none()
    if not visitor:
        raise HTTPException(status_code=404, detail="Visitor not found")

    was_held = bool(visitor.do_not_resolve)
    visitor.do_not_resolve = False
    await db.commit()

    # Audit via structlog (repo-wide pattern — Business Guardrail #3: keys/ids
    # only, never PII). Truncated visitor_id, no email/raw. Deliberately NOT a
    # billable api_usage_logs row nor a debug request_logs row — a clear is a
    # product audit event, not an external-API cost or a dropped-request record.
    logger.info(
        "privacy_hold_cleared",
        site_id=site_id,
        visitor_id=visitor_id[:8],
        user_id=str(user.id),
        was_held=was_held,
    )

    return {"visitor_id": visitor_id, "do_not_resolve": False, "cleared": was_held}


@router.post("/{site_id}/{visitor_id}/identify")
async def manual_identify_visitor(
    site_id: str,
    visitor_id: str,
    body: ManualIdentifyRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Manually identify a visitor — for residential IPs or site-owner self-identification."""
    await _verify_site_access(db, site_id, user)

    result = await db.execute(
        select(Visitor).where(
            Visitor.site_id == site_id,
            Visitor.visitor_id == visitor_id,
            human_only_visitor_filter(),
        )
    )
    visitor = result.scalar_one_or_none()
    if not visitor:
        raise HTTPException(status_code=404, detail="Visitor not found")
    # Same hold /resolve honours. The owner can lift it with clear-privacy-hold.
    if visitor.do_not_resolve:
        raise HTTPException(
            status_code=409, detail=_SKIP_REASON_MESSAGES["privacy_opt_out"]
        )

    # ── Identity-write erasure guard (Track A §1b, path 4a) ──
    # This route is the second front door into IdentifiedVisitor: the resolver's
    # own write-boundary guard does not cover it, so without this check a site
    # owner can undo a completed platform-wide erasure by retyping one email.
    # Placed BEFORE the upsert block so it covers both the create branch and the
    # existing-row overwrite branch (which reassigns identified.email) with one
    # check.
    if settings.identity_write_erasure_guard_enabled:
        from apps.api.services.graph_erasure import GRAPH_WRITE_BLOCKING_SCOPES
        from apps.api.services.suppression import is_email_suppressed_any

        # Fail CLOSED, matching _upsert_beam_identity: when the guard cannot
        # prove this person has NOT asked to be forgotten, refuse the write.
        try:
            blocked = await is_email_suppressed_any(
                db, body.email, GRAPH_WRITE_BLOCKING_SCOPES
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("identity_write_guard_failed", error=str(exc))
            blocked = True
        if blocked:
            # 422 and a deliberately generic message, never 403/404 and never the
            # word "erased": this route is tenant-reachable, so the response must
            # not become an existence oracle telling a site owner that a specific
            # stranger was erased platform-wide. 422 is already the shape used for
            # validation rejects on this surface.
            logger.info(
                "identity_write_blocked_erased",
                source="manual",
                visitor_id=visitor_id[:8],
                site_id=site_id,
            )
            raise HTTPException(
                status_code=422, detail="This email cannot be identified."
            )

    # Upsert identified visitor. Locked first, so an enrichment in progress finishes
    # before we decide what the previous person leaves behind.
    await lock_people(db, visitor)
    existing = await db.execute(
        select(IdentifiedVisitor)
        .where(
            IdentifiedVisitor.site_id == site_id,
            IdentifiedVisitor.visitor_id == visitor_id,
        )
        .execution_options(populate_existing=True)
    )
    known = existing.scalar_one_or_none()
    identified = known or IdentifiedVisitor(visitor_id=visitor_id, site_id=site_id)
    await settle_identity_change(
        db,
        visitor,
        known=known,
        becomes=identified,
        email=body.email,
        full_name=body.full_name,
    )
    identified.email = body.email
    if body.full_name:
        identified.full_name = body.full_name
    identified.resolution_provider = "manual"
    identified.confidence_score = 1.0
    db.add(identified)
    visitor.identity_status = "identified"
    await db.flush()

    # In the same transaction: what the owner typed belongs to the identity they typed.
    recorded = await record_evidence(
        db,
        site_id=site_id,
        visitor_id=visitor_id,
        source="manual",
        values={"company_name": body.company_name, "job_title": body.job_title},
        subject_email=body.email,
        fetched_at=datetime.now(timezone.utc),
    )
    if recorded.updates:
        profile = (
            await db.execute(
                select(EnrichmentProfile)
                .where(
                    EnrichmentProfile.site_id == site_id,
                    EnrichmentProfile.visitor_id == visitor_id,
                )
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        if profile is None:
            profile = EnrichmentProfile(
                visitor_id=visitor_id, site_id=site_id, enrichment_completeness=0.3
            )
            db.add(profile)
        for field, value in recorded.updates.items():
            setattr(profile, field, value)
        if any(recorded.updates.values()):
            visitor.enrichment_status = "enriched"
    await db.commit()

    logger.info("visitor_manually_identified", visitor_id=visitor_id[:8])

    return {
        "status": "identified",
        "visitor_id": visitor_id,
        "email": body.email,
        "full_name": body.full_name,
    }


@router.post("/{site_id}/{visitor_id}/earlier-details/{entry_id}/keep")
async def keep_earlier_details(
    site_id: str,
    visitor_id: str,
    entry_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """A member says that an earlier identity is the same person: what was recorded for
    it is current again. Asks no provider."""
    await _verify_site_access(db, site_id, user)
    visitor = None
    if await lock_visitor(db, site_id, visitor_id):
        visitor = await db.scalar(
            select(Visitor)
            .where(
                Visitor.site_id == site_id,
                Visitor.visitor_id == visitor_id,
                human_only_visitor_filter(),
            )
            .execution_options(populate_existing=True)
        )
    entry = visitor and await history_entry(db, site_id, visitor_id, entry_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Earlier details not found")
    if entry.reason != "identity_change":
        raise HTTPException(
            status_code=409, detail="These describe a former employer and cannot be restored."
        )
    known = await db.scalar(
        select(IdentifiedVisitor).filter_by(site_id=site_id, visitor_id=visitor_id)
    )
    await keep_as_same_person(
        db, visitor, known, entry, email=await current_email(db, site_id, visitor_id)
    )
    await db.commit()
    # Audit: ids only, never what was kept.
    logger.info(
        "earlier_details_kept",
        site_id=site_id,
        visitor_id=visitor_id[:8],
        user_id=str(user.id),
        entry_id=str(entry_id),
    )
    return {"status": "kept", "visitor_id": visitor_id}


async def _load_candidate_visitor(
    db: AsyncSession, site_id: str, visitor_id: str, user: User
) -> Visitor:
    """Fetch a visitor that MUST currently be on the candidate tier.

    Shared by reject-candidate / confirm-candidate. Multi-tenancy: access is
    gated by `_verify_site_access` (Site.user_id == user.id) and a miss returns
    404, never 403 — a cross-tenant caller must not learn whether the id exists.
    """
    await _verify_site_access(db, site_id, user)
    result = await db.execute(
        select(Visitor).where(
            Visitor.site_id == site_id,
            Visitor.visitor_id == visitor_id,
            human_only_visitor_filter(),
        )
    )
    visitor = result.scalar_one_or_none()
    if not visitor:
        raise HTTPException(status_code=404, detail="Visitor not found")
    if visitor.identity_status != "candidate":
        raise HTTPException(
            status_code=400,
            detail=f"Visitor is not a candidate (status: {visitor.identity_status}).",
        )
    return visitor


@router.post("/{site_id}/{visitor_id}/reject-candidate")
async def reject_candidate(
    site_id: str,
    visitor_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Reject an unconfirmed candidate match — the human says "that isn't them".

    Returns the visitor to `anonymous` (so the sweep can pick them up again) and
    sets `do_not_email = True` on the existing IdentifiedVisitor row, which every
    emailable/export call site already honours — the rejected match stops being
    contactable immediately, with no new column needed.

    The row itself is NOT hard-deleted (its `resolved_at` stays visible for
    audit; `resolution_logs` remains the authoritative immutable trail). A later
    successful re-resolution overwrites this row and clears `do_not_email` — see
    the upsert-on-conflict path in `_save_identified`.
    """
    visitor = await _load_candidate_visitor(db, site_id, visitor_id, user)

    visitor.identity_status = "anonymous"
    await db.execute(
        update(IdentifiedVisitor)
        .where(
            IdentifiedVisitor.site_id == site_id,
            IdentifiedVisitor.visitor_id == visitor_id,
        )
        .values(do_not_email=True)
    )
    # Otherwise the next sweep reads the same claim and asks the same question.
    if settings.browser_capture_review_enabled:
        await db.execute(
            delete(VisitorEmail).where(
                VisitorEmail.site_id == site_id,
                VisitorEmail.visitor_id == visitor_id,
                VisitorEmail.server_verified.is_(False),
            )
        )
    await db.commit()

    logger.info("candidate_rejected", visitor_id=visitor_id[:8], site_id=site_id)
    return {"status": "anonymous", "visitor_id": visitor_id, "rejected": True}


@router.post("/{site_id}/{visitor_id}/confirm-candidate")
async def confirm_candidate(
    site_id: str,
    visitor_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Confirm an unconfirmed candidate match — the human vouches for it.

    Promotes the visitor to `identified` and stamps `IdentifiedVisitor.confirmed_at`.
    Human confirmation is the ONLY path (besides deterministic first-party
    signals) that produces a verified identity — no confidence score, however
    high, ever promotes a candidate on its own.
    """
    visitor = await _load_candidate_visitor(db, site_id, visitor_id, user)
    identified = (
        await db.execute(
            select(IdentifiedVisitor).where(
                IdentifiedVisitor.site_id == site_id,
                IdentifiedVisitor.visitor_id == visitor_id,
            )
        )
    ).scalar_one_or_none()

    confirmed_at = datetime.now(timezone.utc).replace(tzinfo=None)
    visitor.identity_status = "identified"
    capture = identified is not None and is_unconfirmed_capture(
        identified.resolution_provider
    )
    if identified is not None:
        identified.confirmed_at = confirmed_at
    if capture:
        identified.resolution_provider = "form_capture"
    await db.commit()

    if capture:
        # What an identification normally does on the spot was held back until now.
        site = (await db.execute(select(Site).where(Site.site_id == site_id))).scalar_one()
        await increment_usage(db, site.user_id)
        await IdentityResolver(db).share_confirmed_capture(visitor, identified)

    logger.info("candidate_confirmed", visitor_id=visitor_id[:8], site_id=site_id)
    return {
        "status": "identified",
        "visitor_id": visitor_id,
        "confirmed_at": confirmed_at.isoformat(),
    }


@router.post("/{site_id}/resolve")
async def resolve_site_visitors(
    site_id: str,
    background_tasks: BackgroundTasks,
    reset: bool = Query(False, description="Reset unresolvable visitors back to anonymous for re-processing"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Queue identity resolution + Tier 1 enrichment for eligible visitors.

    Daily cap: Site.daily_resolution_budget identifications/day (default 50,
    free tier). BYOK all APIs to unlock unlimited.
    """
    from sqlalchemy import text as sql_text

    site = await _verify_site_access(db, site_id, user)

    # Budget/BYOK entitlement belongs to the site OWNER, not the caller: a
    # team member spends the owner's allowance (same as the quota metering
    # below), so this must never read the requester's own keys/limits.
    budget = await check_identify_budget(db, site_id, site.user_id)
    if not budget["allowed"]:
        return {
            "status": "limit_reached",
            "limit_kind": "daily_budget",
            "message": (
                f"Daily identification limit reached ({budget['used']}/{budget['limit']}). "
                "Add your own API keys in Settings to unlock unlimited identifications."
            ),
            "used": budget["used"],
            "limit": budget["limit"],
        }

    if reset:
        # Only flip status back to anonymous. resolution_logs are immutable:
        # both the daily identification budget and the 30-day no-retry gate
        # are computed from them, so deleting rows here (as this endpoint
        # used to do) let anyone loop reset+resolve to re-burn paid provider
        # credits on the same visitors, unbounded, same day. Reset visitors
        # become eligible again naturally once the 30-day window passes (or
        # immediately for providers exempt from the recency gate).
        await db.execute(
            sql_text("UPDATE visitors SET identity_status = 'anonymous' WHERE site_id = :sid AND identity_status = 'unresolvable'"),
            {"sid": site_id},
        )
        await db.commit()

    boost_ids = await first_win_boost_site_ids(db, [site_id])
    count_result = await db.execute(
        select(func.count()).select_from(Visitor).where(
            Visitor.site_id == site_id,
            Visitor.identity_status == "anonymous",
            resolution_candidate_filter(
                [site_id] if site_resolves_all_us(site.url) else [],
                no_floor_site_ids=boost_ids,
            ),
            Visitor.do_not_resolve.is_(False),
            # Mirror the sweep this endpoint is about to run: counting visitors
            # it will then skip would report "N eligible" and resolve none.
            resolution_not_deferred_filter(),
            human_only_visitor_filter(),
        )
    )
    eligible_raw = count_result.scalar() or 0

    remaining = (budget["limit"] - budget["used"]) if budget["limit"] else eligible_raw
    eligible = min(eligible_raw, remaining)

    if eligible == 0:
        if eligible_raw > 0:
            return {
                "status": "limit_reached",
                "limit_kind": "daily_budget",
                "message": (
                    f"Daily limit allows {remaining} more identification(s) today, "
                    f"but {eligible_raw} visitor(s) are eligible. "
                    "Add your own API keys to unlock unlimited."
                ),
                "used": budget["used"],
                "limit": budget["limit"],
            }
        return {"status": "no_eligible", "message": "No eligible visitors to resolve yet."}

    background_tasks.add_task(_run_resolution_job, site_id, eligible)

    return {
        "status": "started",
        "queued": eligible,
        "used_today": budget["used"],
        "daily_limit": budget["limit"],
        "is_byok": budget["is_byok"],
        "message": f"Resolving {eligible} visitor(s) in the background. Refresh in a moment to see results.",
    }


@router.post("/{site_id}/{visitor_id}/osint-scan")
async def osint_scan_visitor(
    site_id: str,
    visitor_id: str,
    background_tasks: BackgroundTasks,
    force: bool = Query(False, description="Re-run even if a completed scan exists"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Run free OSINT account scanners (user-scanner + holehe) for ONE visitor.

    Manual, per-visitor trigger. Existence checks rely on public reset/registration
    signals (OSINT) — a legal gray area under some sites' ToS; use responsibly.
    Daily cap: settings.osint_scan_daily_budget scans/site (BYOK = unlimited).
    Results land in EnrichmentProfile.social_context['osint_scan']; the frontend
    polls the visitor-detail endpoint while status == 'scanning'.
    """
    if not settings.enable_osint_scan:
        return {"status": "disabled", "message": "OSINT scanning is not enabled."}

    site = await _verify_site_access(db, site_id, user)

    result = await db.execute(
        select(Visitor).where(Visitor.site_id == site_id, Visitor.visitor_id == visitor_id)
    )
    visitor = result.scalar_one_or_none()
    if not visitor:
        raise HTTPException(status_code=404, detail="Visitor not found")

    id_result = await db.execute(
        select(IdentifiedVisitor).where(
            IdentifiedVisitor.site_id == site_id,
            IdentifiedVisitor.visitor_id == visitor_id,
        )
    )
    identified = id_result.scalar_one_or_none()
    if not identified or not identified.email:
        return {
            "status": "not_identified",
            "message": "Visitor must have an email before OSINT scanning.",
        }
    if is_unconfirmed_capture(identified.resolution_provider):
        return _CONFIRM_FIRST

    prof_result = await db.execute(
        select(EnrichmentProfile).where(
            EnrichmentProfile.site_id == site_id,
            EnrichmentProfile.visitor_id == visitor_id,
        )
    )
    profile = prof_result.scalar_one_or_none()
    current = (profile.social_context or {}).get("osint_scan") if profile else None

    if current and current.get("status") == "scanning":
        return {"status": "scanning", "message": "A scan is already running. Refresh shortly."}
    if current and current.get("status") in ("complete", "cached") and not force:
        return {
            "status": current.get("status"),
            "message": "Already scanned. Showing existing results (use re-scan to refresh).",
        }

    budget = await check_osint_budget(db, site_id, site.user_id)
    if not budget["allowed"]:
        return {
            "status": "limit_reached",
            "message": (
                f"Daily OSINT scan limit reached ({budget['used']}/{budget['limit']}). "
                "Add your own API keys in Settings to unlock unlimited."
            ),
            "used": budget["used"],
            "limit": budget["limit"],
        }

    # Mark scanning so the polling UI shows a spinner immediately.
    if profile is None:
        profile = EnrichmentProfile(
            visitor_id=visitor_id, site_id=site_id, enrichment_completeness=0.0
        )
        db.add(profile)
    sc = dict(profile.social_context or {})
    sc["osint_scan"] = {"status": "scanning", "accounts": [], "engines": [],
                        "summary": {}, "message": "Scanning…"}
    profile.social_context = sc
    await db.commit()

    await increment_osint_usage(site_id)
    background_tasks.add_task(_run_osint_scan_job, site_id, visitor_id)

    return {
        "status": "started",
        "message": "Scanning accounts in the background. Refresh in ~30–60s to see results.",
    }


@router.post("/{site_id}/{visitor_id}/resolve-social")
async def resolve_social_visitor(
    site_id: str,
    visitor_id: str,
    background_tasks: BackgroundTasks,
    force: bool = Query(False, description="Re-run even if a completed resolution exists"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Full social-resolution pipeline for ONE visitor: free OSINT + Maigret +
    rule-base → (auto paid fallback) → Gemini. Manual, per-visitor. Free daily
    cap gates the trigger (settings.osint_scan_daily_budget); the paid stage has
    its own separate credit cap. Results land in
    social_context['social_resolution']; the UI polls visitor-detail while
    status == 'scanning'.
    """
    if not settings.enable_osint_scan:
        return {"status": "disabled", "message": "OSINT scanning is not enabled."}

    site = await _verify_site_access(db, site_id, user)

    visitor = (await db.execute(
        select(Visitor).where(Visitor.site_id == site_id, Visitor.visitor_id == visitor_id)
    )).scalar_one_or_none()
    if not visitor:
        raise HTTPException(status_code=404, detail="Visitor not found")

    identified = (await db.execute(
        select(IdentifiedVisitor).where(
            IdentifiedVisitor.site_id == site_id,
            IdentifiedVisitor.visitor_id == visitor_id,
        )
    )).scalar_one_or_none()
    if not identified or not identified.email:
        return {"status": "not_identified",
                "message": "Visitor must have an email before social resolution."}
    if is_unconfirmed_capture(identified.resolution_provider):
        return _CONFIRM_FIRST

    profile = (await db.execute(
        select(EnrichmentProfile).where(
            EnrichmentProfile.site_id == site_id,
            EnrichmentProfile.visitor_id == visitor_id,
        )
    )).scalar_one_or_none()
    current = (profile.social_context or {}).get("social_resolution") if profile else None

    if current and current.get("status") == "scanning":
        return {"status": "scanning", "message": "Resolution already running. Refresh shortly."}
    if current and current.get("status") == "complete" and not force:
        return {"status": "complete",
                "message": "Already resolved. Use re-scan to refresh."}

    budget = await check_osint_budget(db, site_id, site.user_id)
    if not budget["allowed"]:
        return {
            "status": "limit_reached",
            "message": (
                f"Daily resolution limit reached ({budget['used']}/{budget['limit']}). "
                "Add your own API keys in Settings to unlock unlimited."
            ),
            "used": budget["used"], "limit": budget["limit"],
        }

    if profile is None:
        profile = EnrichmentProfile(
            visitor_id=visitor_id, site_id=site_id, enrichment_completeness=0.0
        )
        db.add(profile)
    sc = dict(profile.social_context or {})
    sc["social_resolution"] = {"status": "scanning", "profiles": [], "stages_run": [],
                               "message": "Resolving social profiles…"}
    profile.social_context = sc
    await db.commit()

    await increment_osint_usage(site_id)
    background_tasks.add_task(_run_social_resolution_job, site_id, visitor_id)

    return {
        "status": "started",
        "message": "Resolving social profiles in the background. Refresh in ~30–90s.",
    }


