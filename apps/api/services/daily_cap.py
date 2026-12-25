"""One shared daily spending cap per kind of paid call, across all sites.

Claim before the request and after the cache check, so cached answers are free.

Redis counts, so claims need no database lock. Redis is private to the API container
on Cloudflare and starts empty at every restart, so every claim is also a row in
``api_usage_logs``, and a missing counter is rebuilt from today's rows. They belong to
no site, so deleting a site does not hand its spending back, and they stay out of the
per-site cost pages and out of customer usage.

The counter is ``generation * SPAN + claims``. The generation is random and new after
every rebuild. A claim that was counted by a lost counter, but not stored in time for
the rebuild to see it, finds another generation and counts itself again.

Fails closed: when Redis or the database cannot say, nothing is spent.
"""

import secrets
from datetime import datetime, timezone

import structlog
from sqlalchemy import func, select

from apps.api.models.api_usage import ApiUsageLog
from apps.api.models.database import async_session
from apps.api.services.redis_client import get_redis

logger = structlog.get_logger()

CLAIM_CATEGORY = "daily_cap"
_SPAN = 10**9
_KEEP_SECONDS = 2 * 86400


async def claim_daily_call(name: str, cap: int) -> bool:
    """Reserve one of today's calls (UTC day). True only once the claim is stored.

    Opens a short database session of its own, so a claim outlives whatever the caller
    does. Never call it while holding a connection: with a small pool, callers that
    each hold one and wait for a second block everybody.
    """
    if cap <= 0:
        return False
    # The column is naive UTC. Set here: the server default follows its time zone.
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    try:
        generation = await _reserve(name, cap, now)
        if generation is None:
            return False
        await _store(name, now)
        value = await get_redis().get(_key(name, now))
        if value is not None and int(value) // _SPAN == generation:
            return True
        # Redis was emptied in between. Whether the rebuild saw our row is unknown, so
        # count once more: that may waste one call, but never spends one too many.
        return await _reserve(name, cap, now) is not None
    except Exception as exc:
        logger.warning("daily_cap_claim_failed", cap=name, error_type=type(exc).__name__)
        return False


def _key(name: str, now: datetime) -> str:
    return f"daily_cap:{name}:{now:%Y%m%d}"


async def _reserve(name: str, cap: int, now: datetime) -> int | None:
    """Count one claim. The counter's generation, or None when the cap is reached."""
    redis, key = get_redis(), _key(name, now)
    value = await redis.get(key)
    if value is None:
        fresh = secrets.randbelow(10**6) + 1
        # NX: another claim may have rebuilt it meanwhile.
        await redis.set(key, fresh * _SPAN + await _stored(name, now), nx=True, ex=_KEEP_SECONDS)
    elif int(value) % _SPAN >= cap:
        return None
    generation, used = divmod(int(await redis.incr(key)), _SPAN)
    if not generation:
        # The counter vanished just now and INCR started one that knows nothing.
        await redis.delete(key)
        return None
    return generation if used <= cap else None


async def _stored(name: str, now: datetime) -> int:
    async with async_session() as db:
        return await db.scalar(
            select(func.count()).where(
                ApiUsageLog.category == CLAIM_CATEGORY,
                ApiUsageLog.operation == name,
                ApiUsageLog.created_at >= now.replace(hour=0, minute=0, second=0, microsecond=0),
            )
        )


async def _store(name: str, now: datetime) -> None:
    async with async_session() as db:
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
        await db.commit()
