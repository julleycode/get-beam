"""No headline number ever reaches another tenant.

Reuses the snapshot fixture: user 1 owns S1 and S2, user 2 owns S3, and both hold
different, non-zero values for every shared metric.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy import event

from apps.api.agents.workspace_tools import build_ask_tools
from apps.api.config import settings
from apps.api.dependencies import get_current_user
from apps.api.main import app
from apps.api.models.team_member import TeamMember
from apps.api.models.user import User
from apps.api.routers.visitors_helpers import (
    VisitorStatCounts,
    compute_visitor_stat_counts_by_site,
)
from apps.api.services.metrics import (
    conversion_summary_by_site,
    identified_since_by_site,
    pending_drafts_count,
)
from apps.api.services.usage_limits import identify_usage_by_site
from tests.integration.test_metrics_value_snapshot import (
    S1,
    S2,
    S3,
    fixture_instants,
    pin_settings,
    seed_metrics_fixture,
)

pytestmark = pytest.mark.integration

_UNKNOWN = "no_such_site"
_NOT_FOUND = {"detail": "Site not found"}


@pytest_asyncio.fixture
async def seeded(test_db, monkeypatch):
    pin_settings(monkeypatch)
    at = await fixture_instants()
    return at, await seed_metrics_fixture(test_db, at)


async def _request(client, user, method, path, **kw):
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        return await client.request(method, path, **kw)
    finally:
        app.dependency_overrides.pop(get_current_user, None)


async def test_site_functions_return_only_the_sites_asked_for(test_db, seeded):
    at, _ = seeded
    since = at.days_ago(30)
    everyone = {"population": "all_resolved"}

    assert await identified_since_by_site(test_db, [S1], since=at.t0, **everyone) == {S1: 5}
    assert await identified_since_by_site(test_db, [S3], since=at.t0, **everyone) == {S3: 1}
    assert await identify_usage_by_site(test_db, [S3], **everyone) == {S3: 1}

    s1 = await conversion_summary_by_site(test_db, [S1], since=since)
    s3 = await conversion_summary_by_site(test_db, [S3], since=since)
    assert {k: v.conversions for k, v in s1.items()} == {S1: 3}
    assert {k: v.conversions for k, v in s3.items()} == {S3: 1}

    stats = await compute_visitor_stat_counts_by_site(test_db, [(S3, None)])
    assert {k: (v.total, v.identified) for k, v in stats.items()} == {S3: (3, 1)}
    unknown = await compute_visitor_stat_counts_by_site(test_db, [(_UNKNOWN, None)])
    assert unknown == {_UNKNOWN: VisitorStatCounts()}


async def test_no_sites_means_no_query(test_db, test_engine):
    statements = []

    def record(conn, cursor, statement, *_):
        statements.append(statement)

    event.listen(test_engine.sync_engine, "before_cursor_execute", record)
    try:
        assert await compute_visitor_stat_counts_by_site(test_db, []) == {}
        assert await conversion_summary_by_site(test_db, [], since=datetime(2026, 1, 1)) == {}
        assert (
            await identified_since_by_site(
                test_db, [], since=datetime(2026, 1, 1), population="all_resolved"
            )
            == {}
        )
    finally:
        event.remove(test_engine.sync_engine, "before_cursor_execute", record)
    assert statements == []


async def test_pending_drafts_belong_to_one_user(test_db, seeded):
    _, t = seeded
    assert await pending_drafts_count(test_db, t.user1.id) == 2
    assert await pending_drafts_count(test_db, t.user2.id) == 1
    assert await pending_drafts_count(test_db, uuid.uuid4()) == 0


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/visitors/{}/stats",
        "/api/v1/sites/{}/kpis",
        "/api/v1/sites/{}/timeseries",
        "/api/v1/outcomes/{}/report",
    ],
)
async def test_foreign_and_unknown_sites_look_the_same(test_client, seeded, path):
    _, t = seeded
    assert (await _request(test_client, t.user2, "GET", path.format(S3))).status_code == 200
    for site_id in (S1, _UNKNOWN):
        resp = await _request(test_client, t.user2, "GET", path.format(site_id))
        assert (resp.status_code, resp.json()) == (404, _NOT_FOUND)


async def test_assistant_endpoint_refuses_a_foreign_site(test_client, seeded):
    _, t = seeded
    for site_id in (S1, _UNKNOWN):
        resp = await _request(
            test_client,
            t.user2,
            "POST",
            "/api/v1/ai/ask",
            json={"question": "How many visitors?", "site_id": site_id},
        )
        assert (resp.status_code, resp.json()) == (404, _NOT_FOUND)


async def test_overview_lists_only_the_callers_sites(test_client, seeded):
    _, t = seeded
    body = (await _request(test_client, t.user2, "GET", "/api/v1/dashboard/overview")).json()
    assert [s["site_id"] for s in body["sites"]] == [S3]
    assert set(body["stats"]) == set(body["outcomes"]) == {S3}
    assert body["stats"][S3]["total_visitors"] == 3


async def test_costs_need_an_admin_who_can_see_the_site(test_client, test_db, seeded):
    _, t = seeded
    admin = User(id=uuid.uuid4(), email="admin@snapshot.example", is_admin=True)
    test_db.add(admin)
    await test_db.commit()
    for site_id in (S1, _UNKNOWN):
        path = f"/api/v1/costs/{site_id}/summary"
        # The admin gate answers before the site check, so 403 leaks nothing.
        resp = await _request(test_client, t.user2, "GET", path)
        assert (resp.status_code, resp.json()) == (403, {"detail": "Admin access required"})
        resp = await _request(test_client, admin, "GET", path)
        assert (resp.status_code, resp.json()) == (404, _NOT_FOUND)


async def test_assistant_tools_do_not_reveal_a_foreign_site(test_db, seeded):
    _, t = seeded
    tools = {tool.name: tool.handler for tool in build_ask_tools(test_db, t.user2)}
    for name in ("get_site_stats", "get_recent_visitors"):
        assert "error" not in await tools[name](site_id=S3)
        assert await tools[name](site_id=S1) == {"error": "site not found"}
        assert await tools[name](site_id=_UNKNOWN) == {"error": "site not found"}


async def test_a_team_member_sees_the_shared_sites(test_client, test_db, seeded, monkeypatch):
    _, t = seeded
    monkeypatch.setattr(settings, "team_seats_enabled", True)
    t.user1.plan = "max"
    t.user1.current_period_end = datetime.now(timezone.utc) + timedelta(days=30)
    test_db.add(
        TeamMember(
            owner_user_id=t.user1.id,
            member_user_id=t.user2.id,
            email=t.user2.email,
            role="viewer",
            status="active",
        )
    )
    await test_db.commit()

    body = (await _request(test_client, t.user2, "GET", "/api/v1/dashboard/overview")).json()
    assert set(body["stats"]) == {S1, S2, S3}
    assert body["stats"][S1]["identified"] == 9
    resp = await _request(test_client, t.user2, "GET", f"/api/v1/visitors/{S1}/stats")
    assert resp.status_code == 200 and resp.json()["identified"] == 9
