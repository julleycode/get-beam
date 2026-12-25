"""One provider being down must not end enrichment or mark a person as failed.

Runs without a database, so nothing here proves that evidence is stored:
see tests/integration/test_enrichment_evidence_flow.py for that.
"""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import httpx
import pytest

import apps.api.main  # noqa: F401  registers ORM mappers
from apps.api.config import settings
from apps.api.services import daily_cap
from apps.api.services import enricher as mod
from apps.api.services.enricher import Enricher, _domain_enrichment

WORK = "pat@example-corp.com"
PERSONAL = "pat@gmail.com"
OWNER = UUID("00000000-0000-0000-0000-0000000000aa")

PDL_HIT = {"data": {"job_title": "VP Sales", "job_company_name": "Example Corp"}, "likelihood": 8}
APOLLO_HIT = {"person": {"title": "Founder", "organization": {"name": "Example Corp"}}}


class FakeRedis:
    def __init__(self):
        self.data: dict[str, str] = {}

    async def get(self, key):
        return self.data.get(key)

    async def set(self, key, value, ex=None):
        self.data[key] = value

    async def incr(self, key):
        self.data[key] = str(int(self.data.get(key, 0)) + 1)
        return int(self.data[key])

    async def expire(self, key, ttl):
        return True


class BrokenRedis:
    def __getattr__(self, name):
        raise ConnectionError("redis is down")


class Provider:
    """Stands in for httpx: answers per host and counts what was sent."""

    def __init__(self, pdl=None, apollo=None):
        self.answers = {"api.peopledatalabs.com": pdl, "api.apollo.io": apollo}
        self.calls: list[str] = []

    def count(self, host):
        return sum(1 for c in self.calls if host in c)

    def __call__(self, *a, **k):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def _answer(self, method, url):
        self.calls.append(url)
        answer = self.answers[httpx.URL(url).host]
        if isinstance(answer, Exception):
            raise answer
        status, body = answer
        return httpx.Response(status, json=body, request=httpx.Request(method, url))

    async def get(self, url, **k):
        return await self._answer("GET", url)

    async def post(self, url, **k):
        return await self._answer("POST", url)


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    for name, value in {
        "people_data_labs_api_key": "k",
        "apollo_api_key": "k",
        "apollo_enabled": True,
        "mock_external_apis": False,
        "skip_enrich_known": False,
        "apollo_outage_daily_cap": 25,
    }.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr("asyncio.sleep", AsyncMock())  # retry backoff


