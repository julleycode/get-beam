"""Slack approval — end-to-end through the ASGI app (requires PG :5433 + Redis).

Slack itself is never called: slack_client's post/update/ephemeral functions are
replaced by recorders, and the social send is replaced by a spy that counts
calls, so "sent exactly once" is measured directly.
"""

import asyncio
import hashlib
import hmac
import json
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import urlencode, urlsplit, parse_qs

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

pytestmark = pytest.mark.integration

SIGNING_SECRET = "test-signing-secret"
TEAM = "TTEAM0001"
OWNER = "UOWNER0001"
CHANNEL = "CCHAN0001"


async def _signup(client, email: str) -> str:
    resp = await client.post(
        "/api/v1/auth/signup",
        json={"email": email, "password": "testpass123", "full_name": "Slack Tester"},
    )
    if resp.status_code != 200:
        resp = await client.post("/api/v1/auth/login", json={"email": email, "password": "testpass123"})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _auth(t: str) -> dict:
    return {"Authorization": f"Bearer {t}"}


async def _make_owner(test_client, test_db, tag: str) -> dict:
    from apps.api.models.site import Site
    from apps.api.models.user import User

    sfx = uuid.uuid4().hex[:8]
    email = f"slack-{tag}-{sfx}@test.com"
    token = await _signup(test_client, email)
    user = (await test_db.execute(select(User).where(User.email == email))).scalar_one()
    site_id = f"slk_{tag}_{sfx}"
    test_db.add(Site(site_id=site_id, user_id=user.id, name="Slack", url="https://slack-test.example.com"))
    await test_db.commit()
    return {"token": token, "site_id": site_id, "user_id": user.id}


@pytest_asyncio.fixture
async def owner(test_client, test_db):
    return await _make_owner(test_client, test_db, "own")


@pytest.fixture
def recorder():
    return {"posted": [], "updated": [], "ephemeral": [], "sent": []}


@pytest_asyncio.fixture
async def slack_on(monkeypatch, test_engine, recorder):
    from apps.api.config import settings
    from apps.api.models import database
    from apps.api.models.draft import DraftStatus
    from apps.api.services import draft_approval, slack_client

    monkeypatch.setattr(settings, "slack_approval_enabled", True)
    monkeypatch.setattr(settings, "slack_signing_secret", SIGNING_SECRET)
    monkeypatch.setattr(settings, "mock_external_apis", False)
    # Background tasks open their own session: point them at the test engine.
    monkeypatch.setattr(
        database,
        "async_session",
        async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False),
    )

    async def _post(token, channel, blocks, text):
        recorder["posted"].append({"channel": channel, "blocks": blocks})
        return {"ok": True, "channel": channel, "ts": f"17000000{len(recorder['posted'])}.000100"}

    async def _update(token, channel, ts, blocks, text):
        recorder["updated"].append({"ts": ts, "text": text, "blocks": blocks})
        return {"ok": True, "channel": channel, "ts": ts}

    async def _ephemeral(url, text):
        recorder["ephemeral"].append(text)
        return True

    async def _send(db, draft):
        recorder["sent"].append(draft.id)
        await asyncio.sleep(0.05)  # widen the race window for concurrent clicks
        draft.status = DraftStatus.sent
        draft.sent_at = datetime.now(timezone.utc)
        await db.commit()
        return True

    monkeypatch.setattr(slack_client, "post_message", _post)
    monkeypatch.setattr(slack_client, "update_message", _update)
    monkeypatch.setattr(slack_client, "post_ephemeral_via_response_url", _ephemeral)
    monkeypatch.setattr(draft_approval, "_default_send_draft", _send)
    return recorder


async def _connect(test_db, owner) -> None:
    from apps.api.models.slack import SlackConnection

    test_db.add(
        SlackConnection(
            id=uuid.uuid4(),
            site_id=owner["site_id"],
            user_id=owner["user_id"],
            team_id=TEAM,
            team_name="Team",
            channel_id=CHANNEL,
            channel_name="#approvals",
            bot_user_id="UBOT",
            owner_slack_user_id=OWNER,
            access_token="xoxb-test",
            status="connected",
        )
    )
    await test_db.commit()


