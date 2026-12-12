"""Sweep probes (02-09-26) — integration-level evidence for known router defects.

Each test asserts the DESIRED behaviour and is marked ``xfail(strict=True)``.
While the defect is live the assertion fails and the suite stays green; the
moment the defect is fixed the test XPASSes and pytest turns it into a hard
failure, so these cannot rot silently.

Written by the integration lane of the full sweep. No application source was
modified to add these.
"""

import uuid as uuidlib

import pytest
import pytest_asyncio
from sqlalchemy import select

pytestmark = pytest.mark.integration


async def _signup(test_client, email: str, password: str = "testpass123") -> str:
    resp = await test_client.post(
        "/api/v1/auth/signup",
        json={"email": email, "password": password, "full_name": "Sweep Probe"},
    )
    if resp.status_code != 200:
        resp = await test_client.post(
            "/api/v1/auth/login", json={"email": email, "password": password}
        )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def probe_token(test_client):
    return await _signup(test_client, "sweep-probe-user@test.com")


@pytest.mark.asyncio
@pytest.mark.xfail(
    strict=True,
    reason="DEFECT: routers/campaigns.py:579 only rejects status=='completed'. "
    "An 'archived' campaign falls through to send_campaign_emails() and mails "
    "its whole audience while its status stays 'archived'.",
)
async def test_start_archived_campaign_must_not_send(
    test_client, test_db, probe_token, monkeypatch
):
    from apps.api.models.campaign import Campaign
    from apps.api.models.segment import Segment, SegmentMember
    from apps.api.models.site import Site
    from apps.api.models.user import User
    from apps.api.models.visitor import IdentifiedVisitor
    from apps.api.services.email_sender import EmailSender

    sent: list = []

    async def fake_send(self, to_email, subject, body_html, **kwargs):
        sent.append(to_email)
        return {"id": "fake", "status": 202}

    monkeypatch.setattr(EmailSender, "send", fake_send)

    site_id = "sweep_probe_archived"
    user = (
        await test_db.execute(
            select(User).where(User.email == "sweep-probe-user@test.com")
        )
    ).scalar_one()
    test_db.add(
        Site(site_id=site_id, user_id=user.id, name="Probe", url="https://probe.example.com")
    )
    await test_db.flush()

    segment = Segment(site_id=site_id, name="Probe seg", visitor_count=1)
    test_db.add(segment)
    await test_db.flush()

    suffix = uuidlib.uuid4().hex[:6]
    vid = f"probe-vid-{suffix}"
    test_db.add_all(
        [
            SegmentMember(segment_id=segment.id, visitor_id=vid, site_id=site_id),
            IdentifiedVisitor(
                visitor_id=vid,
                site_id=site_id,
                email=f"probe-{suffix}@test.com",
                full_name="Probe Person",
                resolution_provider="form_capture",
            ),
        ]
    )
    campaign = Campaign(
        site_id=site_id,
        segment_id=segment.id,
        name=f"Archived probe {suffix}",
        campaign_type="email",
        status="archived",
        plan={
            "touchpoints": [
                {"channel": "email", "step": 1, "subject": "Hi", "body": "Hello there."}
            ]
        },
    )
    test_db.add(campaign)
    await test_db.commit()

    resp = await test_client.post(
        f"/api/v1/campaigns/{site_id}/{campaign.id}/start", headers=_auth(probe_token)
    )

    # DESIRED: an archived campaign is not a startable campaign.
    assert resp.status_code == 409, (
        f"archived campaign accepted a start (HTTP {resp.status_code})"
    )
    assert sent == [], f"archived campaign sent mail to {sent}"


@pytest.mark.asyncio
@pytest.mark.xfail(
    strict=True,
    reason="DEFECT: routers/visitors.py manual_identify_visitor never checks "
    "visitor.do_not_resolve, so a site owner can write full PII for a visitor "
    "who sent GPC/DNT — the exact state /resolve refuses at visitors.py:949.",
)
async def test_manual_identify_must_respect_privacy_hold(
    test_client, test_db, probe_token
):
    from apps.api.models.site import Site
    from apps.api.models.user import User
    from apps.api.models.visitor import IdentifiedVisitor, Visitor

    site_id = "sweep_probe_dnr"
    user = (
        await test_db.execute(
            select(User).where(User.email == "sweep-probe-user@test.com")
        )
    ).scalar_one()
    test_db.add(
        Site(site_id=site_id, user_id=user.id, name="Probe", url="https://probe2.example.com")
    )
    await test_db.flush()

    suffix = uuidlib.uuid4().hex[:6]
    vid = f"dnr-vid-{suffix}"
    test_db.add(Visitor(visitor_id=vid, site_id=site_id, do_not_resolve=True))
    await test_db.commit()

    resp = await test_client.post(
        f"/api/v1/visitors/{site_id}/{vid}/identify",
        headers=_auth(probe_token),
        json={"email": f"dnr-{suffix}@test.com", "full_name": "Held Person"},
    )

    written = (
        await test_db.execute(
            select(IdentifiedVisitor).where(
                IdentifiedVisitor.site_id == site_id,
                IdentifiedVisitor.visitor_id == vid,
            )
        )
    ).scalar_one_or_none()

    # DESIRED: the privacy hold blocks the identity write, as /resolve does.
    assert resp.status_code >= 400, (
        f"identify accepted a do_not_resolve visitor (HTTP {resp.status_code})"
    )
    assert written is None, "identify wrote PII for a do_not_resolve visitor"
