"""Outages, spending caps and answers Postgres cannot store."""

import asyncio
import json
from datetime import datetime, timedelta

import pytest
from fastapi import Depends
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from apps.api.config import settings
from apps.api.dependencies import get_current_user, require_admin
from apps.api.main import app
from apps.api.models.api_usage import ApiUsageLog
from apps.api.models.database import get_db
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.enrichment_evidence import EnrichmentFieldValue
from apps.api.models.job_change_event import JobChangeEvent
from apps.api.models.site import Site
from apps.api.models.user import User
from apps.api.models.visitor import Visitor
from apps.api.services import daily_cap
from apps.api.services import enrichment_evidence as ev
from apps.api.services import job_change_detector as jcd
from apps.api.services.enricher import Enricher
from apps.api.services.redis_client import get_redis
from tests.integration.enrichment_world import (  # noqa: F401  fixtures
    APOLLO,
    JANE,
    JANE_AT_PDL,
    PDL,
    SITE,
    VID,
    net,
    world,
)

pytestmark = pytest.mark.integration

APOLLO_HIT = (200, {"person": {"title": "CEO", "organization": {"name": "Acme"}}})


async def _status(world) -> str:
    async with world.sessions() as db:
        return await db.scalar(select(Visitor.enrichment_status))


async def _locked(world) -> bool:
    """Whether somebody still holds the visitor row."""
    async with world.sessions() as db:
        free = await db.execute(text("SELECT 1 FROM visitors FOR UPDATE SKIP LOCKED"))
        return free.first() is None


# ── spending caps ──


async def test_the_cap_holds_under_concurrency_and_a_lost_redis(world):
    first = await asyncio.gather(*(daily_cap.claim_daily_call("t", 7) for _ in range(60)))
    await get_redis().flushdb()
    second = await asyncio.gather(*(daily_cap.claim_daily_call("t", 7) for _ in range(10)))
    assert (sum(first), sum(second)) == (7, 0)
    assert await daily_cap.claim_daily_call("another", 1)
    assert not await daily_cap.claim_daily_call("closed", 0)


async def test_yesterdays_claims_and_ordinary_calls_do_not_count(world, monkeypatch):
    async with world.sessions() as db:
        db.add(ApiUsageLog(provider="pdl", category="enrichment", operation="t", success=True))
        await db.commit()
    assert await daily_cap.claim_daily_call("t", 1)
    assert not await daily_cap.claim_daily_call("t", 1)

    class Tomorrow(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) + timedelta(days=1)

    monkeypatch.setattr(daily_cap, "datetime", Tomorrow)
    assert await daily_cap.claim_daily_call("t", 1)
    await get_redis().flushdb()
    assert not await daily_cap.claim_daily_call("t", 1)


async def test_redis_emptied_in_the_middle_of_a_claim(world, monkeypatch):
    """Counted by a counter that is gone, and stored too late for the rebuild."""
    store = daily_cap._store
    other = []

    async def emptied(name, now):
        monkeypatch.setattr(daily_cap, "_store", store)
        await get_redis().flushdb()
        other.append(await daily_cap.claim_daily_call(name, 1))
        await store(name, now)

    monkeypatch.setattr(daily_cap, "_store", emptied)
    mine = await daily_cap.claim_daily_call("t", 1)
    assert [mine, *other].count(True) <= 1


async def test_redis_emptied_again_and_again_under_load(world):
    done = False

    async def empty():
        while not done:
            await get_redis().flushdb()
            await asyncio.sleep(0.01)

    emptying = asyncio.create_task(empty())
    won = await asyncio.gather(*(daily_cap.claim_daily_call("t", 9) for _ in range(80)))
    done = True
    await emptying
    assert won.count(True) <= 9


async def test_nothing_is_spent_when_redis_cannot_answer(world, monkeypatch):
    def down():
        raise ConnectionError("redis is down")

    monkeypatch.setattr(daily_cap, "get_redis", down)
    assert not await daily_cap.claim_daily_call("t", 5)


async def test_nothing_is_spent_when_the_database_cannot_answer(world, net, monkeypatch):
    def down():
        raise ConnectionError("database is down")

    monkeypatch.setattr(daily_cap, "async_session", down)
    net.answers.update({PDL: (503, {}), APOLLO: APOLLO_HIT})
    await world.person()
    await world.enrich()
    assert not net.calls.count(APOLLO)


async def test_the_last_calls_of_the_day(world):
    for _ in range(45):
        assert await daily_cap.claim_daily_call("t", 50)
    won = await asyncio.gather(*(daily_cap.claim_daily_call("t", 50) for _ in range(50)))
    assert sum(won) == 5


@pytest.mark.parametrize("zone", ["Asia/Ho_Chi_Minh", "America/Los_Angeles"])
async def test_a_day_is_a_utc_day_in_every_database_time_zone(world, monkeypatch, zone):
    engine = create_async_engine(
        settings.database_url, connect_args={"server_settings": {"timezone": zone}}
    )
    monkeypatch.setattr(daily_cap, "async_session", async_sessionmaker(engine))

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return at

    won = []
    for moment in ("25 23:59:59", "25 23:59:59", "26 00:00:00", "26 08:00:00"):
        at = datetime.fromisoformat(f"2026-12-{moment}+00:00")
        monkeypatch.setattr(daily_cap, "datetime", Clock)
        won.append(await daily_cap.claim_daily_call("t", 1))
        await get_redis().flushdb()
    await engine.dispose()
    assert won == [True, False, True, False]


