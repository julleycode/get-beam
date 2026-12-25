"""A browser claiming "this visitor typed this email" is not proof.

Every test posts to the real public ingest endpoint the way a stranger with curl
would, then runs the real sweep.
"""

import uuid
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy import func, select

from apps.api.config import settings
from apps.api.dependencies import get_current_user
from apps.api.main import app
from apps.api.models.beam_identity import BeamIdentityNode
from apps.api.models.site import Site
from apps.api.models.user import User
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.models.visitor_email import VisitorEmail
from apps.api.services.identity_classification import is_emailable_identity
from apps.api.services.resolution_runner import run_resolution_for_site
from apps.api.services.usage_limits import get_identify_usage

pytestmark = pytest.mark.integration

SITE = "site_capture"
EMAIL = "victim@example.com"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"


@pytest_asyncio.fixture
async def owner(test_db, monkeypatch):
    monkeypatch.setattr(settings, "browser_capture_review_enabled", True)

    async def _ok(_email):
        return True, None

    monkeypatch.setattr("apps.api.services.email_validator.validate_email", _ok)
    user = User(id=uuid.uuid4(), email="owner@example.com", plan="pro")
    test_db.add(user)
    await test_db.flush()
    test_db.add(Site(site_id=SITE, user_id=user.id, name="S", url="https://s.example.com"))
    await test_db.commit()
    user_id = user.id

    async def _me():
        # Fresh each time: the sweep expires whatever this session had loaded.
        return (await test_db.execute(select(User).where(User.id == user_id))).scalar_one()

    app.dependency_overrides[get_current_user] = _me
    yield user_id
    app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def no_paid_calls(monkeypatch):
    async def _paid(*_a, **_k):
        raise AssertionError("a browser claim must not spend provider credits")

    for name in ("_enrich_pdl", "_enrich_apollo"):
        monkeypatch.setattr(f"apps.api.services.enricher.Enricher.{name}", _paid)


async def _post(client, vid: str, source: str = "form", email: str = EMAIL):
    resp = await client.post(
        "/api/v1/events/ingest",
        json={
            "site_id": SITE,
            "visitor_id": vid,
            "events": [
                {
                    "type": "form_email_capture",
                    "email": email,
                    "source": source,
                    "url": "https://s.example.com/",
                    "ts": datetime.now(timezone.utc).isoformat(),
                }
            ],
        },
        headers={"user-agent": UA},
    )
    assert resp.status_code < 300, resp.text


