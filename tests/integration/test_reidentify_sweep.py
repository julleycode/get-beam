"""Automatic re-identify, flag ON, against real Postgres and Redis.

Only the provider HTTP calls and Tier-1 enrichment are stubbed. The stubs read the
IP the way the real provider mixins do, so ``asked`` is what would have been paid
for.
"""

import asyncio
import uuid
from datetime import datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from structlog.testing import capture_logs

from apps.api.config import settings
from apps.api.models.company_graph import CompanyGraphNode
from apps.api.models.event import Event
from apps.api.models.site import Site
from apps.api.models.suppression import SuppressionEntry
from apps.api.models.user import User
from apps.api.models.visitor import IdentifiedVisitor, ResolutionLog, Visitor
from apps.api.models.visitor_email import VisitorEmail
from apps.api.services import reidentify_sweep_runner as sweep
from apps.api.services.identity_providers.base import ProviderUnavailableError, query_ip
from apps.api.services.identity_resolver import (
    REDIS_RESOLUTION_PREFIX,
    RESOLUTION_DEFER_BACKOFF,
    IdentityResolver,
)
from apps.api.services.known_hash import email_hash
from apps.api.services.redis_client import get_redis
from apps.api.services.resolution_claim import visitor_claim

pytestmark = pytest.mark.integration

OLD_IP = "108.177.100.10"
MATCH = {"email": "ada@acme.example", "full_name": "Ada Example"}


def _now() -> datetime:
    return datetime.utcnow()


class Providers:
    """One person-graph provider and one IP-to-company provider."""

    def __init__(self):
        self.asked: list[str] = []  # person tier, one entry per dispatch
        self.company_asked: list[str] = []
        self.person_down = False
        self.company_down = False
        self.crash = False
        self.person: dict | None = None
        self.domain: str | None = None
        self.delay = 0.0
        self.enriched = 0


@pytest.fixture(autouse=True)
def providers(monkeypatch):
    state = Providers()

    async def _person(self, visitor):
        state.asked.append(query_ip(self, visitor))
        await asyncio.sleep(state.delay)
        if state.person_down:
            raise ProviderUnavailableError("HTTP 403")
        return state.person

    async def _company(self, visitor):
        state.company_asked.append(query_ip(self, visitor))
        if state.crash:
            raise RuntimeError("boom")
        if state.company_down:
            raise ProviderUnavailableError("HTTP 403")
        return state.domain

    async def _enrich(self, visitor, identified):
        state.enriched += 1

    monkeypatch.setattr(IdentityResolver, "_call_rb2b_api", _person)
    monkeypatch.setattr(IdentityResolver, "_call_pdl_ip_enrich", _company)
    monkeypatch.setattr("apps.api.services.enricher.Enricher.enrich_tier1", _enrich)
    for name, value in {
        "auto_reidentify_enabled": True,
        "first_win_boost_count": 0,
        "leadpipe_enabled": False,
        "capturify_enabled": False,
        "rb2b_enabled": True,
        "rb2b_api_key": "k",
        "pdl_ip_enabled": True,
        "people_data_labs_api_key": "k",
        "ipinfo_enabled": False,
        "ipinfo_token": "",
        "hunter_api_key": "",
        "apollo_api_key": "",
    }.items():
        monkeypatch.setattr(settings, name, value)
    return state


@pytest_asyncio.fixture(autouse=True)
async def _clean_ip_cache():
    """The IP cache outlives a test run; these tests reuse fixed addresses."""
    redis = get_redis()
    keys = [k async for k in redis.scan_iter("*108.177.*")]
    if keys:
        await redis.delete(*keys)


async def _site(db, *, plan: str = "max", **kw) -> Site:
    user = User(email=f"re-{uuid.uuid4().hex[:10]}@test.com", full_name="Owner", plan=plan)
    db.add(user)
    await db.flush()
    site = Site(
        site_id=f"re_{uuid.uuid4().hex[:10]}",
        user_id=user.id,
        name="Re",
        url="https://re.example.com",
        **kw,
    )
    db.add(site)
    await db.commit()
    return site


def _event(site_id: str, visitor_id: str, ip: str, at: datetime, **kw) -> Event:
    return Event(
        site_id=site_id,
        visitor_id=visitor_id,
        event_type="pageview",
        url="https://re.example.com/",
        ip_address=ip,
        created_at=at,
        **kw,
    )