async def test_claims_are_not_customer_usage(world, monkeypatch):
    async def owner(db=Depends(get_db)):
        return await db.scalar(select(User))

    # The cost page is for the operator only.
    for dependency in (get_current_user, require_admin):
        monkeypatch.setitem(app.dependency_overrides, dependency, owner)

    async def totals():
        pages = (
            f"/api/v1/costs/{SITE}/summary",
            f"/api/v1/sites/{SITE}/ingest-health",
            "/api/v1/billing/status",
        )
        answers = [await world.client.get(page) for page in pages]
        assert [answer.status_code for answer in answers] == [200] * 3
        return [answer.text for answer in answers]

    before = await totals()
    for _ in range(5):
        assert await daily_cap.claim_daily_call("t", 9)
    assert await totals() == before


async def test_deleting_a_site_does_not_hand_its_spending_back(world):
    assert await daily_cap.claim_daily_call("t", 1)
    await world.delete_site()
    assert not await daily_cap.claim_daily_call("t", 1)


async def test_apollo_stays_under_the_outage_cap_across_a_restart(world, net, monkeypatch):
    monkeypatch.setattr(settings, "apollo_outage_daily_cap", 3)
    net.answers.update({PDL: (503, {}), APOLLO: APOLLO_HIT})
    for i in range(6):
        await world.person(f"p{i}", f"p{i}@corp{i}.example")
        await world.enrich(f"p{i}")
        await get_redis().flushdb()
    assert net.calls.count(APOLLO) == 3


async def test_the_job_change_check_counts_in_the_outage_cap(world, net, monkeypatch):
    monkeypatch.setattr(settings, "apollo_outage_daily_cap", 1)
    net.answers.update({PDL: (402, {}), APOLLO: APOLLO_HIT})
    await world.person()
    async with world.sessions() as db:
        visitor, _ = await world.load(db)
        for i in range(3):
            await jcd._fetch_fresh_profile(db, visitor, f"p{i}@corp.example")
    assert net.calls.count(APOLLO) == 1


# ── outages ──


async def test_an_outage_does_not_downgrade_somebody_already_enriched(world, net):
    net.answers[PDL] = (200, JANE_AT_PDL)
    await world.person()
    await world.enrich()
    assert await _status(world) == "enriched"
    await get_redis().flushdb()
    net.answers.update({PDL: (503, {}), APOLLO: (503, {})})
    await world.enrich()
    assert await _status(world) == "enriched"
    assert (await world.page())["job_title"] == "CEO"


# ── locks ──


async def test_a_refused_answer_releases_the_visitor(world, net, monkeypatch):
    net.answers[PDL] = (200, JANE_AT_PDL)
    await world.person()

    async def refused(db, **_kw):
        assert await ev.lock_visitor(db, SITE, VID)  # as the real one does
        return ev.Recorded("gone")

    async with world.sessions() as db:
        monkeypatch.setattr("apps.api.services.enricher.record", refused)
        assert await Enricher(db).enrich_tier1(*await world.load(db)) is None
        assert not await _locked(world)


async def test_a_job_change_about_somebody_else_releases_the_visitor(world):
    await world.person()
    async with world.sessions() as db:
        visitor, _ = await world.load(db)
        event = await jcd.record_job_change(
            db,
            site=await db.scalar(select(Site)),
            visitor=visitor,
            baseline=EnrichmentProfile(company_name="Acme"),
            fresh={"company_name": "Globex"},
            source="pdl",
            confidence=0.9,
            signal="work_email",
            email="somebody.else@corp.example",
        )
        assert event is None
        assert not await _locked(world)
        assert (await db.execute(select(JobChangeEvent))).first() is None


# ── answers that cannot be stored ──

_PERSON = {"full_name": "Jane", "job_title": "CEO", "job_company_name": "Acme"}


@pytest.mark.parametrize(
    "answer",
    [
        json.dumps({"data": {**_PERSON, "job_title": "C\x00EO", "headline": "a\x00b"}}),
        json.dumps({"data": {**_PERSON, "headline": "x\ud800"}}),
        '{"data": {"full_name": "Jane", "job_title": "CEO", "job_company_employee_count": 1e999}}',
        '{"data": {"full_name": "Jane", "job_title": "CEO", "job_company_employee_count": NaN}}',
        json.dumps({"data": {**_PERSON, "job_company_employee_count": 10**400}}),
    ],
    ids=["nul", "surrogate", "infinite", "nan", "huge"],
)
async def test_one_bad_value_does_not_lose_the_rest(world, net, answer):
    net.answers[PDL] = (200, answer)
    await world.person()
    assert await world.enrich()
    page = await world.page()
    assert page["job_title"] == "CEO"
    async with world.sessions() as db:
        fields = set((await db.execute(select(EnrichmentFieldValue.field))).scalars())
    assert "job_title" in fields and "company_headcount" not in fields


async def test_a_twitter_bio_that_cannot_be_stored_is_cleaned(world, net, monkeypatch):
    monkeypatch.setattr(settings, "twitterapi_io_api_key", "k")
    net.answers[PDL] = (200, JANE_AT_PDL)
    net.answers["api.twitterapi.io"] = (200, '{"data": {"description": "b\\u0000io \\ud83d"}}')
    await world.person()
    await world.enrich()
    assert (await world.page())["twitter_bio"] == "bio "
