"""Many enrichments at once must not take the database away from everybody else."""

import asyncio
import time

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from apps.api.config import settings
from apps.api.services import company_facts, daily_cap, usage_logger
from apps.api.services.enricher import Enricher
from tests.integration.enrichment_world import (  # noqa: F401  fixtures
    APOLLO,
    JANE_AT_PDL,
    PDL,
    net,
    world,
)

pytestmark = pytest.mark.integration

AT_ONCE = 20


@pytest.fixture
async def pool(monkeypatch, world):
    """The pool the app runs with, behind every session this path can open."""
    engine = create_async_engine(
        settings.database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=5,
    )
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    for module in (daily_cap, usage_logger):
        monkeypatch.setattr(module, "async_session", sessions)
    yield sessions
    await engine.dispose()


@pytest.mark.parametrize("path", ["outage", "company facts"])
async def test_unrelated_requests_stay_fast(world, net, monkeypatch, pool, path):
    if path == "outage":
        net.answers.update({PDL: (402, {}), APOLLO: (404, {})})
    else:
        monkeypatch.setattr(settings, "company_facts_lookup_enabled", True)
        without_facts = {
            k: v
            for k, v in JANE_AT_PDL["data"].items()
            if k not in ("job_company_employee_count", "headline")
        }

        async def facts(_host):
            await asyncio.sleep(0.5)
            return {"company_headcount": 40}

        monkeypatch.setattr(company_facts, "enrich_company_facts_by_domain", facts)
        net.answers[PDL] = lambda request: (200, {"data": without_facts})

    async def slow():
        await asyncio.sleep(0.5)

    net.during = {PDL: slow, APOLLO: slow}
    for i in range(AT_ONCE):
        await world.person(f"p{i}", f"p{i}@corp{i}.example", f"Person {i}")

    async def enrich(i):
        async with pool() as db:
            return await Enricher(db).enrich_tier1(*await world.load(db, f"p{i}"))

    waits: list[float] = []
    finished = asyncio.Event()

    async def visitor_of_another_page():
        while not finished.is_set():
            started = time.monotonic()
            async with pool() as db:
                await db.execute(text("SELECT 1"))
            waits.append(time.monotonic() - started)
            await asyncio.sleep(0.02)

    other = asyncio.create_task(visitor_of_another_page())
    started = time.monotonic()
    results = await asyncio.gather(*(enrich(i) for i in range(AT_ONCE)), return_exceptions=True)
    total = time.monotonic() - started
    finished.set()
    await other
    print(f"\npool {path}: total {total:.2f}s, slowest other request {max(waits):.3f}s")
    assert not [r for r in results if isinstance(r, Exception)]
    if path == "outage":
        assert net.calls.count(APOLLO) == AT_ONCE
    else:
        async with world.sessions() as db:
            assert AT_ONCE == await db.scalar(
                text("SELECT count(*) FROM enrichment_field_values WHERE field = 'company_headcount'")
            )
    assert max(waits) < 1
    assert total < 10


async def test_no_connection_is_held_while_waiting_for_a_provider(world, net, pool, monkeypatch):
    monkeypatch.setattr(settings, "twitterapi_io_api_key", "k")
    engine = pool.kw["bind"]
    held: dict[str, int] = {}
    for host in (PDL, APOLLO, "api.twitterapi.io"):

        async def look(host=host):
            held[host] = engine.pool.checkedout()

        net.during[host] = look
    net.answers.update(
        {
            PDL: (402, {}),
            APOLLO: (200, {"person": {"title": "CEO", "twitter_url": "twitter.com/jane"}}),
            "api.twitterapi.io": (200, {"data": {"description": "b", "followers": 1}}),
        }
    )
    await world.person()
    async with pool() as db:
        assert await Enricher(db).enrich_tier1(*await world.load(db))
    assert held == {PDL: 0, APOLLO: 0, "api.twitterapi.io": 0}
