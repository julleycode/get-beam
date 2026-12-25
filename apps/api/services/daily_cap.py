"""One shared daily spending cap per kind of paid call, across all sites.

Claim before the request and after the cache check, so cached answers are free.

Claims are rows in ``api_usage_logs`` rather than a Redis counter, because Redis is
private to the API container on Cloudflare and starts empty at every restart. They
belong to no site, so deleting a site does not hand its spending back, and they stay
out of the per-site cost pages.
"""

from datetime import datetime, timezone

import structlog
from sqlalchemy import func, select, text

from apps.api.models.api_usage import ApiUsageLog
from apps.api.models.database import async_session

logger = structlog.get_logger()

CLAIM_CATEGORY = "daily_cap"


async def claim_daily_call(name: str, cap: int) -> bool:
    """Reserve one of today's calls (UTC day). True only once the claim is stored:
    when the database cannot say, the answer is no and nothing is spent.

    Uses its own short transaction, so a claim outlives whatever the caller does. A
    lock per ``name`` makes counting and adding one step across all replicas.
    """
    if cap <= 0:
        return False
    # The column is naive UTC. Set here: the server default follows its time zone.
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    try:
        async with async_session() as db, db.begin():
            await db.execute(text("SET LOCAL lock_timeout = '5s'"))
            await db.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
                {"key": f"{CLAIM_CATEGORY}:{name}"},
            )
            used = await db.scalar(
                select(func.count()).where(
                    ApiUsageLog.category == CLAIM_CATEGORY,
                    ApiUsageLog.operation == name,
                    ApiUsageLog.created_at
                    >= now.replace(hour=0, minute=0, second=0, microsecond=0),
                )
            )
            if used >= cap:
                return False
            db.add(
                ApiUsageLog(
                    provider="beam",
                    category=CLAIM_CATEGORY,
                    operation=name,
                    success=True,
                    cost_usd=0.0,
                    created_at=now,
                )
            )
        return True
    except Exception as exc:
        logger.warning("daily_cap_claim_failed", cap=name, error_type=type(exc).__name__)
        return False
