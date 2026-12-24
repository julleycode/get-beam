"""Rebuilding the hourly email cap from real Postgres rows and a real Redis."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from apps.api.models.campaign import Campaign, CampaignTouchpoint
from apps.api.services import email_rate_limiter as rl

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


@pytest_asyncio.fixture
async def redis(monkeypatch):
    client = Redis.from_url(rl.settings.redis_url, decode_responses=True)
    monkeypatch.setattr(rl, "get_redis", lambda: client)
    monkeypatch.setattr(rl.settings, "max_emails_per_hour_per_site", 50)
    yield client
    await client.aclose()


@pytest_asyncio.fixture
async def site(test_engine, redis, monkeypatch):
    monkeypatch.setattr(
        rl, "async_session", async_sessionmaker(test_engine, class_=AsyncSession)
    )
    site_id = f"site_{uuid.uuid4().hex[:12]}"
    yield site_id
    keys = await redis.keys(f"email_rate:{site_id}*")
    if keys:
        await redis.delete(*keys)


def _hour_start() -> datetime:
    return datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0, tzinfo=None)


async def _add(db, site_id, count, *, sent_at, channel="email", status="sent"):
    campaign = Campaign(site_id=site_id, name="c", plan={})
    db.add(campaign)
    await db.flush()
    db.add_all(
        CampaignTouchpoint(
            campaign_id=campaign.id, visitor_id=f"v{n}", channel=channel,
            touchpoint_order=1, status=status, content={}, sent_at=sent_at,
        )
        for n in range(count)
    )
    await db.commit()


async def test_49_sent_this_hour_leave_exactly_one(test_db, site, redis):
    await _add(test_db, site, 48, sent_at=datetime.now(timezone.utc).replace(tzinfo=None))
    await _add(test_db, site, 1, sent_at=_hour_start())  # the boundary counts
    assert await redis.keys(f"email_rate:{site}*") == []
    assert await rl.check_and_reserve_email(site) is True
    assert await rl.check_and_reserve_email(site) is False


async def test_only_this_hours_sent_emails_of_this_site_count(test_db, site):
    now = _hour_start()
    await _add(test_db, site, 60, sent_at=now - timedelta(microseconds=1))
    await _add(test_db, f"{site}_other", 60, sent_at=now)
    await _add(test_db, site, 60, sent_at=now, channel="linkedin")
    await _add(test_db, site, 60, sent_at=now, status="failed")
    assert await rl._count_sent_since(site, now) == 0
    assert await rl.check_and_reserve_email(site) is True


async def test_database_error_still_allows(site, monkeypatch):
    def broken():
        raise RuntimeError("database down")

    monkeypatch.setattr(rl, "async_session", broken)
    assert await rl.check_and_reserve_email(site) is True
