"""Headline numbers, frozen before the metrics layer was refactored.

Every expected integer is derived by hand in phase-2-value-snapshot-baseline_REF
(definitions-registry-metrics-layer task folder). NEVER edit one to make a change
pass: a red test here means a number a customer sees has moved. New assertions go
in another file.

Four numbers disagree today. They are pinned as they are, not endorsed:
X-1  /stats always reports candidates = 0, the Overview reports the real count.
X-2  the KPI window reaches up to 24 hours further back than the trend chart.
X-3  two unfiltered counts elsewhere share a name (not measured here).
X-4  the budget meter and /stats skip unconfirmed browser claims, the Overview,
     the digest and the reminder count them.
"""

import asyncio
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import apps.api.main  # noqa: F401 — registers every model
from apps.api.agents.campaign_planner import _measured_stats_note
from apps.api.agents.workspace_tools import build_ask_tools, site_snapshot
from apps.api.config import settings
from apps.api.dependencies import get_current_user
from apps.api.main import app
from apps.api.models.agent_handoff_link import AgentHandoffLink
from apps.api.models.api_key import UserApiKey
from apps.api.models.campaign import Campaign, CampaignTouchpoint
from apps.api.models.draft import Draft, DraftStatus, DraftType
from apps.api.models.enrichment import EnrichmentProfile
from apps.api.models.outcome import Conversion, ConversionGoal
from apps.api.models.site import Site
from apps.api.models.social_account import Platform
from apps.api.models.user import User
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.routers.ai import _build_context, _seed_context
from apps.api.routers.visitors_helpers import _compute_visitor_stat_counts
from apps.api.services import reengagement
from apps.api.services.campaign_benchmark import _site_period_stats
from apps.api.services.contact_importer import IMPORT_PROVIDER
from apps.api.services.daily_digest import _site_actions, _site_day_stats
from apps.api.services.identity_classification import BROWSER_CAPTURE_PROVIDER
from apps.api.services.kpi import compute_kpis
from apps.api.services.outcome_digest import _site_week_stats
from apps.api.services.timeseries import compute_timeseries
from apps.api.services.usage_limits import (
    BYOK_REQUIRED_PROVIDERS,
    check_identify_budget,
    get_identify_usage,
)

pytestmark = pytest.mark.integration

S1, S2, S3, S4 = "snap_s1", "snap_s2", "snap_s3", "snap_s4"
_DAY = timedelta(days=1)


# ───────────────────────────── clock ─────────────────────────────


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@dataclass(frozen=True)
class Instants:
    """The only timestamps a fixture row may use, all derived from one ``now``."""

    now: datetime

    @property
    def t0(self) -> datetime:
        return self.now.replace(hour=0, minute=0, second=0, microsecond=0)

    @property
    def yest(self) -> datetime:
        return self.t0 - timedelta(seconds=1)

    @property
    def yest2(self) -> datetime:
        return self.t0 - timedelta(seconds=2)

    def days_ago(self, n: int) -> datetime:
        return self.now - n * _DAY

    @property
    def edge_in(self) -> datetime:
        """Noon of the first date the trend chart draws."""
        return self.t0 - 29 * _DAY + timedelta(hours=12)

    @property
    def edge_gap(self) -> datetime:
        """Inside the KPI's 30 days, one second before the chart's first date."""
        return self.t0 - 29 * _DAY - timedelta(seconds=1)


async def fixture_instants() -> Instants:
    """One clock read, never within five minutes of the next UTC midnight."""
    now = _utcnow()
    left = (now.replace(hour=0, minute=0, second=0, microsecond=0) + _DAY - now).total_seconds()
    if left < 300:
        await asyncio.sleep(left + 1)
        now = _utcnow()
    return Instants(now)


def clock_guard(at: Instants) -> None:
    """Call after collecting results and before comparing any of them."""
    now = _utcnow()
    if now.date() != at.now.date() or (now - at.now).total_seconds() > 150:
        pytest.fail(f"clock guard: collected from {at.now} to {now}, rerun the test")


# ───────────────────────────── rows ─────────────────────────────