async def _visitor(
    db, site: Site, ips: list[str], *, looked_up_days_ago: float | None = 10, **kw
) -> Visitor:
    """An unresolved visitor whose first lookup used OLD_IP, then seen on ``ips``."""
    vid = f"visitor-{uuid.uuid4().hex[:12]}"
    row = Visitor(
        **{
            "site_id": site.site_id,
            "visitor_id": vid,
            "identity_status": "unresolvable",
            "ip_address": ips[-1] if ips else OLD_IP,
            "intent_score": 80,
            "total_pageviews": 3,
            "first_seen": _now() - timedelta(days=30),
            "last_seen": _now() - timedelta(hours=1),
            **kw,
        }
    )
    db.add(row)
    if looked_up_days_ago is not None:
        looked_up = _now() - timedelta(days=looked_up_days_ago)
        db.add(_event(site.site_id, vid, OLD_IP, looked_up - timedelta(minutes=5)))
        db.add(
            ResolutionLog(
                site_id=site.site_id,
                visitor_id=vid,
                provider="rb2b",
                success=False,
                cost_usd=0.0,
                created_at=looked_up,
            )
        )
    for n, ip in enumerate(ips):
        db.add(_event(site.site_id, vid, ip, _now() - timedelta(hours=len(ips) - n)))
    await db.commit()
    return row


async def _due(db, row: Visitor) -> None:
    """Let a cadence pass, for the ledger and for the outage watermark."""
    past = _now() - timedelta(seconds=1)
    await db.execute(
        update(Visitor)
        .where(Visitor.id == row.id)
        .values(auto_reidentify_next_at=past, resolution_deferred_until=past)
    )
    await db.commit()


async def _ledger(db, row: Visitor):
    result = await db.execute(
        select(
            Visitor.auto_reidentify_count,
            Visitor.auto_reidentify_skip_count,
            Visitor.auto_reidentify_tried_ips,
            Visitor.auto_reidentify_next_at,
            Visitor.identity_status,
        ).where(Visitor.id == row.id)
    )
    return result.one()


def _ips(n: int) -> list[str]:
    return [f"108.177.101.{i}" for i in range(1, n + 1)]


# ── Cap, cadence, distinct IPs ──


async def test_four_lifetime_attempts_one_per_week_each_on_a_new_ip(test_db, providers):
    site = await _site(test_db)
    row = await _visitor(test_db, site, _ips(6))
    before = (row.ip_address, row.last_seen)

    for expected in (1, 2, 3):
        await sweep.run_reidentify_for_site(test_db, site)
        assert len(providers.asked) == expected
        # Not due again until the cadence has passed.
        await sweep.run_reidentify_for_site(test_db, site)
        assert len(providers.asked) == expected
        ledger = await _ledger(test_db, row)
        assert ledger.auto_reidentify_count == expected + 1  # first identify is #1
        wait = ledger.auto_reidentify_next_at - _now()
        assert timedelta(days=6, hours=23) < wait <= timedelta(days=7)
        await _due(test_db, row)

    for _ in range(3):
        await sweep.run_reidentify_for_site(test_db, site)
        await _due(test_db, row)

    assert len(providers.asked) == len(set(providers.asked)) == 3
    assert OLD_IP not in providers.asked
    assert providers.company_asked == providers.asked
    current = (
        await test_db.execute(
            select(Visitor.ip_address, Visitor.last_seen).where(Visitor.id == row.id)
        )
    ).one()
    assert tuple(current) == before


async def test_a_recent_first_lookup_holds_the_sweep_for_a_week(test_db, providers):
    site = await _site(test_db)
    row = await _visitor(test_db, site, _ips(1), looked_up_days_ago=2)

    await sweep.run_reidentify_for_site(test_db, site)

    assert providers.asked == []
    ledger = await _ledger(test_db, row)
    assert ledger.auto_reidentify_count == 1
    assert ledger.auto_reidentify_tried_ips == [OLD_IP]
    assert timedelta(days=4) < ledger.auto_reidentify_next_at - _now() < timedelta(days=5)


