"""Weekly cross-tenant reply-strategy aggregate (engage Phase 2).

Follows ``campaign_benchmark``: consenting sites only, a category below the floor
gets no row at all, and nothing here compares one period with another, because the
difference between two pooled totals can expose a single tenant near the floor.

Consent is ``Site.engage_learning_contribution_enabled`` alone. The identity co-op
and campaign-benchmark flags cover other purposes and are never read here.
"""

from datetime import datetime, timedelta, timezone

import structlog
from sqlalchemy import delete, func, select

from apps.api.config import settings
from apps.api.models.database import async_session
from apps.api.models.engage_benchmark import EngageBenchmark
from apps.api.models.site import Site
from apps.api.services.campaign_benchmark import normalize_category, period_label
from apps.api.services.engage_track_record import compute_track_record

logger = structlog.get_logger()

# Counted in accounts, not sites, so one owner with five sites cannot clear it alone.
ENGAGE_BENCHMARK_K_FLOOR = 5

_LOCK_KEY = "engage_benchmark_aggregate"
_WINDOW = timedelta(days=7)


async def aggregate_engage_benchmarks() -> int:
    """Rebuild the current period's rows. Returns how many were written."""
    if not settings.engage_benchmark_enabled:
        return 0

    now = datetime.now(timezone.utc)
    period = period_label(now)
    async with async_session() as db:
        # Transaction-scoped, so the commit below releases it.
        locked = await db.execute(
            select(func.pg_try_advisory_xact_lock(func.hashtext(_LOCK_KEY)))
        )
        if not locked.scalar():
            return 0

        sites = (
            await db.execute(
                select(Site.site_id, Site.user_id, Site.category).where(
                    Site.engage_learning_contribution_enabled.is_(True)
                )
            )
        ).all()
        pooled: dict[tuple[str, str], dict] = {}
        for site_id, owner_id, category in sites:
            for s in await compute_track_record(db, site_id, since=now - _WINDOW):
                bucket = pooled.setdefault(
                    (normalize_category(category), s.strategy),
                    {"owners": set(), "sites": 0, "sends": 0, "replies": 0,
                     "contacts": 0, "positive_contacts": 0},
                )
                bucket["owners"].add(owner_id)
                bucket["sites"] += 1
                bucket["sends"] += s.sends
                bucket["replies"] += s.replies
                bucket["contacts"] += s.sample_n
                bucket["positive_contacts"] += s.positive_contacts

        # Replace rather than upsert: a re-run after someone opts out must not leave
        # behind a row that no longer clears the floor.
        await db.execute(delete(EngageBenchmark).where(EngageBenchmark.period == period))
        rows = [
            EngageBenchmark(
                category_normalized=category,
                strategy=strategy,
                period=period,
                sends=b["sends"],
                replies=b["replies"],
                contacts=b["contacts"],
                positive_contacts=b["positive_contacts"],
                contributing_site_count=b["sites"],
            )
            for (category, strategy), b in sorted(pooled.items())
            if len(b["owners"]) >= ENGAGE_BENCHMARK_K_FLOOR
        ]
        db.add_all(rows)
        await db.commit()

    if rows:
        logger.info("engage_benchmarks_written", period=period, rows=len(rows))
    return len(rows)