def visitor(site_id: str, visitor_id: str, status: str, intent: float, last_seen, pageviews, **kw):
    return Visitor(
        **{
            "site_id": site_id,
            "visitor_id": visitor_id,
            "identity_status": status,
            "intent_score": intent,
            "first_seen": last_seen,
            "last_seen": last_seen,
            "total_pageviews": pageviews,
            "enrichment_status": "pending",
            "segmented": False,
            **kw,
        }
    )


def identity(site_id: str, visitor_id: str, resolved_at, provider="rb2b", **kw):
    return IdentifiedVisitor(
        site_id=site_id,
        visitor_id=visitor_id,
        resolution_provider=provider,
        resolved_at=resolved_at,
        **kw,
    )


def profile(site_id: str, visitor_id: str, completeness: float, enriched_at):
    return EnrichmentProfile(
        site_id=site_id,
        visitor_id=visitor_id,
        enrichment_completeness=completeness,
        enriched_at=enriched_at,
    )


def draft(user_id, visitor_id, status):
    return Draft(
        user_id=user_id,
        visitor_id=visitor_id,
        type=DraftType.reply,
        platform=Platform.twitter,
        ai_content="hi",
        status=status,
    )


def conversion(goal, visitor_id, key, attribution, occurred_at, cents):
    return Conversion(
        site_id=goal.site_id,
        goal_id=goal.id,
        visitor_id=visitor_id,
        dedupe_key=key,
        attribution=attribution,
        occurred_at=occurred_at,
        value_cents=cents,
    )


def _s1_rows(at: Instants) -> list:
    now, d2, d3, d10, d31 = at.now, at.days_ago(2), at.days_ago(3), at.days_ago(10), at.days_ago(31)

    def v(vid, *args, **kw):
        return visitor(S1, f"s1-{vid}", *args, **kw)

    def iv(vid, *args, **kw):
        return identity(S1, f"s1-{vid}", *args, **kw)

    return [
        v("r1", "anonymous", 10, d2, 1, country_code="DE"),
        v("r1us", "anonymous", 10, d2, 1, country_code="US"),
        v("r2", "anonymous", 25, d2, 2, country_code="DE"),
        v("r3", "identified", 45, now, 5, first_seen=d10),
        iv("r3", now),
        v("r4", "identified", 30, at.edge_in, 1),
        iv("r4", at.edge_in),
        v("r4b", "identified", 30, at.edge_gap, 1),
        iv("r4b", at.edge_gap),
        v("r5", "identified", 80, d31, 1),
        iv("r5", d31),
        v("r6", "candidate", 50, d3, 3),
        iv("r6", now),
        v("r7", "identified", 0, d3, 0, is_agent_derived=True),
        iv("r7", now, source_agent_visit_id="agent-visit-1"),
        profile(S1, "s1-r7", 0.4, d3),
        v("r8", "anonymous", 60, d3, 4, country_code="DE", is_abuse_flagged=True),
        v("r8b", "identified", 30, d3, 1, is_abuse_flagged=True),
        iv("r8b", now, is_abuse_flagged=True),
        v("r9", "identified", 0, now, 0, is_imported_contact=True),
        iv("r9", now, IMPORT_PROVIDER),
        v("r9p", "identified", 0, d3, 0, is_imported_contact=True),
        iv("r9p", d3, IMPORT_PROVIDER),
        v("r9c", "merged", 30, d3, 2, canonical_visitor_id="s1-r9p"),
        v("r10", "identified", 30, d3, 2, enrichment_status="enriched"),
        iv("r10", d3),
        profile(S1, "s1-r10", 0.4, now),
        v("r10b", "identified", 30, d3, 2, enrichment_status="enriched", segmented=True),
        iv("r10b", d3),
        profile(S1, "s1-r10b", 0.6, d3),
        iv("r11", at.yest),
        iv("r11b", at.yest2),
        v("r15", "anonymous", 50, d3, 1, country_code="DE", do_not_resolve=True),
        v("r16a", "anonymous", 5, d3, 1, country_code="DE", ai_source="chatgpt"),
        v("r16b", "anonymous", 5, d3, 1, country_code="DE"),
        AgentHandoffLink(
            site_id=S1,
            visitor_id="s1-r16b",
            agent_fetch_event_id=uuid.uuid4(),
            confidence="high",
            delta_seconds=30,
        ),
        v("r17u", "unresolvable", 30, d3, 1),
        v("r17v", "vpn_filtered", 30, d3, 1),
        v("r18i", "anonymous", 30, now, 7, country_code="DE", internal_override="internal"),
        v(
            "r18f", "anonymous", 30, d3, 1, country_code="DE",
            is_bot_suspect=True, is_internal_suspect=True, is_agent_operated=True,
        ),
        v("r19a", "identified", 40, d3, 1),
        iv("r19a", d3),
        v("r19b", "anonymous", 20, d3, 1, country_code="DE"),
        v("r20", "anonymous", 30, now, 3, country_code="DE"),
    ]