async def test_the_first_identify_opens_the_ledger(test_db, providers):
    site = await _site(test_db)
    row = await _visitor(
        test_db, site, _ips(2), looked_up_days_ago=None, identity_status="anonymous"
    )

    await IdentityResolver(test_db).resolve(row)

    ledger = await _ledger(test_db, row)
    assert ledger.identity_status == "unresolvable"
    assert ledger.auto_reidentify_count == 1
    assert ledger.auto_reidentify_tried_ips == [_ips(2)[-1]]
    await sweep.run_reidentify_for_site(test_db, site)
    assert len(providers.asked) == 1
    await _due(test_db, row)
    await sweep.run_reidentify_for_site(test_db, site)
    assert providers.asked == [_ips(2)[-1], _ips(2)[0]]


async def test_no_new_ip_costs_nothing_and_retires_until_the_visitor_returns(
    test_db, providers
):
    site = await _site(test_db)
    row = await _visitor(test_db, site, [])
    for _ in range(sweep.MAX_IDLE_SKIPS + 3):
        await sweep.run_reidentify_for_site(test_db, site)
        await _due(test_db, row)
        await test_db.execute(
            update(Visitor)
            .where(Visitor.id == row.id)
            .values(last_seen=_now() - timedelta(days=9))
        )
        await test_db.commit()
    ledger = await _ledger(test_db, row)
    assert ledger.auto_reidentify_skip_count == sweep.MAX_IDLE_SKIPS
    assert ledger.auto_reidentify_count == 1
    assert providers.asked == []

    # Back on a new network.
    test_db.add(_event(site.site_id, row.visitor_id, _ips(1)[0], _now()))
    await test_db.execute(
        update(Visitor).where(Visitor.id == row.id).values(last_seen=_now())
    )
    await test_db.commit()
    await sweep.run_reidentify_for_site(test_db, site)
    assert providers.asked == _ips(1)


# ── F4: negative results ──


async def test_an_ip_this_site_already_paid_for_is_not_paid_for_again(test_db, providers):
    site = await _site(test_db)
    shared, own = "108.177.102.1", "108.177.102.2"
    first = await _visitor(test_db, site, [shared], intent_score=90)
    second = await _visitor(test_db, site, [own, shared], intent_score=50)
    # On evidence alone the second visitor would also pick the shared IP.
    test_db.add(_event(site.site_id, second.visitor_id, shared, _now() - timedelta(days=1)))
    await test_db.commit()

    await sweep.run_reidentify_for_site(test_db, site)
    assert providers.asked == [shared, own]

    # And across ticks, read back from the database.
    third = await _visitor(test_db, site, [shared])
    await sweep.run_reidentify_for_site(test_db, site)
    assert providers.asked == [shared, own]
    assert (await _ledger(test_db, third)).auto_reidentify_skip_count == 1
    assert (await _ledger(test_db, first)).auto_reidentify_count == 2


async def test_pre_ledger_failures_count_as_paid(test_db, providers):
    """OLD_IP was only ever looked up for another visitor, before the ledger."""
    site = await _site(test_db)
    await _visitor(test_db, site, [], looked_up_days_ago=3)
    row = await _visitor(test_db, site, [OLD_IP], looked_up_days_ago=None)

    await sweep.run_reidentify_for_site(test_db, site)

    assert providers.asked == []
    assert (await _ledger(test_db, row)).auto_reidentify_skip_count == 1


async def test_another_sites_negative_does_not_suppress_the_lookup(test_db, providers):
    ip = "108.177.103.1"
    other = await _site(test_db)
    await _visitor(test_db, other, [ip])
    await sweep.run_reidentify_for_site(test_db, other)
    # The shared cache now says "nothing here", on the other site's behalf.
    assert await get_redis().get(f"{REDIS_RESOLUTION_PREFIX}{ip}") == "__none__"
    assert providers.company_asked == [ip]

    site = await _site(test_db)
    await _visitor(test_db, site, [ip])
    await sweep.run_reidentify_for_site(test_db, site)

    assert providers.asked == [ip, ip]
    assert providers.company_asked == [ip, ip]


# ── Spend gates ──


