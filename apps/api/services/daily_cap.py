"""One shared daily spending cap per kind of paid call, across all sites.

Claim before the request and after the cache check, so cached answers are free.
"""

from datetime import datetime, timezone

from apps.api.services.redis_client import get_redis


async def claim_daily_call(name: str, cap: int) -> bool:
    """Reserve one of today's calls. Without Redis nothing can be counted, so the
    answer is no."""
    key = f"daily_cap:{name}:{datetime.now(timezone.utc):%Y%m%d}"
    try:
        redis = get_redis()
        used = int(await redis.incr(key))
        if used == 1:
            await redis.expire(key, 2 * 86400)
        return used <= cap
    except Exception:
        return False