@dataclass(frozen=True)
class Tenants:
    user1: User
    user2: User
    user3: User


async def seed_metrics_fixture(db: AsyncSession, at: Instants) -> Tenants:
    """Three owners, four sites. See the membership matrix in the baseline REF."""
    now, d2, d3 = at.now, at.days_ago(2), at.days_ago(3)
    users = [User(id=uuid.uuid4(), email=f"owner{n}@snapshot.example") for n in (1, 2, 3)]
    db.add_all(users)
    await db.flush()
    u1, u2, u3 = users

    goals = {
        site_id: ConversionGoal(site_id=site_id, name="Signup", pattern="/thanks")
        for site_id in (S1, S3)
    }
    campaign = Campaign(site_id=S1, name="Live", status="active", plan={"touchpoints": []})
    db.add_all(
        [
            *(
                Site(
                    site_id=site_id,
                    user_id=owner.id,
                    name=site_id,
                    url=f"https://{site_id.replace('snap_', '')}-snapshot.example",
                    daily_resolution_budget=budget,
                )
                for site_id, owner, budget in ((S1, u1, 5), (S2, u1, 50), (S3, u2, 50), (S4, u3, 1))
            ),
            *(
                UserApiKey(user_id=u3.id, provider=p, encrypted_key="x", key_hint="...x")
                for p in sorted(BYOK_REQUIRED_PROVIDERS)
            ),
            *goals.values(),
            campaign,
        ]
    )
    await db.flush()

    db.add_all(
        [
            *_s1_rows(at),
            conversion(goals[S1], "s1-r3", "c1", "campaign", d3, 5000),
            conversion(goals[S1], "s1-r3", "c2", "organic", d3, 2000),
            conversion(goals[S1], "s1-r3", "c3", "organic", at.days_ago(10), 3000),
            conversion(goals[S1], "s1-r3", "c4", "campaign", at.days_ago(31), 7000),
            CampaignTouchpoint(
                campaign_id=campaign.id,
                visitor_id="s1-r3",
                channel="email",
                touchpoint_order=1,
                status="sent",
                content={},
                sent_at=d3,
                opened_at=d3,
            ),
            draft(u1.id, "s1-r3", DraftStatus.pending),
            draft(u1.id, None, DraftStatus.pending),
            draft(u1.id, "s1-r10", DraftStatus.sent),
            visitor(S2, "s2-a", "anonymous", 5, d2, 1, country_code="DE"),
            visitor(S2, "s2-b", "identified", 50, now, 2),
            identity(S2, "s2-b", now),
            visitor(S2, "s2-c", "candidate", 30, d3, 1),
            identity(S2, "s2-c", d3),
            visitor(S3, "s3-a", "identified", 60, now, 2, enrichment_status="enriched"),
            identity(S3, "s3-a", now),
            profile(S3, "s3-a", 0.3, now),
            visitor(S3, "s3-b", "candidate", 30, d3, 1),
            identity(S3, "s3-b", d3),
            visitor(S3, "s3-c", "anonymous", 30, d3, 1, country_code="DE"),
            conversion(goals[S3], "s3-a", "c5", "campaign", d3, 900),
            draft(u2.id, "s3-a", DraftStatus.pending),
            visitor(S4, "s4-a", "identified", 30, now, 1),
            identity(S4, "s4-a", now),
        ]
    )
    await db.commit()
    return Tenants(u1, u2, u3)


def pin_settings(monkeypatch) -> None:
    monkeypatch.setattr(settings, "first_win_boost_count", 5)
    monkeypatch.setattr(settings, "resolve_all_us_domains", "s1-snapshot.example")
    monkeypatch.setattr(settings, "default_daily_resolution_budget", 50)