async def test_the_sweep_leaves_thirty_percent_of_the_daily_budget(test_db, providers):
    site = await _site(test_db, daily_resolution_budget=10)
    for _ in range(6):  # 6 of 10 used today; the sweep may go to 7
        test_db.add(
            ResolutionLog(
                site_id=site.site_id,
                visitor_id=uuid.uuid4().hex,
                provider="rb2b",
                success=False,
                cost_usd=0.0,
            )
        )
    first = await _visitor(test_db, site, ["108.177.104.1"], intent_score=90)
    second = await _visitor(test_db, site, ["108.177.104.2"], intent_score=50)

    counters = await sweep.run_reidentify_for_site(test_db, site)

    assert providers.asked == ["108.177.104.1"]
    assert counters["stopped_budget"] == 1
    assert (await _ledger(test_db, first)).auto_reidentify_count == 2
    assert tuple(await _ledger(test_db, second)) == (0, 0, None, None, "unresolvable")

    # The reserve is still there for a first-time identify.
    fresh = await _visitor(
        test_db, site, ["108.177.104.3"], looked_up_days_ago=None, identity_status="anonymous"
    )
    await IdentityResolver(test_db).resolve(fresh)
    assert providers.asked[-1] == "108.177.104.3"


async def test_the_monthly_plan_limit_stops_the_sweep(test_db, providers):
    site = await _site(test_db, plan="free")
    await test_db.execute(
        update(User).where(User.id == site.user_id).values(monthly_identified_count=10)
    )
    await test_db.commit()
    row = await _visitor(test_db, site, _ips(1))

    counters = await sweep.run_reidentify_for_site(test_db, site)

    assert counters["stopped_plan_limit"] == 1
    assert providers.asked == []
    assert tuple(await _ledger(test_db, row)) == (0, 0, None, None, "unresolvable")


async def test_a_match_is_charged_once_to_the_site_owner(test_db, providers):
    providers.person = MATCH
    site = await _site(test_db)
    row = await _visitor(test_db, site, _ips(1))

    await sweep.run_reidentify_for_site(test_db, site)
    await sweep.run_reidentify_for_site(test_db, site)

    assert providers.asked == _ips(1)
    assert providers.enriched == 1
    used = await test_db.scalar(
        select(User.monthly_identified_count).where(User.id == site.user_id)
    )
    assert used == 1
    assert (await _ledger(test_db, row)).identity_status in ("identified", "candidate")


@pytest.mark.parametrize(
    "blocked",
    [
        {"do_not_resolve": True},
        {"is_bot_suspect": True},
        {"is_agent_operated": True},
        {"is_agent_derived": True},
        {"is_abuse_flagged": True},
        {"intent_score": 1},
        {"identity_status": "anonymous"},
        {"identity_status": "identified"},
    ],
)
async def test_excluded_visitors_are_never_looked_up(test_db, providers, blocked):
    site = await _site(test_db)
    await _visitor(test_db, site, _ips(1), **blocked)
    await sweep.run_reidentify_for_site(test_db, site)
    assert providers.asked == []


async def test_a_suppressed_email_blocks_the_lookup(test_db, providers):
    site = await _site(test_db)
    row = await _visitor(test_db, site, _ips(1))
    email = f"{uuid.uuid4().hex[:8]}@person.example"
    test_db.add(VisitorEmail(site_id=site.site_id, visitor_id=row.visitor_id, email=email))
    test_db.add(SuppressionEntry(email_hash=email_hash(email), scope="do_not_process"))
    await test_db.commit()

    await sweep.run_reidentify_for_site(test_db, site)

    assert providers.asked == []
    ledger = await _ledger(test_db, row)
    assert (ledger.auto_reidentify_count, ledger.auto_reidentify_skip_count) == (1, 1)


async def test_only_tracked_sites_that_did_not_opt_out(
    test_db, test_engine, providers, monkeypatch
):
    monkeypatch.setattr(
        sweep,
        "async_session",
        async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False),
    )
    paused = await _site(test_db, tracking_enabled=False)
    opted_out = await _site(test_db, auto_reidentify_opt_out=True)
    normal = await _site(test_db, auto_identify_enabled=False)
    await _visitor(test_db, paused, ["108.177.105.1"])
    await _visitor(test_db, opted_out, ["108.177.105.2"])
    await _visitor(test_db, normal, ["108.177.105.3"])

    monkeypatch.setattr(settings, "auto_reidentify_enabled", False)
    await sweep.run_reidentify_sweep()
    assert providers.asked == []

    monkeypatch.setattr(settings, "auto_reidentify_enabled", True)
    await sweep.run_reidentify_sweep()
    assert providers.asked == ["108.177.105.3"]


