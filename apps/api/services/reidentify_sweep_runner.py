"""Automatic re-identify sweep: look unresolved visitors up again on another IP.

Each unresolved visitor gets ``auto_reidentify_max_attempts`` lifetime attempts
(the first identify counts), one per ``auto_reidentify_cadence_days``, never twice
on the same IP. All state is on the visitor row, so erasing the visitor erases it.
"""

import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone

import structlog
from sqlalchemy import func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.models.database import async_session
from apps.api.models.event import Event
from apps.api.models.site import Site
from apps.api.models.visitor import Visitor
from apps.api.services.agent_visitor_filters import human_only_visitor_filter
from apps.api.services.billing import check_usage_allowed, increment_usage
from apps.api.services.enricher import Enricher
from apps.api.services.identity_resolver import (
    IP_DEFERRED,
    IP_FUTILE,
    IdentityResolver,
)
from apps.api.services.reidentify_ranker import IpEvidence, pick_next_ip
from apps.api.services.resolution_claim import visitor_claim
from apps.api.services.resolution_eligibility import (
    first_win_boost_site_ids,
    resolution_candidate_filter,
    resolution_not_deferred_filter,
    site_resolves_all_us,
)
from apps.api.services.usage_limits import (
    get_resolution_attempts_today,
    get_site_daily_budget,
)

logger = structlog.get_logger()

_SWEEP_LOCK_KEY = "beam_reidentify_sweep"
MAX_PER_SITE = 20
# After this many evaluations with nothing to look up, wait for a new visit.
MAX_IDLE_SKIPS = 8
# How long a site's own failed lookup rules an IP out for its other visitors.
# Same window as the resolver's per-visitor recency gate.
SITE_NEGATIVE_DAYS = 30
_UNRESOLVED = ("unresolvable", "vpn_filtered")

# Every IP this site paid to look up without success in the window. Rows from
# before the ledger existed have no tried_ips; their lookup used the visitor's
# newest IP at the time, which the events still show.
_SITE_NEGATIVE_IPS_SQL = text(
    """
    WITH failed AS (
        SELECT v.visitor_id, v.auto_reidentify_tried_ips AS tried, l.at
        FROM (
            SELECT visitor_id, MAX(created_at) AS at
            FROM resolution_logs
            WHERE site_id = :site_id AND success IS FALSE AND created_at >= :since
            GROUP BY visitor_id
        ) l
        JOIN visitors v ON v.site_id = :site_id AND v.visitor_id = l.visitor_id
        WHERE v.identity_status IN ('unresolvable', 'vpn_filtered')
    )
    SELECT jsonb_array_elements_text(tried) FROM failed WHERE tried IS NOT NULL
    UNION
    SELECT e.ip_address
    FROM failed f
    CROSS JOIN LATERAL (
        SELECT ip_address FROM events
        WHERE site_id = :site_id AND visitor_id = f.visitor_id
          AND ip_address <> '' AND NOT is_flagged_abuse AND created_at <= f.at
        ORDER BY created_at DESC LIMIT 1
    ) e
    WHERE f.tried IS NULL
    """
)

# Same inference for one visitor, over its whole lookup history.
_VISITOR_HISTORY_SQL = text(
    """
    SELECT l.created_at, e.ip_address
    FROM resolution_logs l
    LEFT JOIN LATERAL (
        SELECT ip_address FROM events
        WHERE site_id = l.site_id AND visitor_id = l.visitor_id
          AND ip_address <> '' AND NOT is_flagged_abuse AND created_at <= l.created_at
        ORDER BY created_at DESC LIMIT 1
    ) e ON TRUE
    WHERE l.site_id = :site_id AND l.visitor_id = :visitor_id
    """
)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _cadence() -> timedelta:
    return timedelta(days=settings.auto_reidentify_cadence_days)


def _eligible(site_id: str, all_us: bool, boost_ids: list[str]) -> list:
    """Everything that must hold, both when selecting and again under the claim."""
    next_at = Visitor.auto_reidentify_next_at
    return [
        Visitor.site_id == site_id,
        Visitor.identity_status.in_(_UNRESOLVED),
        Visitor.auto_reidentify_count < settings.auto_reidentify_max_attempts,
        or_(next_at.is_(None), next_at <= _now()),
        or_(
            Visitor.auto_reidentify_skip_count < MAX_IDLE_SKIPS,
            Visitor.last_seen > next_at - _cadence(),
        ),
        Visitor.do_not_resolve.is_(False),
        Visitor.is_abuse_flagged.is_(False),
        Visitor.is_bot_suspect.is_(False),
        Visitor.is_agent_operated.is_(False),
        resolution_not_deferred_filter(),
        resolution_candidate_filter(
            [site_id] if all_us else [], no_floor_site_ids=boost_ids
        ),
        human_only_visitor_filter(),
    ]