async def _get(client, user: User, path: str) -> dict:
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        resp = await client.get(path)
    finally:
        app.dependency_overrides.pop(get_current_user, None)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _pending_drafts_tool(db: AsyncSession, user: User) -> int:
    tool = next(t for t in build_ask_tools(db, user) if t.name == "get_pending_drafts_count")
    return (await tool.handler())["pending_drafts"]


# ───────────────────────────── snapshot ─────────────────────────────


async def test_headline_values(test_client, test_db, monkeypatch):
    pin_settings(monkeypatch)
    at = await fixture_instants()
    db = test_db
    t = await seed_metrics_fixture(db, at)
    day_ago, week_ago = at.days_ago(1), at.days_ago(7)

    overview = await _get(test_client, t.user1, "/api/v1/dashboard/overview")
    stats = {s: await _get(test_client, t.user1, f"/api/v1/visitors/{s}/stats") for s in (S1, S2)}
    report = {
        days: (await _get(test_client, t.user1, f"/api/v1/outcomes/{S1}/report?days={days}"))[
            "totals"
        ]
        for days in (7, 30)
    }
    kpis = {s: await compute_kpis(db, s) for s in (S1, S2)}
    series = (await compute_timeseries(db, S1))["series"]
    used = {s: await get_identify_usage(db, s) for s in (S1, S2, S4)}
    budget = {
        S1: await check_identify_budget(db, S1, t.user1.id),
        S2: await check_identify_budget(db, S2, t.user1.id),
        S4: await check_identify_budget(db, S4, t.user3.id),
    }
    day_plain = await _site_day_stats(db, S1, day_ago)
    day_damped = await _site_day_stats(db, S1, day_ago, damping_enabled=True)
    s2_since_midnight = await _site_day_stats(db, S2, at.t0)
    actions = [item.text for item in await _site_actions(db, S1, t.user1.id)]
    s3_actions = [item.text for item in await _site_actions(db, S3, t.user2.id)]
    week = await _site_week_stats(db, S1, week_ago)
    with monkeypatch.context() as m:
        m.setattr(settings, "campaign_benchmark_enabled", True)
        note = await _measured_stats_note(db, S1)
    benchmark = {
        days: (await _site_period_stats(db, S1, at.days_ago(days))).conversions for days in (7, 30)
    }
    site1 = (await db.execute(select(Site).where(Site.site_id == S1))).scalar_one()
    snap = await site_snapshot(db, site1)
    drafts1 = (
        await _seed_context(db, t.user1, None),
        await _build_context(db, t.user1, None),
        await _pending_drafts_tool(db, t.user1),
    )
    drafts2 = (
        await _seed_context(db, t.user2, None),
        await _build_context(db, t.user2, None),
        await _pending_drafts_tool(db, t.user2),
    )

    clock_guard(at)

    # Overview (family A: human-only, all time)
    assert overview["stats"] == {
        S1: {
            "total_visitors": 24,
            "identified": 9,
            "candidates": 1,
            "enriched": 2,
            "could_enrich_more": 2,
            "enriched_unsegmented": 1,
            "eligible_for_resolution": 9,
            "identify_used_today": 5,
            "identify_daily_limit": 5,
            "identify_is_byok": False,
        },
        S2: {
            "total_visitors": 3,
            "identified": 1,
            "candidates": 1,
            "enriched": 0,
            "could_enrich_more": 0,
            "enriched_unsegmented": 0,
            "eligible_for_resolution": 1,
            "identify_used_today": 1,
            "identify_daily_limit": 50,
            "identify_is_byok": False,
        },
    }
    assert overview["outcomes"] == {
        S1: {"conversions_30d": 3, "attributed_revenue_cents_30d": 5000}
    }
    assert {s["site_id"] for s in overview["sites"]} == {S1, S2}
    assert S3 not in str(overview) and S4 not in str(overview)

    # Per-site stats equal the Overview, except X-1
    for site_id in (S1, S2):
        assert stats[site_id]["candidates"] == 0
        assert stats[site_id] == {**overview["stats"][site_id], "candidates": 0}

    # KPI strip (family B: every row, trailing 30 days)
    def funnel(k):
        return {
            name: k[name]
            for name in (
                "visitors", "identified", "candidates", "enriched", "high_intent",
                "acted", "acted_high_intent", "sent", "identify_rate", "action_rate",
            )
        }

    assert funnel(kpis[S1]) == {
        "visitors": 25,
        "identified": 10,
        "candidates": 1,
        "enriched": 2,
        "high_intent": 2,
        "acted": 2,
        "acted_high_intent": 1,
        "sent": 1,
        "identify_rate": 0.4,
        "action_rate": 0.5,
    }
    assert funnel(kpis[S2]) == {
        "visitors": 3,
        "identified": 1,
        "candidates": 1,
        "enriched": 0,
        "high_intent": 1,
        "acted": 0,
        "acted_high_intent": 0,
        "sent": 0,
        "identify_rate": 0.3333,
        "action_rate": 0.0,
    }

    # Trend chart: every bucket
    expected = {0: (4, 2, 0, 1), 2: (3, 0, 0, 0), 3: (16, 6, 1, 1), 29: (1, 1, 0, 0)}
    today = at.now.date()
    assert [
        (p["date"], (p["visitors"], p["identified"], p["candidates"], p["high_intent"]))
        for p in series
    ] == [
        ((today - n * _DAY).isoformat(), expected.get(n, (0, 0, 0, 0))) for n in range(29, -1, -1)
    ]
    assert series[-1]["identified"] == 2  # r3 and r9
    # X-2: r4b is in the KPI and in no bucket
    assert sum(p["identified"] for p in series) == 9
    assert kpis[S1]["identified"] == sum(p["identified"] for p in series) + 1

    # Daily budget meter: at the cap, below it, and unlimited with own keys
    assert used == {S1: 5, S2: 1, S4: 1}
    assert budget == {
        S1: {"allowed": False, "used": 5, "limit": 5, "is_byok": False},
        S2: {"allowed": True, "used": 1, "limit": 50, "is_byok": False},
        S4: {"allowed": True, "used": 1, "limit": None, "is_byok": True},
    }

    # Digests
    def day(d):
        return (d.new_visitors, d.identified, d.enriched, d.pageviews)

    assert day(day_plain) == (2, 6, 1, 15)
    assert day(day_damped) == (1, 6, 1, 8)
    assert s2_since_midnight.identified == used[S2] == 1
    assert actions == [
        "9 visitors ready to identify",
        "1 enriched visitor ready to segment",
        "2 reply drafts waiting for approval",
        "1 campaign ready to send",
    ]
    assert "1 reply draft waiting for approval" in s3_actions
    assert (
        week.sent, week.clicked, week.conversions, week.attributed, week.attributed_revenue_cents,
    ) == (1, 0, 2, 1, 5000)

    # Conversions
    assert report == {
        7: {
            "conversions": 2,
            "attributed": 1,
            "organic": 1,
            "revenue_cents": 7000,
            "attributed_revenue_cents": 5000,
        },
        30: {
            "conversions": 3,
            "attributed": 1,
            "organic": 2,
            "revenue_cents": 10000,
            "attributed_revenue_cents": 5000,
        },
    }
    assert "1 emails sent" in note
    assert "Conversions recorded in that window: 3." in note
    assert benchmark == {7: 2, 30: 3}

    # Assistant
    assert {k: snap[k] for k in (
        "total_visitors", "identified", "enriched", "ready_to_identify",
        "enriched_unsegmented", "segments", "campaigns",
    )} == {
        "total_visitors": 24,
        "identified": 9,
        "enriched": 2,
        "ready_to_identify": 9,
        "enriched_unsegmented": 1,
        "segments": 0,
        "campaigns": {"draft": 0, "active": 1, "completed": 0},
    }
    for (seed, context, tool), pending in ((drafts1, 2), (drafts2, 1)):
        line = f"pending approval (all sites): {pending}."
        assert line in seed and line in context
        assert tool == pending


