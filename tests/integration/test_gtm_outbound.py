"""Confirmed profile -> GTM plan -> uploaded list -> one cold email, against a real database."""

import uuid

import pytest
import pytest_asyncio
from sqlalchemy import select, update

from apps.api.config import settings
from apps.api.models.campaign import CampaignTouchpoint
from apps.api.models.email_sender_account import EmailSenderAccount
from apps.api.models.site import Site
from apps.api.models.visitor import IdentifiedVisitor
from apps.api.services import campaign_sender, cold_outreach, gtm_plan

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]

ADDRESS = "1 Test Street, Springfield 12345"
OUTBOUND_BODY = {
    "source": "Met at a conference",
    "postal_address": ADDRESS,
    "confirm_permission": True,
}


@pytest_asyncio.fixture
async def ctx(test_client, test_db, monkeypatch):
    for flag in ("gtm_plan_enabled", "cold_outbound_enabled", "mock_external_apis"):
        monkeypatch.setattr(settings, flag, True)
    resp = await test_client.post(
        "/api/v1/auth/signup",
        json={
            "email": f"gtm-{uuid.uuid4().hex[:8]}@test.com",
            "password": "testpass123",
            "full_name": "Owner",
        },
    )
    assert resp.status_code == 200, resp.text
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}
    me = (await test_client.get("/api/v1/auth/me", headers=headers)).json()
    site_id = f"site_{uuid.uuid4().hex[:12]}"
    test_db.add(
        Site(
            site_id=site_id,
            user_id=uuid.UUID(me["id"]),
            name="Acme",
            url="https://acme.example.com",
        )
    )
    await test_db.commit()
    return {"site": site_id, "headers": headers, "user_id": uuid.UUID(me["id"])}


async def _import(client, ctx, *emails: str) -> None:
    csv = "\n".join(f"Pat Example,{e}" for e in emails)
    resp = await client.post(
        f"/api/v1/sites/{ctx['site']}/contacts/import",
        headers=ctx["headers"],
        files={"file": ("c.csv", csv, "text/csv")},
    )
    assert resp.json()["imported"] == len(emails), resp.text


async def _campaign(client, ctx) -> str:
    seg = await client.post(
        f"/api/v1/sites/{ctx['site']}/contacts-outbound",
        headers=ctx["headers"],
        json=OUTBOUND_BODY,
    )
    assert seg.status_code == 200, seg.text
    camp = await client.post(
        f"/api/v1/campaigns/{ctx['site']}/create/{seg.json()['segment_id']}",
        headers=ctx["headers"],
    )
    assert camp.status_code == 200, camp.text
    assert [t["channel"] for t in camp.json()["plan"]["touchpoints"]] == ["email"]
    return camp.json()["id"]


async def _start(client, ctx, campaign_id: str):
    return await client.post(
        f"/api/v1/campaigns/{ctx['site']}/{campaign_id}/start", headers=ctx["headers"]
    )


@pytest.fixture
def outbox(monkeypatch):
    """Record Gmail sends; any SendGrid send is a failure of the cold-email rule."""
    sent: list[dict] = []

    async def gmail(_db, _sender, **kwargs):
        sent.append(kwargs)

    async def shared_domain(*_args, **_kwargs):
        raise AssertionError("cold email used Beam's shared domain")

    async def reserve(_site_id):
        return True

    async def release(_site_id):
        return None

    monkeypatch.setattr(campaign_sender, "send_via_gmail", gmail)
    monkeypatch.setattr(campaign_sender.EmailSender, "send", shared_domain)
    monkeypatch.setattr(campaign_sender, "check_and_reserve_email", reserve)
    monkeypatch.setattr(campaign_sender, "release_email_reservation", release)
    return sent


async def _connect_gmail(test_db, ctx) -> None:
    test_db.add(
        EmailSenderAccount(
            user_id=ctx["user_id"],
            provider="google",
            email="owner@acme.example.com",
            access_token="x",
            is_active=True,
        )
    )
    await test_db.commit()


async def test_plan_needs_profile_then_generates_and_saves_edits(
    test_client, test_db, ctx, monkeypatch
):
    async def reserve(_site_id):
        return True

    monkeypatch.setattr("apps.api.routers.gtm.reserve_generation", reserve)
    url = f"/api/v1/gtm/{ctx['site']}"
    resp = await test_client.post(f"{url}/generate", headers=ctx["headers"])
    assert resp.status_code == 409

    await test_db.execute(
        update(Site).where(Site.site_id == ctx["site"]).values(site_profile={"summary": "Widgets"})
    )
    await test_db.commit()
    resp = await test_client.post(f"{url}/generate", headers=ctx["headers"])
    assert resp.status_code == 200, resp.text
    plan = resp.json()["plan"]
    assert len(plan["plays"]) == 3

    plan["key_message"] = "Edited by me"
    resp = await test_client.put(url, headers=ctx["headers"], json=plan)
    assert resp.status_code == 200, resp.text
    saved = await test_client.get(url, headers=ctx["headers"])
    assert saved.json()["plan"]["key_message"] == "Edited by me"


