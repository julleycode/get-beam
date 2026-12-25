"""Many enrichments at once must not take the database away from everybody else."""

import asyncio
import time
from collections import Counter
from contextvars import ContextVar

import pytest
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import Pool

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
# Which enrichment is running. Tasks it starts inherit it.
ENRICHMENT: ContextVar[int | None] = ContextVar("enrichment", default=None)


class Connections:
    """Which enrichment holds which database connection, on any engine."""

    def __init__(self):
        self.holder: dict[int, int] = {}
        self.taken: Counter[int] = Counter()
        self.asked_while_holding: list[int] = []
        self.held_during_a_call: list[tuple[int, str]] = []
        self.calls: Counter[str] = Counter()

    def held(self) -> int:
        return list(self.holder.values()).count(ENRICHMENT.get())

    def asks(self):
        # Counted when asked for, not when received: once everybody holds one and
        # waits for a second, nobody receives it.
        if ENRICHMENT.get() is not None and self.held():
            self.asked_while_holding.append(ENRICHMENT.get())

    def checkout(self, _connection, record, _proxy):
        if ENRICHMENT.get() is not None:
            self.holder[id(record)] = ENRICHMENT.get()
            self.taken[ENRICHMENT.get()] += 1

    def checkin(self, _connection, record):
        self.holder.pop(id(record), None)

    async def call(self, provider: str):
        """A provider that takes a while to answer."""
        assert ENRICHMENT.get() is not None
        self.calls[provider] += 1
        for pause in (0.5, 0):
            if self.held():
                self.held_during_a_call.append((ENRICHMENT.get(), provider))
            await asyncio.sleep(pause)


@pytest.fixture
def connections(monkeypatch):
    seen = Connections()
    connect = Pool.connect

    def asked(pool):
        seen.asks()
        return connect(pool)

    monkeypatch.setattr(Pool, "connect", asked)
    event.listen(Pool, "checkout", seen.checkout)
    event.listen(Pool, "checkin", seen.checkin)
    yield seen
    event.remove(Pool, "checkout", seen.checkout)
    event.remove(Pool, "checkin", seen.checkin)


@pytest.fixture
async def pool(monkeypatch, world):
    """The pool the app runs with, behind every session this path can open."""
    engine = create_async_engine(
        settings.database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    for module in (daily_cap, usage_logger):
        monkeypatch.setattr(module, "async_session", sessions)
    yield sessions
    await engine.dispose()


@pytest.mark.parametrize("path", ["outage", "company facts"])
async def test_unrelated_requests_stay_fast(world, net, monkeypatch, pool, connections, path):
    """An enrichment never holds a connection while it waits for another one or for a
    provider. Either would stop everybody else for up to the 30s pool timeout."""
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
            await connections.call("company facts")
            return {"company_headcount": 40}

        monkeypatch.setattr(company_facts, "enrich_company_facts_by_domain", facts)

        def person(request):
            # A company each: facts about a shared one are cached and not asked for again.
            company = request.url.params["email"].rsplit("@", 1)[1]
            return 200, {"data": without_facts | {"job_company_website": company}}

        net.answers[PDL] = person

    net.during = {host: lambda host=host: connections.call(host) for host in (PDL, APOLLO)}
    for i in range(AT_ONCE):
        await world.person(f"p{i}", f"p{i}@corp{i}.example", f"Person {i}")

    async def enrich(i):
        ENRICHMENT.set(i)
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
    results = await asyncio.gather(*(enrich(i) for i in range(AT_ONCE)), return_exceptions=True)
    finished.set()
    [stopped] = await asyncio.gather(other, return_exceptions=True)
    assert connections.asked_while_holding == []
    assert connections.held_during_a_call == []
    assert not [r for r in results if isinstance(r, Exception)]
    # Every enrichment and every call was watched.
    assert len(connections.taken) == AT_ONCE
    asked = {PDL, APOLLO} if path == "outage" else {PDL, "company facts"}
    assert connections.calls == {provider: AT_ONCE for provider in asked}
    if path == "outage":
        assert net.calls.count(APOLLO) == AT_ONCE
    else:
        async with world.sessions() as db:
            assert AT_ONCE == await db.scalar(
                text("SELECT count(*) FROM enrichment_field_values WHERE field = 'company_headcount'")
            )
    # Only a sanity bound, far from the 30s timeout: machines differ in speed.
    assert stopped is None
    assert max(waits) < 10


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