async def test_statement_counts(test_client, test_engine, test_db):
    """The Overview costs the same for one site as for three (one owner each: it
    reads BYOK keys once per distinct owner). One site's stats cost four."""
    p, q = (User(id=uuid.uuid4(), email=f"{n}@count.example") for n in "pq")
    test_db.add_all(
        [
            p,
            q,
            *(
                Site(site_id=site_id, user_id=owner.id, name=site_id, url="https://count.example")
                for site_id, owner in (("cnt_p1", p), ("cnt_q1", q), ("cnt_q2", q), ("cnt_q3", q))
            ),
        ]
    )
    await test_db.commit()

    statements: list[str] = []

    def record(conn, cursor, statement, *_):
        statements.append(statement)

    event.listen(test_engine.sync_engine, "before_cursor_execute", record)
    try:
        await _get(test_client, p, "/api/v1/dashboard/overview")
        one_site = len(statements)
        statements.clear()
        await _get(test_client, q, "/api/v1/dashboard/overview")
        three_sites = len(statements)
        statements.clear()
        await _compute_visitor_stat_counts(test_db, "cnt_p1")
        single = len(statements)
    finally:
        event.remove(test_engine.sync_engine, "before_cursor_execute", record)

    assert one_site == three_sites > 0
    assert single == 4