@pytest.fixture
def redis(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(mod, "get_redis", lambda: fake)
    monkeypatch.setattr(daily_cap, "get_redis", lambda: fake)
    return fake


def _visitor(site_id="site_a"):
    return SimpleNamespace(
        visitor_id="visitor-1", site_id=site_id, enrichment_status="pending", intent_score=0
    )


def _enricher(owner=OWNER) -> Enricher:
    db = AsyncMock()
    db.execute.return_value = MagicMock(scalar_one_or_none=MagicMock(return_value=owner))
    e = Enricher(db)
    e._log_enrich = AsyncMock()
    e._enrich_twitter = AsyncMock(return_value={})
    e._upsert_profile = AsyncMock(
        return_value=MagicMock(
            twitter_handle=None, github_url=None, social_context=None, avatar_url="set"
        )
    )
    e._profile_completeness = MagicMock(return_value=0.5)
    return e


async def _run(monkeypatch, *, pdl=(404, {}), apollo=(200, {}), email=WORK, enricher=None):
    provider = Provider(pdl, apollo)
    monkeypatch.setattr(mod.httpx, "AsyncClient", provider)
    e = enricher or _enricher()
    visitor = _visitor()
    profile = await e.enrich_tier1(visitor, SimpleNamespace(email=email, full_name=None))
    return SimpleNamespace(e=e, visitor=visitor, profile=profile, provider=provider)


def _saved(run) -> dict:
    return run.e._upsert_profile.await_args.args[1]


# ── the next provider still runs ──


@pytest.mark.parametrize("status", [400, 401, 402, 403, 429, 500, 503])
async def test_apollo_runs_when_pdl_answers_with_an_error(monkeypatch, redis, status):
    run = await _run(monkeypatch, pdl=(status, {}), apollo=(200, APOLLO_HIT))
    assert _saved(run)["job_title"] == "Founder"
    assert run.visitor.enrichment_status == "enriched"


@pytest.mark.parametrize("error", [httpx.ReadTimeout("t"), httpx.ConnectError("c"), httpx.ReadError("r")])
async def test_apollo_runs_when_pdl_cannot_be_reached(monkeypatch, redis, error):
    run = await _run(monkeypatch, pdl=error, apollo=(200, APOLLO_HIT))
    assert _saved(run)["job_title"] == "Founder"


async def test_apollo_runs_without_a_pdl_key(monkeypatch, redis):
    monkeypatch.setattr(settings, "people_data_labs_api_key", "")
    run = await _run(monkeypatch, apollo=(200, APOLLO_HIT))
    assert _saved(run)["job_title"] == "Founder"
    assert run.provider.count("peopledatalabs") == 0


@pytest.mark.parametrize("body", ["not json", [], {"unexpected": 1}, {"data": True}])
async def test_a_pdl_answer_we_cannot_read_is_not_a_miss(monkeypatch, redis, body):
    run = await _run(monkeypatch, pdl=(200, body), apollo=(200, APOLLO_HIT))
    assert _saved(run)["job_title"] == "Founder"
    assert not [k for k in redis.data if k.startswith("enrich:pdl")]


# ── when a visitor may be marked failed ──


async def test_two_conclusive_misses_and_no_domain_is_failed(monkeypatch, redis):
    run = await _run(monkeypatch, email=PERSONAL)
    assert run.profile is None
    assert run.visitor.enrichment_status == "failed"


async def test_a_pdl_only_install_still_reaches_failed(monkeypatch, redis):
    monkeypatch.setattr(settings, "apollo_api_key", "")
    run = await _run(monkeypatch, email=PERSONAL)
    assert run.visitor.enrichment_status == "failed"
    assert run.provider.count("apollo") == 0


@pytest.mark.parametrize(
    "pdl,apollo",
    [((402, {}), (200, {})), ((404, {}), (401, {})), ((404, {}), (200, {"person": {"id": "x"}})),
     ((500, {}), httpx.ReadTimeout("t"))],
)
async def test_an_outage_never_marks_a_person_failed(monkeypatch, redis, pdl, apollo):
    run = await _run(monkeypatch, pdl=pdl, apollo=apollo, email=PERSONAL)
    assert run.profile is None
    assert run.visitor.enrichment_status == "pending"


async def test_no_people_provider_at_all_leaves_the_status_alone(monkeypatch, redis):
    monkeypatch.setattr(settings, "people_data_labs_api_key", "")
    monkeypatch.setattr(settings, "apollo_api_key", "")
    run = await _run(monkeypatch, email=PERSONAL)
    assert run.visitor.enrichment_status == "pending"
    assert run.provider.calls == []


async def test_no_people_provider_still_gives_the_company_from_the_domain(monkeypatch, redis):
    monkeypatch.setattr(settings, "people_data_labs_api_key", "")
    monkeypatch.setattr(settings, "apollo_api_key", "")
    run = await _run(monkeypatch)
    assert _saved(run)["company_name"] == "Example Corp"


async def test_domain_only_during_an_outage_is_partial(monkeypatch, redis):
    run = await _run(monkeypatch, pdl=(402, {}), apollo=(500, {}))
    assert _saved(run)["company_name"] == "Example Corp"
    assert run.visitor.enrichment_status == "partial"


# ── the outage spending cap ──


def _cap_used(redis) -> int:
    return sum(int(v) for k, v in redis.data.items() if "outage" in k)


async def test_an_ordinary_pdl_miss_uses_no_outage_budget(monkeypatch, redis):
    await _run(monkeypatch, apollo=(200, APOLLO_HIT))
    assert _cap_used(redis) == 0


@pytest.mark.parametrize("cap,calls", [(0, 0), (2, 2)])
async def test_outage_spending_stops_at_the_cap(monkeypatch, redis, cap, calls):
    monkeypatch.setattr(settings, "apollo_outage_daily_cap", cap)
    total = 0
    for i in range(4):
        run = await _run(
            monkeypatch, pdl=(402, {}), apollo=(200, APOLLO_HIT), email=f"p{i}@gmail.com"
        )
        total += run.provider.count("apollo")
    assert total == calls
    assert run.visitor.enrichment_status == "pending"


async def test_a_cached_apollo_answer_uses_no_outage_budget(monkeypatch, redis):
    await _run(monkeypatch, apollo=(200, APOLLO_HIT))
    redis.data = {k: v for k, v in redis.data.items() if "apollo" in k}  # PDL not cached
    run = await _run(monkeypatch, pdl=(402, {}), apollo=(200, APOLLO_HIT))
    assert _saved(run)["job_title"] == "Founder"
    assert run.provider.count("apollo") == 0
    assert _cap_used(redis) == 0


async def test_no_paid_call_during_an_outage_when_redis_is_down(monkeypatch):
    monkeypatch.setattr(mod, "get_redis", lambda: BrokenRedis())
    run = await _run(monkeypatch, pdl=(402, {}), apollo=(200, APOLLO_HIT))
    assert run.provider.count("apollo") == 0
    assert run.visitor.enrichment_status == "partial"  # the domain still helped


async def test_job_change_check_still_gets_none_from_a_failing_apollo(monkeypatch, redis):
    monkeypatch.setattr(mod.httpx, "AsyncClient", Provider(apollo=(401, {})))
    assert await _enricher()._enrich_apollo(WORK, visitor=_visitor()) is None


# ── cache scope ──


async def test_provider_records_are_cached_per_owner(monkeypatch, redis):
    provider = Provider(pdl=(200, PDL_HIT))
    monkeypatch.setattr(mod.httpx, "AsyncClient", provider)
    await _enricher()._enrich_pdl(WORK, visitor=_visitor("site_a"))
    await _enricher()._enrich_pdl(WORK, visitor=_visitor("site_b"))
    assert len(provider.calls) == 1, "two sites of one owner share the record"
    await _enricher(UUID(int=7))._enrich_pdl(WORK, visitor=_visitor("site_c"))
    assert len(provider.calls) == 2, "another owner needs its own"
    (first, second) = [k for k in redis.data if k.startswith("enrich:pdl:")]
    assert first.split(":")[2] == str(OWNER) and second.split(":")[2] == str(UUID(int=7))
    assert WORK not in " ".join(redis.data)


async def test_a_site_without_an_owner_gets_its_own_scope(redis):
    assert await _enricher(None).cache_scope(_visitor("site_z")) == "site:site_z"


async def test_the_demo_uses_its_own_scope_without_a_database(monkeypatch, redis):
    monkeypatch.setattr(mod.httpx, "AsyncClient", Provider(pdl=(200, PDL_HIT)))
    await Enricher(None, cache_scope="demo")._enrich_pdl(WORK)
    assert [k.split(":")[2] for k in redis.data] == ["demo"]


async def test_the_cached_record_says_when_it_was_fetched(monkeypatch, redis):
    monkeypatch.setattr(mod.httpx, "AsyncClient", Provider(pdl=(200, PDL_HIT)))
    data = await _enricher()._enrich_pdl(WORK, visitor=_visitor())
    assert data["_likelihood"] == 8 and data["_fetched_at"]
    assert json.loads(next(iter(redis.data.values()))) == data


# ── mock mode ──


async def test_mock_mode_calls_no_provider_and_names_a_company_per_domain(monkeypatch, redis):
    monkeypatch.setattr(settings, "mock_external_apis", True)
    provider = Provider()
    monkeypatch.setattr(mod.httpx, "AsyncClient", provider)
    e = _enricher()
    one = await e._enrich_pdl("a@one.example", visitor=_visitor())
    two = await e._enrich_pdl("a@two.example", visitor=_visitor())
    assert one["company_name"] != two["company_name"]
    assert (await e._enrich_pdl(PERSONAL, visitor=_visitor()))["company_name"] is None
    monkeypatch.setattr(settings, "people_data_labs_api_key", "")
    assert await e._enrich_pdl("a@three.example", visitor=_visitor()) is None
    assert provider.calls == []


# ── small fixes on the same path ──


@pytest.mark.parametrize(
    "email,domain",
    [("a@wix.com", "wix.com"), ("a@www.wix.com", "wix.com"), ("a@walmart.com", "walmart.com")],
)
def test_domain_names_keep_their_leading_letters(email, domain):
    assert _domain_enrichment(email)["company_domain"] == domain


async def test_logs_hold_no_part_of_the_address(monkeypatch, redis, capsys):
    for pdl, apollo in [((404, {}), (404, {})), ((404, {}), (200, {})),
                        ((404, {}), (200, APOLLO_HIT)), (httpx.ReadTimeout(WORK), (500, {}))]:
        redis.data.clear()
        await _run(monkeypatch, pdl=pdl, apollo=apollo)
    out = capsys.readouterr()
    assert "email_prefix" not in out.out + out.err and WORK[:5] not in out.out + out.err
