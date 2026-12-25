"""The paid company lookup: when it runs, what it costs, whom it serves."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

import apps.api.main  # noqa: F401  registers ORM mappers
from apps.api.config import settings
from apps.api.services import company_facts as cf
from apps.api.services import daily_cap
from apps.api.services.enrichment_evidence import Recorded
from apps.api.services.identity_providers import pdl

VISITOR = SimpleNamespace(site_id="site_a", visitor_id="visitor-1")
ANSWER = {"employee_count": 120, "latest_funding_stage": "series_a"}


class FakeRedis:
    def __init__(self):
        self.data = {}
        self.ttl = {}

    async def get(self, key):
        return self.data.get(key)

    async def set(self, key, value, ex=None):
        self.data[key] = value
        self.ttl[key] = ex

    async def incr(self, key):
        self.data[key] = int(self.data.get(key, 0)) + 1
        return self.data[key]

    async def expire(self, key, ttl):
        return True


@pytest.fixture
def world(monkeypatch):
    w = SimpleNamespace(
        redis=FakeRedis(), status=200, body=ANSWER, calls=[], stored=[], existing={}, logged=[]
    )
    for name, value in {
        "enrichment_extended_fields_enabled": True,
        "company_facts_lookup_enabled": True,
        "company_facts_lookup_daily_cap": 5,
        "people_data_labs_api_key": "k",
        "mock_external_apis": False,
    }.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(cf, "get_redis", lambda: w.redis)
    monkeypatch.setattr(daily_cap, "get_redis", lambda: w.redis)

    async def existing(*a, **kw):
        return w.existing

    async def record(db, **kw):
        w.stored.append(kw)
        return Recorded("recorded")

    async def log(**kw):
        w.logged.append(kw)

    monkeypatch.setattr(cf, "load_evidence", existing)
    monkeypatch.setattr(cf, "record", record)
    monkeypatch.setattr(cf, "log_api_call", log)

    def handler(request):
        w.calls.append(dict(request.url.params))
        if isinstance(w.body, Exception):
            raise w.body
        if isinstance(w.body, str):
            return httpx.Response(w.status, text=w.body)
        return httpx.Response(w.status, json=w.body)

    client = httpx.AsyncClient
    monkeypatch.setattr(
        pdl.httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(handler))
    )

    async def run(domain="acme.example", scope="owner-1"):
        await cf.add_company_facts(
            AsyncMock(), VISITOR, email="p@acme.example", domain=domain, cache_scope=scope
        )

    w.run = run
    return w


async def test_facts_are_stored_with_their_source_and_date(world):
    await world.run("https://www.Acme.example/about")
    assert world.calls == [{"website": "acme.example", "pretty": "false"}]
    (stored,) = world.stored
    assert stored["source"] == "pdl"
    assert stored["values"] == {"company_headcount": 120, "company_funding_stage": "series_a"}
    assert stored["fetched_at"].tzinfo
    assert world.logged[0]["provider"] == "pdl_company" and world.logged[0]["success"]


@pytest.mark.parametrize(
    "flag", ["company_facts_lookup_enabled", "enrichment_extended_fields_enabled"]
)
async def test_off_means_no_request(world, monkeypatch, flag):
    monkeypatch.setattr(settings, flag, False)
    await world.run()
    assert world.calls == [] and world.stored == []


@pytest.mark.parametrize("domain", [None, "", "gmail.com", "https://www.gmail.com/", "http://[x"])
async def test_no_work_domain_means_no_request(world, domain):
    await world.run(domain)
    assert world.calls == []


async def test_known_facts_are_not_bought_again(world):
    world.existing = {"company_headcount": {"status": "recorded"}}
    await world.run()
    assert world.calls == []


async def test_second_visitor_of_one_owner_is_free(world):
    await world.run()
    await world.run()
    assert len(world.calls) == 1 and len(world.stored) == 2
    assert world.stored[0]["fetched_at"] == world.stored[1]["fetched_at"]
    (key,) = [k for k in world.redis.data if "company_facts:" in k and "daily_cap" not in k]
    assert world.redis.ttl[key] == 30 * 86400


async def test_another_owner_pays_for_its_own(world):
    await world.run(scope="owner-1")
    await world.run(scope="owner-2")
    assert len(world.calls) == 2


async def test_unknown_company_is_remembered(world):
    world.status, world.body = 404, {}
    await world.run()
    await world.run()
    assert len(world.calls) == 1 and world.stored == []
    assert world.logged[0]["success"] is False


async def test_spending_stops_at_the_cap(world, monkeypatch):
    monkeypatch.setattr(settings, "company_facts_lookup_daily_cap", 2)
    for i in range(4):
        await world.run(f"acme{i}.example")
    assert len(world.calls) == 2


async def test_no_redis_means_no_spending(world, monkeypatch):
    def down():
        raise ConnectionError

    monkeypatch.setattr(cf, "get_redis", down)
    monkeypatch.setattr(daily_cap, "get_redis", down)
    await world.run()
    assert world.calls == []


@pytest.mark.parametrize(
    "status,body",
    [
        (402, {}),
        (500, {}),
        (200, "not json"),
        (200, ["a list"]),
        (200, httpx.ConnectTimeout("slow")),
    ],
)
async def test_failure_is_not_remembered_as_unknown(world, status, body):
    world.status, world.body = status, body
    await world.run()
    assert world.stored == []
    world.status, world.body = 200, ANSWER
    await world.run()
    assert len(world.stored) == 1


async def test_unmapped_answer_logs_key_names_only(world, monkeypatch):
    seen = []
    monkeypatch.setattr(pdl.logger, "warning", lambda event, **kw: seen.append((event, kw)))
    world.body = {"employee_count": True, "ceo": "Jane Secret"}
    await world.run()
    assert world.stored == []
    assert seen == [
        ("pdl_company_facts_unmapped_response", {"response_keys": ["ceo", "employee_count"]})
    ]


async def test_mock_mode_needs_no_key_and_no_request(world, monkeypatch):
    monkeypatch.setattr(settings, "mock_external_apis", True)
    monkeypatch.setattr(settings, "people_data_labs_api_key", "")
    await world.run()
    assert world.calls == [] and world.logged == []
    assert len(world.stored[0]["values"]) == 6
    assert json.loads(next(v for k, v in world.redis.data.items() if "cap" not in k))


async def test_paid_route_answer_keeps_its_shape(world):
    world.body = {"name": "Acme", "employee_count": 120, "location": {"country": "france"}}
    assert await pdl.enrich_company_by_domain("acme.example") == {
        "domain": "acme.example",
        "name": "Acme",
        "industry": None,
        "size": None,
        "employee_count": 120,
        "founded": None,
        "country": "france",
        "locality": None,
        "linkedin_url": None,
        "twitter_url": None,
    }