async def test_reminder_counts(test_db, monkeypatch):
    """The two counts in the "while you were away" email."""
    fixed = datetime(2026, 6, 15, 12, tzinfo=timezone.utc)
    naive = fixed.replace(tzinfo=None)
    recent, old = naive - 3 * _DAY, naive - 31 * _DAY
    owner = User(id=uuid.uuid4(), email="dana@reminder.example", last_active_at=fixed - 10 * _DAY)
    test_db.add_all(
        [
            owner,
            *(
                Site(
                    site_id=site_id,
                    user_id=owner.id,
                    name=site_id,
                    url="https://reminder.example",
                    pixel_verified=True,
                    tracking_enabled=True,
                )
                for site_id in ("rem_1", "rem_2")
            ),
            identity("rem_1", "rem-a", recent),
            identity("rem_1", "rem-b", recent, BROWSER_CAPTURE_PROVIDER),  # X-4
            identity("rem_2", "rem-c", recent),
            identity("rem_1", "rem-d", old),
            visitor("rem_1", "rem-e", "anonymous", 0, recent, 1),
            visitor("rem_1", "rem-f", "anonymous", 0, recent, 1),
            visitor("rem_1", "rem-g", "anonymous", 0, old, 1),
        ]
    )
    await test_db.commit()

    counts = []
    real_email = reengagement._reminder_email

    def record(identified_count, new_visitor_count, site_names):
        counts.append((identified_count, new_visitor_count))
        return real_email(identified_count, new_visitor_count, site_names)

    class Sender:
        async def send(self, **_):
            return {"ok": True}

    monkeypatch.setattr(settings, "reengagement_remind_after_days", 7)
    monkeypatch.setattr(reengagement, "_reminder_email", record)

    assert await reengagement._stage_remind(test_db, Sender(), fixed) == 1
    assert counts == [(3, 2)]


async def test_unconfirmed_browser_claims_today(test_client, test_db, monkeypatch):
    """X-4: a claimed email costs no budget, but the Overview and the digest still
    count it (the reminder test pins the same for its email)."""
    pin_settings(monkeypatch)
    at = await fixture_instants()
    owner = User(id=uuid.uuid4(), email="claims@snapshot.example")
    test_db.add_all(
        [
            owner,
            Site(
                site_id="snap_x4",
                user_id=owner.id,
                name="x4",
                url="https://x4-snapshot.example",
                daily_resolution_budget=50,
                pixel_verified=True,
                tracking_enabled=True,
            ),
            visitor("snap_x4", "x4-a", "identified", 30, at.now, 1),
            identity("snap_x4", "x4-a", at.now),
            visitor("snap_x4", "x4-b", "candidate", 30, at.now, 1),
            identity("snap_x4", "x4-b", at.now, BROWSER_CAPTURE_PROVIDER),
            # No provider recorded: the meter must keep counting it.
            identity("snap_x4", "x4-c", at.now, None),
        ]
    )
    await test_db.commit()

    overview = await _get(test_client, owner, "/api/v1/dashboard/overview")
    stats = await _get(test_client, owner, "/api/v1/visitors/snap_x4/stats")
    used = await get_identify_usage(test_db, "snap_x4")
    digest = await _site_day_stats(test_db, "snap_x4", at.days_ago(1))
    clock_guard(at)

    assert used == 2
    assert stats["identify_used_today"] == 2
    assert overview["stats"]["snap_x4"]["identify_used_today"] == 3
    assert digest.identified == 3