async def test_plan_is_hidden_from_other_tenants_and_when_off(test_client, ctx, monkeypatch):
    resp = await test_client.get("/api/v1/gtm/site_someone_else", headers=ctx["headers"])
    assert resp.status_code == 404
    monkeypatch.setattr(settings, "gtm_plan_enabled", False)
    resp = await test_client.get(f"/api/v1/gtm/{ctx['site']}", headers=ctx["headers"])
    assert resp.status_code == 404


async def test_outbound_requires_confirmed_permission(test_client, ctx):
    await _import(test_client, ctx, "a@example.com")
    resp = await test_client.post(
        f"/api/v1/sites/{ctx['site']}/contacts-outbound",
        headers=ctx["headers"],
        json={**OUTBOUND_BODY, "confirm_permission": False},
    )
    assert resp.status_code == 422


async def test_cold_start_is_blocked_without_gmail_and_stays_a_draft(test_client, ctx, outbox):
    await _import(test_client, ctx, "a@example.com")
    campaign_id = await _campaign(test_client, ctx)
    resp = await _start(test_client, ctx, campaign_id)
    assert resp.status_code == 400
    assert resp.json()["detail"] == cold_outreach.NEEDS_GMAIL
    current = await test_client.get(
        f"/api/v1/campaigns/{ctx['site']}/{campaign_id}", headers=ctx["headers"]
    )
    assert current.json()["status"] == "draft"
    assert outbox == []


async def test_cold_email_sends_from_gmail_with_address_and_skips_opted_out(
    test_client, test_db, ctx, outbox
):
    await _connect_gmail(test_db, ctx)
    await _import(test_client, ctx, "a@example.com", "b@example.com")
    await test_db.execute(
        update(IdentifiedVisitor)
        .where(IdentifiedVisitor.site_id == ctx["site"], IdentifiedVisitor.email == "b@example.com")
        .values(do_not_email=True)
    )
    await test_db.commit()
    resp = await _start(test_client, ctx, await _campaign(test_client, ctx))
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "completed"
    assert [m["to_email"] for m in outbox] == ["a@example.com"]
    assert ADDRESS in outbox[0]["body_html"]
    assert "/unsubscribe?t=" in outbox[0]["body_html"]

    status = await test_client.get(
        f"/api/v1/sites/{ctx['site']}/contacts-outbound", headers=ctx["headers"]
    )
    assert status.json()["eligible"] == 0


async def test_gmail_failure_holds_everyone_and_a_retry_reaches_them(
    test_client, test_db, ctx, outbox, monkeypatch
):
    await _connect_gmail(test_db, ctx)
    await _import(test_client, ctx, "a@example.com", "b@example.com")
    campaign_id = await _campaign(test_client, ctx)
    working_gmail = campaign_sender.send_via_gmail

    async def token_refresh_commits_then_fails(db, _sender, **_kwargs):
        await db.commit()
        raise RuntimeError("gmail down")

    monkeypatch.setattr(campaign_sender, "send_via_gmail", token_refresh_commits_then_fails)
    resp = await _start(test_client, ctx, campaign_id)
    assert resp.status_code == 200, resp.text
    assert resp.json()["summary"]["held_needs_gmail"] == 2
    assert resp.json()["status"] == "active"
    claims = await test_db.execute(
        select(CampaignTouchpoint).where(CampaignTouchpoint.campaign_id == uuid.UUID(campaign_id))
    )
    assert claims.scalars().all() == []

    monkeypatch.setattr(campaign_sender, "send_via_gmail", working_gmail)
    resp = await _start(test_client, ctx, campaign_id)
    assert resp.json()["summary"]["sent"] == 2
    assert sorted(m["to_email"] for m in outbox) == ["a@example.com", "b@example.com"]


async def test_daily_budget_stops_at_the_limit(monkeypatch):
    class FakeRedis:
        count = 0

        async def incr(self, _key):
            self.count += 1
            return self.count

        async def expire(self, *_args):
            return True

    fake = FakeRedis()
    monkeypatch.setattr(gtm_plan, "get_redis", lambda: fake)
    monkeypatch.setattr(settings, "gtm_plan_daily_budget", 2)
    assert [await gtm_plan.reserve_generation("s") for _ in range(3)] == [True, True, False]
