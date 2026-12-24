"""Per-site hourly email send cap (CAN-SPAM / deliverability guardrail).

Backed by Redis so the cap holds across workers/replicas. Fails OPEN (allows
the send) if Redis is unreachable — beta volume is low and blocking all email on
a Redis blip is worse than briefly exceeding the cap. The limit is
``settings.max_emails_per_hour_per_site``.

Redis may be private to the API container and lose its data on a restart, so a
missing hour counter is rebuilt from the sent touchpoints in Postgres. Test sends
write no touchpoint, so only those are forgotten across a restart.
"""

from datetime import datetime, timezone

import structlog
from sqlalchemy import func, select

from apps.api.config import settings
from apps.api.models.campaign import Campaign, CampaignTouchpoint
from apps.api.models.database import async_session
from apps.api.services.redis_client import get_redis

logger = structlog.get_logger()


async def _count_sent_since(site_id: str, since: datetime) -> int:
    """Campaign emails sent for ``site_id`` since ``since`` (naive UTC)."""
    async with async_session() as db:
        return (
            await db.execute(
                select(func.count())
                .select_from(CampaignTouchpoint)
                .join(Campaign, Campaign.id == CampaignTouchpoint.campaign_id)
                .where(
                    Campaign.site_id == site_id,
                    CampaignTouchpoint.channel == "email",
                    CampaignTouchpoint.status == "sent",
                    CampaignTouchpoint.sent_at >= since,
                )
            )
        ).scalar_one()


async def _seed_hour_counter(redis, key: str, site_id: str, now: datetime) -> None:
    """Rebuild a missing hour counter from Postgres. Never raises on a DB error:
    the caller then counts from zero, as it did before this seeding existed."""
    hour_start = now.replace(minute=0, second=0, microsecond=0, tzinfo=None)
    try:
        sent = await _count_sent_since(site_id, hour_start)
    except Exception as exc:
        logger.warning("email_rate_limiter_seed_failed", site_id=site_id, error=str(exc))
        return
    # NX: a concurrent send may have seeded or started the counter meanwhile.
    await redis.set(key, sent, nx=True, ex=3600)


async def check_and_reserve_email(site_id: str) -> bool:
    """Reserve one email send for ``site_id`` in the current clock hour.

    Returns True (and reserves a slot) when within the hourly cap, False when the
    cap is already reached. Fails open (returns True) on any Redis error.
    """
    cap = settings.max_emails_per_hour_per_site
    try:
        redis = get_redis()
        now = datetime.now(timezone.utc)
        key = f"email_rate:{site_id}:{now.strftime('%Y%m%d%H')}"
        if not await redis.exists(key):
            await _seed_hour_counter(redis, key, site_id, now)
        count = await redis.incr(key)
        if count == 1:
            await redis.expire(key, 3600)
        if count > cap:
            # Undo the reservation so the counter reflects only permitted sends.
            await redis.decr(key)
            return False
        return True
    except Exception as exc:
        logger.warning("email_rate_limiter_failed_open", site_id=site_id, error=str(exc))
        return True


async def release_email_reservation(site_id: str) -> None:
    """Give back a slot reserved by ``check_and_reserve_email`` when the send it
    was reserved for did not happen — the send failed, or the recipient lost the
    idempotency race and was skipped. Without this, every failed/skipped send
    permanently burns an hourly slot. Best-effort: a lost decrement only
    over-counts slightly, and the counter is clamped so it never goes negative."""
    try:
        redis = get_redis()
        hour = datetime.now(timezone.utc).strftime("%Y%m%d%H")
        key = f"email_rate:{site_id}:{hour}"
        remaining = await redis.decr(key)
        if remaining < 0:
            # decr on an expired/absent key creates it at -1; drop it.
            await redis.delete(key)
    except Exception as exc:
        logger.warning("email_rate_limiter_release_failed", site_id=site_id, error=str(exc))