async def _sweep(db, vid: str):
    """Put the visitor in front of the resolution sweep, run it, reload."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    visitor = (
        await db.execute(select(Visitor).where(Visitor.visitor_id == vid))
    ).scalar_one_or_none()
    if visitor is None:
        visitor = Visitor(site_id=SITE, visitor_id=vid, first_seen=now, last_seen=now)
        db.add(visitor)
    visitor.intent_score = 90
    visitor.fingerprint = f"fp2_{vid}"
    await db.commit()
    site = (await db.execute(select(Site).where(Site.site_id == SITE))).scalar_one()
    await run_resolution_for_site(db, site)
    db.expire_all()
    status = (
        await db.execute(select(Visitor.identity_status).where(Visitor.visitor_id == vid))
    ).scalar_one()
    row = (
        await db.execute(select(IdentifiedVisitor).where(IdentifiedVisitor.visitor_id == vid))
    ).scalar_one_or_none()
    return status, row


async def _graph_rows(db) -> int:
    return (await db.execute(select(func.count()).select_from(BeamIdentityNode))).scalar_one()


async def _usage(db, user_id) -> int:
    return (
        await db.execute(select(User.monthly_identified_count).where(User.id == user_id))
    ).scalar_one()


@pytest.mark.parametrize("source", ["form", "email_click", "manual", "utm"])
async def test_a_claim_waits_for_review_whatever_it_calls_itself(
    test_client, test_db, owner, no_paid_calls, source
):
    await _post(test_client, "v1", source)
    for _ in range(3):  # sweeps keep passing over it; nothing accrues
        status, row = await _sweep(test_db, "v1")
    assert status == "candidate"
    assert row.email == EMAIL  # still visible to the owner
    assert not is_emailable_identity(row.resolution_provider)
    assert await _graph_rows(test_db) == 0
    assert await get_identify_usage(test_db, SITE) == 0
    assert not await _usage(test_db, owner)


async def test_repeating_the_claim_proves_nothing(test_client, test_db, owner, no_paid_calls):
    await _post(test_client, "v1")
    await _sweep(test_db, "v1")
    await _post(test_client, "v1", "email_click")
    status, row = await _sweep(test_db, "v1")
    assert (status, row.resolution_provider) == ("candidate", "browser_capture")


async def test_it_is_left_out_of_every_export(test_client, test_db, owner):
    from apps.api.models.segment import Segment, SegmentMember
    from apps.api.services.csv_exporter import _get_segment_visitors

    await _post(test_client, "v1")
    await _sweep(test_db, "v1")
    segment = Segment(site_id=SITE, name="All")
    test_db.add(segment)
    await test_db.flush()
    test_db.add(SegmentMember(segment_id=segment.id, visitor_id="v1", site_id=SITE))
    segment_id = segment.id
    await test_db.commit()

    # One function feeds the CSV, the CRM push and the ad-audience push.
    assert list(await _get_segment_visitors(test_db, segment_id)) == []
    resp = await test_client.post(f"/api/v1/visitors/{SITE}/v1/confirm-candidate")
    assert resp.status_code == 200
    test_db.expire_all()
    assert len(await _get_segment_visitors(test_db, segment_id)) == 1


async def test_confirming_gives_it_everything_a_real_capture_has(test_client, test_db, owner):
    await _post(test_client, "v1")
    await _sweep(test_db, "v1")
    resp = await test_client.post(f"/api/v1/visitors/{SITE}/v1/enrich")
    assert resp.json()["status"] == "not_identified"

    resp = await test_client.post(f"/api/v1/visitors/{SITE}/v1/confirm-candidate")
    assert resp.json()["status"] == "identified"
    test_db.expire_all()
    row = (await test_db.execute(select(IdentifiedVisitor))).scalar_one()
    assert row.resolution_provider == "form_capture" and row.confirmed_at
    assert is_emailable_identity(row.resolution_provider)
    assert await _graph_rows(test_db) == 1
    assert await _usage(test_db, owner) == 1


async def test_rejecting_does_not_ask_again(test_client, test_db, owner):
    await _post(test_client, "v1")
    await _sweep(test_db, "v1")
    resp = await test_client.post(f"/api/v1/visitors/{SITE}/v1/reject-candidate")
    assert resp.json()["status"] == "anonymous"
    status, _ = await _sweep(test_db, "v1")
    assert status != "candidate"
    assert await _graph_rows(test_db) == 0


async def test_an_email_link_token_still_identifies_on_its_own(
    test_client, test_db, owner, monkeypatch
):
    """The token was minted and decrypted by the server, even if a browser had
    claimed the same address first."""
    monkeypatch.setattr("apps.api.routers.events.decode_bid", lambda _bid: EMAIL)
    await _post(test_client, "v1")
    await test_client.post(
        "/api/v1/events/ingest",
        json={
            "site_id": SITE,
            "visitor_id": "v1",
            "events": [
                {
                    "type": "utm_identify",
                    "bid": "token",
                    "url": "https://s.example.com/",
                    "ts": datetime.now(timezone.utc).isoformat(),
                }
            ],
        },
        headers={"user-agent": UA},
    )
    rows = (await test_db.execute(select(VisitorEmail))).scalars().all()
    assert [r.server_verified for r in rows] == [True]
    status, row = await _sweep(test_db, "v1")
    assert (status, row.resolution_provider) == ("identified", "form_capture")


async def test_with_the_flag_off_nothing_changes(test_client, test_db, owner, monkeypatch):
    monkeypatch.setattr(settings, "browser_capture_review_enabled", False)
    await _post(test_client, "v1")
    status, row = await _sweep(test_db, "v1")
    assert (status, row.resolution_provider) == ("identified", "form_capture")
    assert await _graph_rows(test_db) == 1