async def _select_batch(db: AsyncSession, eligible: list, damping: bool) -> list[uuid.UUID]:
    """Alternate never-evaluated and due rows so neither backlog starves the other."""
    is_new = Visitor.auto_reidentify_next_at.is_(None)
    # Customer-confirmed internal traffic goes last, as in the main sweep.
    internal_last = (
        [Visitor.internal_override.is_distinct_from("internal").desc()] if damping else []
    )
    turn = func.row_number().over(
        partition_by=is_new,
        order_by=[
            *internal_last,
            Visitor.auto_reidentify_next_at.asc(),
            Visitor.intent_score.desc(),
            Visitor.id,
        ],
    )
    rows = await db.execute(
        select(Visitor.id)
        .where(*eligible)
        .order_by(*internal_last, turn, is_new)
        .limit(MAX_PER_SITE)
    )
    return list(rows.scalars().all())


async def _ip_evidence(db: AsyncSession, site_id: str, visitor_id: str) -> list[IpEvidence]:
    rows = await db.execute(
        select(
            Event.ip_address,
            func.max(Event.created_at),
            func.count(func.distinct(func.date(Event.created_at))),
            func.max(Event.scroll_depth),
            func.avg(Event.time_on_page).filter(Event.time_on_page > 0),
            func.count().filter(Event.event_type == "pageview"),
        )
        .where(
            Event.site_id == site_id,
            Event.visitor_id == visitor_id,
            Event.ip_address != "",
            Event.is_flagged_abuse.is_(False),
        )
        .group_by(Event.ip_address)
    )
    return [
        IpEvidence(ip, seen, days or 0, scroll or 0, float(avg or 0), views or 0)
        for ip, seen, days, scroll, avg, views in rows.all()
    ]


async def _seed_history(db: AsyncSession, visitor: Visitor) -> bool:
    """Collect pre-ledger lookups once. False when the last one is under a cadence old."""
    rows = (
        await db.execute(
            _VISITOR_HISTORY_SQL,
            {"site_id": visitor.site_id, "visitor_id": visitor.visitor_id},
        )
    ).all()
    visitor.auto_reidentify_tried_ips = sorted({ip for _, ip in rows if ip})
    due = True
    if rows:
        visitor.auto_reidentify_count = max(visitor.auto_reidentify_count, 1)
        next_at = max(at for at, _ in rows) + _cadence()
        due = next_at <= _now()
        if not due:
            visitor.auto_reidentify_next_at = next_at
    await db.commit()
    return due


async def _stamp(
    db: AsyncSession, pk: uuid.UUID, tried: list[str], *, attempted: bool
) -> None:
    """Record one evaluation. A plain UPDATE: a rollback may have expired the row."""
    counter = (
        Visitor.auto_reidentify_count if attempted else Visitor.auto_reidentify_skip_count
    )
    await db.execute(
        update(Visitor)
        .where(Visitor.id == pk)
        .values(
            {
                counter: counter + 1,
                Visitor.auto_reidentify_tried_ips: tried,
                Visitor.auto_reidentify_next_at: _now() + _cadence(),
            }
        )
        .execution_options(synchronize_session=False)
    )
    await db.commit()