# ── Outages and crashes ──


@pytest.mark.parametrize("both", [False, True])
async def test_an_outage_retries_the_same_ip_and_costs_one_attempt(test_db, providers, both):
    providers.person_down = True
    providers.company_down = both
    site = await _site(test_db)
    row = await _visitor(test_db, site, _ips(1))
    limit = len(RESOLUTION_DEFER_BACKOFF) + 1

    for n in range(1, limit):
        await sweep.run_reidentify_for_site(test_db, site)
        ledger = await _ledger(test_db, row)
        assert len(providers.asked) == n
        assert (ledger.auto_reidentify_count, ledger.auto_reidentify_tried_ips) == (1, [OLD_IP])
        # Held by the outage watermark, not by the weekly cadence.
        await sweep.run_reidentify_for_site(test_db, site)
        assert len(providers.asked) == n
        await _due(test_db, row)

    for _ in range(3):
        await sweep.run_reidentify_for_site(test_db, site)
        await _due(test_db, row)

    assert providers.asked == _ips(1) * limit
    ledger = await _ledger(test_db, row)
    assert ledger.auto_reidentify_count == 2
    assert ledger.auto_reidentify_tried_ips == [OLD_IP, *_ips(1)]


async def test_a_crash_after_the_lookup_still_counts(test_db, providers, monkeypatch):
    async def _boom(self, *args, **kw):
        raise RuntimeError("after the provider answered")

    providers.person = MATCH
    monkeypatch.setattr(IdentityResolver, "_save_identified", _boom)
    site = await _site(test_db)
    row = await _visitor(test_db, site, _ips(1))
    test_db.expunge(row)  # the sweep's rollback would expire it under this test
    test_db.expunge(site)

    await sweep.run_reidentify_for_site(test_db, site)
    await _due(test_db, row)
    await sweep.run_reidentify_for_site(test_db, site)

    assert providers.asked == _ips(1)
    assert (await _ledger(test_db, row)).auto_reidentify_count == 2


async def test_a_masked_ip_is_ruled_out_without_using_an_attempt(
    test_db, providers, monkeypatch
):
    monkeypatch.setattr(settings, "ipinfo_token", "k")

    async def _vpn(ip):
        return {"vpn": True}

    monkeypatch.setattr("apps.api.services.identity_resolver.check_ip_privacy", _vpn)
    monkeypatch.setattr("apps.api.services.identity_resolver.is_ip_suspicious", lambda p: True)
    site = await _site(test_db)
    row = await _visitor(test_db, site, _ips(1))

    await sweep.run_reidentify_for_site(test_db, site)

    assert providers.asked == []
    ledger = await _ledger(test_db, row)
    assert (ledger.auto_reidentify_count, ledger.auto_reidentify_skip_count) == (1, 1)
    assert ledger.auto_reidentify_tried_ips == [OLD_IP, *_ips(1)]
    assert ledger.identity_status == "vpn_filtered"


# ── F1 and logs ──


async def test_company_graph_is_written_under_the_looked_up_ip(
    test_db, providers, monkeypatch
):
    monkeypatch.setattr(settings, "company_graph_enabled", True)
    providers.domain = "acme.example"
    site = await _site(test_db)
    row = await _visitor(test_db, site, _ips(2))
    looked_up, newest = _ips(2)
    # A second day on the older IP makes it the better candidate.
    test_db.add(_event(site.site_id, row.visitor_id, looked_up, _now() - timedelta(days=2)))
    await test_db.commit()

    await sweep.run_reidentify_for_site(test_db, site)

    assert row.ip_address == newest
    ips = (
        await test_db.execute(
            select(CompanyGraphNode.ip).where(CompanyGraphNode.source == "paid_ip")
        )
    ).scalars().all()
    assert ips == [looked_up]


async def test_no_full_ip_or_visitor_id_in_the_sweeps_logs(test_db, providers):
    site = await _site(test_db)
    row = await _visitor(test_db, site, _ips(1))
    with capture_logs() as logs:
        await sweep.run_reidentify_for_site(test_db, site)
    assert logs
    assert _ips(1)[0] not in str(logs)
    assert row.visitor_id not in str([e for e in logs if e["event"].startswith("reidentify")])


# ── Claims ──