async def _draft(test_db, owner, *, status="pending", post=True):
    from apps.api.models.draft import Draft, DraftStatus, DraftType
    from apps.api.models.post import Post
    from apps.api.models.social_account import Platform, SocialAccount

    post_id = None
    if post:
        acct = SocialAccount(
            id=uuid.uuid4(),
            user_id=owner["user_id"],
            platform=Platform.twitter,
            platform_user_id=f"pu-{uuid.uuid4().hex[:6]}",
            username="acct",
            access_token="x",
        )
        test_db.add(acct)
        await test_db.flush()
        p = Post(
            id=uuid.uuid4(),
            social_account_id=acct.id,
            platform=Platform.twitter,
            platform_post_id=f"tw-{uuid.uuid4().hex[:6]}",
            author_name="Author",
            author_username="author",
            content="original post",
            posted_at=datetime.now(timezone.utc),
        )
        test_db.add(p)
        await test_db.flush()
        post_id = p.id
    d = Draft(
        id=uuid.uuid4(),
        user_id=owner["user_id"],
        type=DraftType.comment,
        post_id=post_id,
        platform=Platform.twitter,
        ai_content="nice post",
        status=DraftStatus(status),
        site_id=owner["site_id"],
    )
    test_db.add(d)
    await test_db.commit()
    return d


async def _campaign(test_db, owner, status="draft"):
    from apps.api.models.campaign import Campaign

    c = Campaign(
        id=uuid.uuid4(),
        site_id=owner["site_id"],
        name="Spring",
        status=status,
        plan={"touchpoints": [{"channel": "email", "subject": "Hi", "body": "Body"}]},
    )
    test_db.add(c)
    await test_db.commit()
    return c


async def _record_message(test_db, site_id, object_type, object_id):
    from apps.api.models.slack import SlackMessage

    test_db.add(
        SlackMessage(
            id=uuid.uuid4(),
            site_id=site_id,
            object_type=object_type,
            object_id=str(object_id),
            channel_id=CHANNEL,
            message_ts="1700000000.000001",
        )
    )
    await test_db.commit()


def _signed(payload: dict, *, ts: int | None = None, secret: str = SIGNING_SECRET) -> tuple[bytes, dict]:
    body = urlencode({"payload": json.dumps(payload)}).encode()
    ts_s = str(ts if ts is not None else int(time.time()))
    sig = "v0=" + hmac.new(secret.encode(), b"v0:" + ts_s.encode() + b":" + body, hashlib.sha256).hexdigest()
    return body, {
        "X-Slack-Request-Timestamp": ts_s,
        "X-Slack-Signature": sig,
        "Content-Type": "application/x-www-form-urlencoded",
    }


def _click(object_type: str, object_id, site_id: str, action="beam_approve", user=OWNER, team=TEAM) -> dict:
    return {
        "type": "block_actions",
        "team": {"id": team},
        "user": {"id": user},
        "response_url": "https://hooks.slack.com/actions/T/1/abc",
        "actions": [
            {
                "action_id": action,
                "value": json.dumps({"t": object_type, "id": str(object_id), "s": site_id}),
            }
        ],
    }


async def _post_click(client, payload: dict, **headers) -> int:
    body, h = _signed(payload)
    h.update(headers)
    resp = await client.post("/api/v1/slack/interactions", content=body, headers=h)
    return resp.status_code


async def _reload(test_db, model, obj_id):
    return (
        await test_db.execute(select(model).where(model.id == obj_id).execution_options(populate_existing=True))
    ).scalar_one()


# ── Approve / reject drafts ─────────────────────────────


async def test_owner_approve_sends_exactly_once_with_retry_and_double_click(test_client, test_db, owner, slack_on):
    from apps.api.models.draft import Draft, DraftStatus

    await _connect(test_db, owner)
    d = await _draft(test_db, owner)
    await _record_message(test_db, owner["site_id"], "draft", d.id)
    click = _click("draft", d.id, owner["site_id"])

    # Two concurrent clicks, then a Slack retry of the same delivery.
    codes = await asyncio.gather(_post_click(test_client, click), _post_click(test_client, click))
    assert codes == [200, 200]
    assert await _post_click(test_client, click, **{"X-Slack-Retry-Num": "1"}) == 200

    assert slack_on["sent"] == [d.id]
    fresh = await _reload(test_db, Draft, d.id)
    assert fresh.status == DraftStatus.sent
    assert fresh.approved_via == "slack"
    assert any("already handled" in t for t in slack_on["ephemeral"])
    assert any("sent" in u["text"] for u in slack_on["updated"])
    # resolved message has no buttons
    assert all(b["type"] != "actions" for u in slack_on["updated"] for b in u["blocks"])