async def _reidentify_one(
    db: AsyncSession,
    resolver: IdentityResolver,
    pk: uuid.UUID,
    *,
    eligible: list,
    user_id: uuid.UUID,
    site_negatives: set[str],
) -> str:
    """Run one claimed visitor. Returns what happened, for the counters."""
    visitor = await db.scalar(
        select(Visitor)
        .where(Visitor.id == pk, *eligible)
        .execution_options(populate_existing=True)
    )
    if visitor is None:
        return "changed"
    site_id, visitor_id = visitor.site_id, visitor.visitor_id
    if visitor.auto_reidentify_tried_ips is None and not await _seed_history(db, visitor):
        return "not_due"

    tried = list(visitor.auto_reidentify_tried_ips or [])
    if await resolver._is_email_opted_out(visitor):
        await _stamp(db, pk, tried, attempted=False)
        return "suppressed"
    choice = pick_next_ip(
        await _ip_evidence(db, site_id, visitor_id), site_negatives.union(tried)
    )
    if choice is None:
        await _stamp(db, pk, tried, attempted=False)
        return "no_new_ip"

    identified = None
    failed = False
    try:
        identified = await resolver.resolve(
            visitor, override_ip=choice.ip, ip_seen_at=choice.last_seen
        )
    except Exception as exc:
        failed = True
        await db.rollback()
        logger.warning(
            "reidentify_visitor_error", visitor_id=visitor_id[:8], error=type(exc).__name__
        )

    outcome = resolver.ip_outcome
    if outcome is None:
        if failed:
            await _stamp(db, pk, tried, attempted=False)
            return "error"
        # A first-party signal answered without a lookup, or the daily budget ran
        # out between our check and the resolver's.
        return "resolved_free" if identified else "not_sent"
    if outcome == IP_DEFERRED and not failed:
        return "deferred"  # the resolver's outage watermark brings it back

    # Once a provider may have been paid it counts, even if the run then crashed.
    if outcome != IP_FUTILE:
        site_negatives.add(choice.ip)
    await _stamp(db, pk, [*tried, choice.ip], attempted=outcome != IP_FUTILE)
    if identified is None:
        return "error" if failed else ("masked" if outcome == IP_FUTILE else "no_match")

    await increment_usage(db, user_id)
    try:
        await Enricher(db).enrich_tier1(visitor, identified)
    except Exception as exc:
        await db.rollback()
        logger.warning(
            "reidentify_enrich_error", visitor_id=visitor_id[:8], error=type(exc).__name__
        )
    return "resolved"


async def run_reidentify_for_site(db: AsyncSession, site: Site) -> Counter:
    """Work through one site's due visitors until a spend gate says stop."""
    # Plain values: a rollback on ``db`` would expire a Site loaded from it.
    site_id, user_id = site.site_id, site.user_id
    eligible = _eligible(
        site_id,
        site_resolves_all_us(site.url),
        await first_win_boost_site_ids(db, [site_id]),
    )
    counters: Counter = Counter()
    batch = await _select_batch(db, eligible, site.internal_damping_enabled)
    if not batch:
        return counters

    rows = await db.execute(
        _SITE_NEGATIVE_IPS_SQL,
        {"site_id": site_id, "since": _now() - timedelta(days=SITE_NEGATIVE_DAYS)},
    )
    site_negatives = set(rows.scalars().all())
    budget = await get_site_daily_budget(db, site_id)
    allowance = -(-budget * settings.auto_reidentify_budget_percent // 100)
    resolver = IdentityResolver(db)

    for pk in batch:
        async with visitor_claim(pk) as held:
            # Fails closed: without Redis two lanes could pay for one visitor.
            if held is not True:
                counters["busy"] += 1
                continue
            if not await check_usage_allowed(db, user_id):
                counters["stopped_plan_limit"] = 1
                break
            if await get_resolution_attempts_today(db, site_id) >= allowance:
                counters["stopped_budget"] = 1
                break
            result = await _reidentify_one(
                db,
                resolver,
                pk,
                eligible=eligible,
                user_id=user_id,
                site_negatives=site_negatives,
            )
            counters[result] += 1

    logger.info("reidentify_site_complete", site_id=site_id, **counters)
    return counters


async def run_reidentify_sweep() -> None:
    """Sweep every tracked site that has not opted out. One replica at a time."""
    if not settings.auto_reidentify_enabled:
        return
    async with async_session() as lock_db:
        locked = await lock_db.scalar(
            text("SELECT pg_try_advisory_lock(hashtext(:key))"), {"key": _SWEEP_LOCK_KEY}
        )
        if not locked:
            logger.info("reidentify_sweep_lock_busy")
            return
        try:
            sites = await lock_db.scalars(
                select(Site).where(
                    Site.tracking_enabled.is_(True),
                    Site.auto_reidentify_opt_out.is_(False),
                )
            )
            for site in sites.all():
                try:
                    async with async_session() as db:
                        await run_reidentify_for_site(db, site)
                except Exception as exc:
                    # Type only: a database error's text carries its parameters,
                    # and ours include IPs.
                    logger.error(
                        "reidentify_site_failed",
                        site_id=site.site_id,
                        error=type(exc).__name__,
                    )
        finally:
            await lock_db.execute(
                text("SELECT pg_advisory_unlock(hashtext(:key))"), {"key": _SWEEP_LOCK_KEY}
            )