async def _signup(client) -> tuple[str, str]:
    email = f"re-{uuid.uuid4().hex[:8]}@test.com"
    resp = await client.post(
        "/api/v1/auth/signup",
        json={"email": email, "password": "testpass123", "full_name": "Re"},
    )
    assert resp.status_code == 200, resp.text
    return email, resp.json()["access_token"]


async def _owned_site(db, client):
    email, token = await _signup(client)
    user_id = await db.scalar(select(User.id).where(User.email == email))
    await db.execute(update(User).where(User.id == user_id).values(plan="max"))
    site = Site(
        site_id=f"re_{uuid.uuid4().hex[:10]}",
        user_id=user_id,
        name="Re",
        url="https://re.example.com",
    )
    db.add(site)
    await db.commit()
    return site, {"Authorization": f"Bearer {token}"}


async def test_manual_retry_and_sweep_race_pays_once(
    test_db, test_engine, test_client, providers
):
    providers.delay = 0.4
    providers.person = MATCH
    site, headers = await _owned_site(test_db, test_client)
    row = await _visitor(test_db, site, _ips(1))
    sessions = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)

    async def _auto():
        async with sessions() as db:
            await sweep.run_reidentify_for_site(db, site)

    async def _manual():
        return await test_client.post(
            f"/api/v1/visitors/{site.site_id}/{row.visitor_id}/resolve", headers=headers
        )

    _, resp = await asyncio.gather(_auto(), _manual())

    assert resp.status_code in (200, 409)
    assert len(providers.asked) == 1
    people = await test_db.scalar(
        select(func.count())
        .select_from(IdentifiedVisitor)
        .where(IdentifiedVisitor.site_id == site.site_id)
    )
    used = await test_db.scalar(
        select(User.monthly_identified_count).where(User.id == site.user_id)
    )
    assert (people, used) == (1, 1)


async def test_manual_scheduler_and_celery_race_pays_once(
    test_db, test_engine, test_client, providers
):
    from apps.api.services.resolution_runner import run_resolution_for_site
    from apps.api.tasks.resolution_tasks import _process_site

    providers.delay = 0.4
    site, headers = await _owned_site(test_db, test_client)
    row = await _visitor(
        test_db, site, _ips(1), looked_up_days_ago=None, identity_status="anonymous"
    )
    sessions = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)

    async def _scheduler():
        async with sessions() as db:
            await run_resolution_for_site(db, site)

    async def _celery():
        async with sessions() as db:
            await _process_site(db, site.site_id)

    await asyncio.gather(
        _scheduler(),
        _celery(),
        test_client.post(
            f"/api/v1/visitors/{site.site_id}/{row.visitor_id}/resolve", headers=headers
        ),
    )

    assert len(providers.asked) == 1
    ledger = await _ledger(test_db, row)
    assert ledger.auto_reidentify_count == 1


async def _whole_state(db, site: Site) -> list:
    """Every row a lane could have touched, as Postgres sees it."""
    rows = []
    for table, column, value in (
        ("visitors", "site_id", site.site_id),
        ("resolution_logs", "site_id", site.site_id),
        ("users", "id", site.user_id),
    ):
        result = await db.execute(
            text(f"SELECT to_jsonb(t) FROM {table} t WHERE {column} = :v"), {"v": value}
        )
        rows.append(result.scalars().all())
    return rows


async def test_a_refused_claim_writes_nothing_in_any_lane(
    test_db, test_engine, test_client, providers
):
    from apps.api.services.resolution_runner import run_resolution_for_site
    from apps.api.tasks.resolution_tasks import _process_site

    site, headers = await _owned_site(test_db, test_client)
    # A free plan with no billing anchor: the plan check itself would write one.
    await test_db.execute(
        update(User)
        .where(User.id == site.user_id)
        .values(plan="free", billing_cycle_reset_at=None)
    )
    await test_db.commit()
    unresolved = await _visitor(test_db, site, _ips(1))
    anonymous = await _visitor(
        test_db, site, _ips(1), looked_up_days_ago=None, identity_status="anonymous"
    )
    sessions = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
    before = await _whole_state(test_db, site)

    async with visitor_claim(unresolved.id) as a, visitor_claim(anonymous.id) as b:
        assert a is True and b is True
        resp = await test_client.post(
            f"/api/v1/visitors/{site.site_id}/{unresolved.visitor_id}/resolve", headers=headers
        )
        async with sessions() as db:
            await run_resolution_for_site(db, site)
            await _process_site(db, site.site_id)
            await sweep.run_reidentify_for_site(db, site)

    assert resp.status_code == 409
    assert providers.asked == []
    assert await _whole_state(test_db, site) == before