async def test_non_owner_click_changes_nothing(test_client, test_db, owner, slack_on):
    from apps.api.models.draft import Draft, DraftStatus

    await _connect(test_db, owner)
    d = await _draft(test_db, owner)
    assert await _post_click(test_client, _click("draft", d.id, owner["site_id"], user="USOMEONE")) == 200
    assert slack_on["sent"] == []
    assert slack_on["ephemeral"] == ["Only the site owner can approve this in Beam."]
    fresh = await _reload(test_db, Draft, d.id)
    assert fresh.status == DraftStatus.pending and fresh.approved_via is None


async def test_reject_from_slack(test_client, test_db, owner, slack_on):
    from apps.api.models.draft import Draft, DraftStatus

    await _connect(test_db, owner)
    d = await _draft(test_db, owner)
    await _record_message(test_db, owner["site_id"], "draft", d.id)
    assert await _post_click(test_client, _click("draft", d.id, owner["site_id"], action="beam_reject")) == 200
    fresh = await _reload(test_db, Draft, d.id)
    assert fresh.status == DraftStatus.rejected
    assert fresh.rejection_reason == "user_rejected"
    assert slack_on["sent"] == []
    assert any("rejected" in u["text"] for u in slack_on["updated"])


async def test_wrong_team_or_site_mismatch_is_noop(test_client, test_db, owner, slack_on):
    from apps.api.models.draft import Draft, DraftStatus

    await _connect(test_db, owner)
    d = await _draft(test_db, owner)
    assert await _post_click(test_client, _click("draft", d.id, owner["site_id"], team="TOTHER")) == 200
    assert await _post_click(test_client, _click("draft", d.id, "someone_elses_site")) == 200
    fresh = await _reload(test_db, Draft, d.id)
    assert fresh.status == DraftStatus.pending
    assert slack_on["sent"] == [] and slack_on["ephemeral"] == []


async def test_cross_tenant_draft_id_not_approved(test_client, test_db, owner, slack_on):
    """Owner of site A clicks a forged value naming site A but a draft of user B."""
    from apps.api.models.draft import Draft, DraftStatus

    other = await _make_owner(test_client, test_db, "oth")
    await _connect(test_db, owner)
    foreign = await _draft(test_db, other)
    assert await _post_click(test_client, _click("draft", foreign.id, owner["site_id"])) == 200
    fresh = await _reload(test_db, Draft, foreign.id)
    assert fresh.status == DraftStatus.pending
    assert slack_on["sent"] == []


# ── Signature ───────────────────────────────────────────


async def test_bad_and_stale_signature_401(test_client, test_db, owner, slack_on):
    from apps.api.models.draft import Draft, DraftStatus

    await _connect(test_db, owner)
    d = await _draft(test_db, owner)
    body, h = _signed(_click("draft", d.id, owner["site_id"]), secret="wrong")
    r = await test_client.post("/api/v1/slack/interactions", content=body, headers=h)
    assert r.status_code == 401 and r.content == b""
    body, h = _signed(_click("draft", d.id, owner["site_id"]), ts=int(time.time()) - 600)
    r = await test_client.post("/api/v1/slack/interactions", content=body, headers=h)
    assert r.status_code == 401
    r = await test_client.post("/api/v1/slack/interactions", content=body)
    assert r.status_code == 401
    assert (await _reload(test_db, Draft, d.id)).status == DraftStatus.pending


# ── Campaigns ───────────────────────────────────────────


