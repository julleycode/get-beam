"""Weekly k-anonymous engagement benchmark across consenting sites (Phase 2).

Same posture as ``services/campaign_benchmark.py``, whose category vocabulary it
reuses. The invariants, all load-bearing:

* **Its own consent.** Only ``Site.engage_learning_contribution_enabled`` counts.
  The identity co-op flag and the campaign-benchmark flag were agreed to for other
  purposes and are never read here.
* **No trace.** A site that has not consented is never fetched, counted or logged.
* **k-floor.** A (category, approach) pool with fewer than
  ``ENGAGE_BENCHMARK_K_FLOOR`` distinct OWNERS that actually supplied data is
  discarded — never written as a partial row. Owners, not sites: someone with
  several sites could subtract their own and read what is left.
  ``contributing_site_count`` still records sites, so it can exceed the owners.
* **No deltas.** Only the last COMPLETED ISO week is written, once. A published
  row is never revised, so two versions of it cannot be differenced to isolate a
  site that joined or left in between.
"""

from datetime import datetime, timedelta, timezone

import structlog
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.models.engage_benchmark import EngageBenchmark
from apps.api.models.site import Site
from apps.api.services.ai_reply import DRAFT_STRATEGIES
from apps.api.services.campaign_benchmark import normalize_category, period_label
from apps.api.services.engage_track_record import compute_track_record

logger = structlog.get_logger()

ENGAGE_BENCHMARK_K_FLOOR = 5

_LOCK_KEY = "engage_benchmark_aggregate"


def last_completed_week(now: datetime) -> tuple[datetime, datetime]:
    """Half-open UTC bounds ``[Monday, next Monday)`` of the week before ``now``."""
    now = now.astimezone(timezone.utc)
    this_monday = (now - timedelta(days=now.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return this_monday - timedelta(days=7), this_monday


async def aggregate_engage_benchmarks(db: AsyncSession) -> int:
    """Publish the last completed week. Returns the number of rows written.

    Runs as ONE transaction holding a transaction-scoped advisory lock, so the
    lock cannot outlive the work or be released on a different pooled connection.
    """
    if not settings.engage_benchmark_enabled:
        return 0

    locked = (
        await db.execute(
            text("SELECT pg_try_advisory_xact_lock(hashtext(:key))"),
            {"key": _LOCK_KEY},
        )
    ).scalar()
    if not locked:
        await db.rollback()
        return 0

    sites = (
        await db.execute(
            select(Site.site_id, Site.category, Site.user_id).where(
                Site.engage_learning_contribution_enabled.is_(True)
            )
        )
    ).all()
    if not sites:
        await db.rollback()
        return 0

    start, end = last_completed_week(datetime.now(timezone.utc))
    pools: dict[tuple[str, str], dict[str, int]] = {}
    owners: dict[tuple[str, str], set] = {}
    for site_id, category, owner_id in sites:
        for stats in await compute_track_record(db, site_id, since=start, until=end):
            # Closed vocabulary only: nothing tenant-authored may cross over. A
            # site with nothing measured must not help a pool clear the floor.
            if stats.strategy not in DRAFT_STRATEGIES or stats.sample_size == 0:
                continue
            key = (normalize_category(category), stats.strategy)
            owners.setdefault(key, set()).add(owner_id)
            pool = pools.setdefault(
                key,
                {
                    "sends": 0,
                    "sample_contacts": 0,
                    "positive_contacts": 0,
                    "contributing_site_count": 0,
                },
            )
            pool["sends"] += stats.sends
            pool["sample_contacts"] += stats.sample_size
            pool["positive_contacts"] += stats.positive_contacts
            pool["contributing_site_count"] += 1

    written = 0
    for (category_normalized, strategy), pool in sorted(pools.items()):
        if len(owners[category_normalized, strategy]) < ENGAGE_BENCHMARK_K_FLOOR:
            continue
        result = await db.execute(
            pg_insert(EngageBenchmark)
            .values(
                category_normalized=category_normalized,
                strategy=strategy,
                period=period_label(start),
                period_start=start,
                period_end=end,
                **pool,
            )
            .on_conflict_do_nothing(
                constraint="uq_engage_benchmarks_category_strategy_period"
            )
            .returning(EngageBenchmark.id)
        )
        written += result.scalar_one_or_none() is not None
    await db.commit()
    if written:
        logger.info("engage_benchmarks_written", rows=written)
    return written