async def test_a_visitor_finished_by_another_lane_is_not_looked_up_again(test_db, providers):
    from apps.api.services.resolution_claim import resolution_claim

    site = await _site(test_db)
    row = await _visitor(test_db, site, _ips(1), identity_status="anonymous")
    await test_db.execute(
        update(Visitor)
        .where(Visitor.id == row.id)
        .values(identity_status="unresolvable")
        .execution_options(synchronize_session=False)
    )
    await test_db.commit()
    assert row.identity_status == "anonymous"
    async with resolution_claim(test_db, row) as claimed:
        assert claimed is False


async def test_the_sweep_does_not_run_without_redis(test_db, providers, monkeypatch):
    async def _down(*args, **kw):
        return None

    monkeypatch.setattr("apps.api.services.resolution_claim.try_acquire", _down)
    site = await _site(test_db)
    row = await _visitor(test_db, site, _ips(1))
    await sweep.run_reidentify_for_site(test_db, site)
    assert providers.asked == []
    assert (await _ledger(test_db, row)).auto_reidentify_tried_ips is None


# ── Neighbouring behaviour ──


async def test_promotion_sweep_never_reaches_a_paid_lookup(test_db, providers, monkeypatch):
    from apps.api.services.promotion_sweep_runner import run_promotion_sweep_once

    async def _no_signal(self, *args, **kw):
        return None

    monkeypatch.setattr(IdentityResolver, "_check_prior_signals", _no_signal)
    site = await _site(test_db)
    row = await _visitor(test_db, site, _ips(1), looked_up_days_ago=None)
    test_db.add(
        VisitorEmail(
            site_id=site.site_id, visitor_id=row.visitor_id, email="c@x.example", source="utm"
        )
    )
    await test_db.commit()

    counters = await run_promotion_sweep_once(test_db)

    assert counters["processed"] == 1
    assert providers.asked == []


async def test_revive_on_new_ip_is_left_to_the_sweep(test_db):
    from apps.api.services.visitor_aggregator import revive_returning_unresolvable

    site = await _site(test_db)
    row = await _visitor(test_db, site, _ips(1))
    assert (
        await revive_returning_unresolvable(test_db, site.site_id, {row.visitor_id: OLD_IP})
        == 0
    )
    assert (await _ledger(test_db, row)).identity_status == "unresolvable"


async def test_owner_opt_out_round_trips_and_leaves_the_auto_pause_alone(
    test_db, test_client
):
    site, headers = await _owned_site(test_db, test_client)
    paused_at = _now().replace(microsecond=0)
    await test_db.execute(
        update(Site).where(Site.site_id == site.site_id).values(auto_paused_at=paused_at)
    )
    await test_db.commit()

    resp = await test_client.patch(
        f"/api/v1/sites/{site.site_id}",
        json={"auto_reidentify_opt_out": True},
        headers=headers,
    )

    assert resp.status_code == 200, resp.text
    assert resp.json()["auto_reidentify_opt_out"] is True
    stored = (
        await test_db.execute(
            select(Site.auto_reidentify_opt_out, Site.auto_paused_at).where(
                Site.site_id == site.site_id
            )
        )
    ).one()
    assert tuple(stored) == (True, paused_at)


async def test_erasing_the_visitor_erases_its_ledger(test_db, test_client, providers):
    site, headers = await _owned_site(test_db, test_client)
    row = await _visitor(test_db, site, _ips(1))
    await sweep.run_reidentify_for_site(test_db, site)
    assert (await _ledger(test_db, row)).auto_reidentify_tried_ips

    resp = await test_client.delete(
        f"/api/v1/visitors/{site.site_id}/{row.visitor_id}/data", headers=headers
    )

    assert resp.status_code == 200, resp.text
    left = await test_db.scalar(
        select(func.count()).select_from(Visitor).where(Visitor.id == row.id)
    )
    assert left == 0
    assert await get_redis().exists(f"resolution:claim:{row.id}") == 0
