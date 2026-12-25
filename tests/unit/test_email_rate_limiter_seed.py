"""The hourly email cap is rebuilt from Postgres when Redis lost its counter."""

from datetime import datetime, timezone

import fakeredis.aioredis
import pytest

from apps.api.services import email_rate_limiter as rl

SITE = "site_seed"


@pytest.fixture
def redis(monkeypatch):
    client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr(rl, "get_redis", lambda: client)
    monkeypatch.setattr(rl.settings, "max_emails_per_hour_per_site", 50)
    return client


@pytest.fixture
def sent(monkeypatch):
    """Replace the database count; records every call."""
    calls = []

    def install(result):
        async def count(site_id, since):
            calls.append((site_id, since))
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr(rl, "_count_sent_since", count)
        return calls

    return install


async def test_missing_counter_is_seeded_so_the_cap_still_holds(redis, sent):
    calls = sent(49)
    assert await rl.check_and_reserve_email(SITE) is True
    assert await rl.check_and_reserve_email(SITE) is False
    assert await rl.check_and_reserve_email(SITE) is False
    assert len(calls) == 1  # only the first call needed the database


async def test_counts_from_the_start_of_the_utc_hour_in_naive_utc(redis, sent):
    calls = sent(0)
    before = datetime.now(timezone.utc)
    await rl.check_and_reserve_email(SITE)
    after = datetime.now(timezone.utc)
    site_id, since = calls[0]
    assert site_id == SITE
    assert since.tzinfo is None
    assert since in {
        moment.replace(minute=0, second=0, microsecond=0, tzinfo=None) for moment in (before, after)
    }


@pytest.mark.parametrize("already_sent", [0, 7])
async def test_seeded_counter_expires(redis, sent, already_sent):
    sent(already_sent)
    await rl.check_and_reserve_email(SITE)
    (key,) = await redis.keys("email_rate:*")
    assert int(await redis.get(key)) == already_sent + 1
    assert 0 < await redis.ttl(key) <= 3600


async def test_database_error_still_allows_and_starts_counting(redis, sent):
    sent(RuntimeError("database down"))
    assert await rl.check_and_reserve_email(SITE) is True
    (key,) = await redis.keys("email_rate:*")
    assert await redis.get(key) == "1"
    assert 0 < await redis.ttl(key) <= 3600


async def test_a_counter_started_meanwhile_is_not_overwritten(redis, monkeypatch):
    async def count(site_id, since):
        key = f"email_rate:{site_id}:{datetime.now(timezone.utc).strftime('%Y%m%d%H')}"
        await redis.set(key, 50)
        return 3

    monkeypatch.setattr(rl, "_count_sent_since", count)
    assert await rl.check_and_reserve_email(SITE) is False


async def test_redis_error_still_allows(monkeypatch):
    def broken():
        raise ConnectionError("redis down")

    monkeypatch.setattr(rl, "get_redis", broken)
    assert await rl.check_and_reserve_email(SITE) is True