async def test_campaign_approve_moves_to_approved_never_active(test_client, test_db, owner, slack_on):
    from apps.api.models.campaign import Campaign, CampaignTouchpoint

    await _connect(test_db, owner)
    c = await _campaign(test_db, owner)
    await _record_message(test_db, owner["site_id"], "campaign", c.id)
    click = _click("campaign", c.id, owner["site_id"])
    assert await _post_click(test_client, click) == 200
    assert await _post_click(test_client, click) == 200  # double click

    fresh = await _reload(test_db, Campaign, c.id)
    assert fresh.status == "approved"
    assert fresh.approved_via == "slack"
    assert fresh.approved_at is not None
    assert fresh.started_at is None
    touchpoints = (
        await test_db.execute(select(CampaignTouchpoint).where(CampaignTouchpoint.campaign_id == c.id))
    ).scalars().all()
    assert touchpoints == []
    assert any("start sending from Beam" in json.dumps(u["blocks"]) for u in slack_on["updated"])


# ── Flag off / tenancy on the REST routes ───────────────


async def test_flag_off_404_everywhere(test_client, owner):
    sid = owner["site_id"]
    h = _auth(owner["token"])
    assert (await test_client.get(f"/api/v1/slack/{sid}/connection", headers=h)).status_code == 404
    assert (await test_client.post(f"/api/v1/slack/{sid}/connect", headers=h)).status_code == 404
    assert (await test_client.post(f"/api/v1/slack/{sid}/test", headers=h)).status_code == 404
    assert (await test_client.delete(f"/api/v1/slack/{sid}/connection", headers=h)).status_code == 404
    assert (await test_client.get("/api/v1/slack/callback?code=x&state=y")).status_code == 404
    assert (await test_client.post("/api/v1/slack/interactions", content=b"payload=%7B%7D")).status_code == 404


async def test_foreign_site_404(test_client, test_db, owner, slack_on):
    other = await _make_owner(test_client, test_db, "fx")
    sid = other["site_id"]
    h = _auth(owner["token"])
    assert (await test_client.get(f"/api/v1/slack/{sid}/connection", headers=h)).status_code == 404
    assert (await test_client.post(f"/api/v1/slack/{sid}/connect", headers=h)).status_code == 404
    assert (await test_client.post(f"/api/v1/slack/{sid}/test", headers=h)).status_code == 404
    assert (await test_client.delete(f"/api/v1/slack/{sid}/connection", headers=h)).status_code == 404


async def test_connect_callback_status_test_disconnect(test_client, test_db, owner, slack_on, monkeypatch):
    from apps.api.config import settings
    from apps.api.models.slack import SlackConnection

    monkeypatch.setattr(settings, "mock_external_apis", True)
    sid = owner["site_id"]
    h = _auth(owner["token"])

    r = await test_client.get(f"/api/v1/slack/{sid}/connection", headers=h)
    assert r.json() == {
        "connected": False, "status": "not_connected", "team_name": None,
        "channel_name": None, "owner_linked": False, "connected_at": None,
    }

    r = await test_client.post(f"/api/v1/slack/{sid}/connect", headers=h)
    url = r.json()["authorize_url"]
    q = parse_qs(urlsplit(url).query)
    assert url.startswith("https://slack.com/oauth/v2/authorize")
    assert q["scope"] == ["chat:write,incoming-webhook"]

    r = await test_client.get(f"/api/v1/slack/callback?code=abc&state={q['state'][0]}")
    assert r.status_code == 302
    assert r.headers["location"].endswith("/dashboard/connectors?slack=connected")
    conn = (await test_db.execute(select(SlackConnection).where(SlackConnection.site_id == sid))).scalar_one()
    assert conn.owner_slack_user_id == "UOWNERMOCK"
    assert conn.access_token != "xoxb-mock-token"  # encrypted at rest

    # State is single-use.
    r = await test_client.get(f"/api/v1/slack/callback?code=abc&state={q['state'][0]}")
    assert r.headers["location"].endswith("?slack=error")

    body = (await test_client.get(f"/api/v1/slack/{sid}/connection", headers=h)).json()
    assert body["connected"] is True and body["status"] == "connected" and body["owner_linked"] is True
    assert body["team_name"] == "Mock Workspace" and body["channel_name"] == "#beam-approvals"

    assert (await test_client.post(f"/api/v1/slack/{sid}/test", headers=h)).json() == {"ok": True}
    assert (await test_client.delete(f"/api/v1/slack/{sid}/connection", headers=h)).json() == {"ok": True}
    body = (await test_client.get(f"/api/v1/slack/{sid}/connection", headers=h)).json()
    assert body["status"] == "not_connected"
    conn = await _reload(test_db, SlackConnection, conn.id)
    assert conn.access_token is None


