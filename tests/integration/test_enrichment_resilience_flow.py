"""Outages, spending caps and answers Postgres cannot store."""

import asyncio
import json

import pytest
from sqlalchemy import select, text

from apps.api.config import settings
from apps.api.models.api_usage import ApiUsageLog
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.enrichment_evidence import EnrichmentFieldValue
from apps.api.models.job_change_event import JobChangeEvent
from apps.api.models.site import Site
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


async def test_yesterdays_claims_and_ordinary_calls_do_not_count(world):
    async with world.sessions() as db:
        db.add(ApiUsageLog(provider="pdl", category="enrichment", operation="t", success=True))
        await db.commit()
    assert await daily_cap.claim_daily_call("t", 1)
    async with world.sessions() as db:
        await db.execute(
            text("UPDATE api_usage_logs SET created_at = created_at - interval '1 day'")
        )
        await db.commit()
    assert await daily_cap.claim_daily_call("t", 1)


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