# ── Dashboard paths unchanged + approved_via ────────────


async def test_dashboard_approve_unchanged_sets_approved_via(test_client, test_db, owner, monkeypatch):
    from apps.api.models.draft import Draft, DraftStatus
    from apps.api.routers import drafts as drafts_router

    calls: list = []

    async def _spy(db, draft):
        calls.append(draft.id)
        draft.status = DraftStatus.sent
        await db.commit()
        return True

    monkeypatch.setattr(drafts_router, "send_draft", _spy)
    d = await _draft(test_db, owner)
    sib = await _draft(test_db, owner, post=False)
    r = await test_client.post(f"/api/v1/drafts/{d.id}/approve", headers=_auth(owner["token"]))
    assert r.status_code == 200
    assert r.json() == {"id": str(d.id), "status": "sent", "message": "Draft approved and sent successfully!"}
    assert calls == [d.id]
    fresh = await _reload(test_db, Draft, d.id)
    assert fresh.approved_via == "dashboard"
    assert (await _reload(test_db, Draft, sib.id)).status == DraftStatus.pending

    # Second approve of a non-pending draft: same 400 as before.
    r = await test_client.post(f"/api/v1/drafts/{d.id}/approve", headers=_auth(owner["token"]))
    assert r.status_code == 400 and r.json()["detail"] == "Can only approve pending drafts"


async def test_dashboard_campaign_approve_sets_approved_via(test_client, test_db, owner):
    from apps.api.models.campaign import Campaign

    c = await _campaign(test_db, owner)
    r = await test_client.patch(
        f"/api/v1/campaigns/{owner['site_id']}/{c.id}/status",
        json={"status": "approved"},
        headers=_auth(owner["token"]),
    )
    assert r.status_code == 200 and r.json()["status"] == "approved"
    assert (await _reload(test_db, Campaign, c.id)).approved_via == "dashboard"


async def test_dashboard_reject_updates_slack_message(test_client, test_db, owner, slack_on):
    await _connect(test_db, owner)
    d = await _draft(test_db, owner)
    await _record_message(test_db, owner["site_id"], "draft", d.id)
    r = await test_client.post(f"/api/v1/drafts/{d.id}/reject", headers=_auth(owner["token"]))
    assert r.status_code == 200
    assert len(slack_on["updated"]) == 1 and "rejected" in slack_on["updated"][0]["text"]


# ── Notifier against the real DB ────────────────────────


async def test_notifier_posts_once_and_skips_do_not_resolve(test_db, owner, slack_on):
    from apps.api.models.draft import Draft, DraftStatus, DraftType
    from apps.api.models.slack import SlackMessage
    from apps.api.models.social_account import Platform
    from apps.api.models.visitor import Visitor
    from apps.api.services.slack_notifier import notify_draft_ready

    await _connect(test_db, owner)
    d = await _draft(test_db, owner)
    await notify_draft_ready(test_db, d)
    await notify_draft_ready(test_db, d)  # idempotent
    assert len(slack_on["posted"]) == 1
    rows = (await test_db.execute(select(SlackMessage).where(SlackMessage.object_id == str(d.id)))).scalars().all()
    assert len(rows) == 1

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    test_db.add(Visitor(site_id=owner["site_id"], visitor_id="v-dnr", first_seen=now, last_seen=now,
                        do_not_resolve=True))
    held = Draft(
        id=uuid.uuid4(), user_id=owner["user_id"], type=DraftType.comment, platform=Platform.twitter,
        ai_content="x", status=DraftStatus.pending, site_id=owner["site_id"], visitor_id="v-dnr",
    )
    test_db.add(held)
    await test_db.commit()
    await notify_draft_ready(test_db, held)
    assert len(slack_on["posted"]) == 1
