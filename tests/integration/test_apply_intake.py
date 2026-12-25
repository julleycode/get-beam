"""POST /demo/waitlist with the application form, and the admin list."""

import uuid

import pytest
from sqlalchemy import select

from apps.api.models.waitlist import WaitlistSignup

pytestmark = pytest.mark.integration

URL = "/api/v1/demo/waitlist"
FORM = {
    "email": "Ana@Shop.com",
    "site_url": "shop.com",
    "business_description": "We sell <b>mugs</b>",
    "use_case": "Follow up with visitors",
    "monthly_visitors": "1k_10k",
    "role": "founder",
    "company_size": "2_10",
    "x_handle": "@ana",
    "plan_interest": "pro",
}


@pytest.fixture(autouse=True)
def _mock_email(monkeypatch):
    sent: list[dict] = []

    async def _send(self, **kwargs):
        sent.append(kwargs)
        return {}

    monkeypatch.setattr("apps.api.services.email_sender.EmailSender.send", _send)
    from apps.api.services.rate_limiter import limiter

    monkeypatch.setattr(limiter, "enabled", False)
    return sent


async def _row(test_db, email="ana@shop.com") -> WaitlistSignup | None:
    test_db.expire_all()
    return (
        await test_db.execute(select(WaitlistSignup).where(WaitlistSignup.email == email))
    ).scalar_one_or_none()


async def test_application_is_stored_clean(test_client, test_db):
    assert (await test_client.post(URL, json=FORM)).json() == {"status": "ok"}
    row = await _row(test_db)
    assert row.status == "pending"
    assert row.site_url == "https://shop.com"
    assert "<" not in row.business_description
    assert (row.monthly_visitors, row.role, row.company_size) == ("1k_10k", "founder", "2_10")
    assert (row.x_handle, row.plan_interest) == ("ana", "pro")
    assert row.applied_at is not None


async def test_repeat_fills_blanks_but_never_overwrites(test_client, test_db):
    await test_client.post(URL, json={"email": "ana@shop.com"})
    assert (await _row(test_db)).applied_at is None  # email alone is not an application
    await test_client.post(URL, json=FORM)
    first = (await _row(test_db)).applied_at
    await test_client.post(URL, json={**FORM, "role": "agency", "use_case": "hijacked"})
    row = await _row(test_db)
    assert (row.role, row.use_case) == ("founder", "Follow up with visitors")
    assert row.applied_at == first


async def test_bad_values_are_dropped_not_fatal(test_client, test_db):
    body = {**FORM, "role": "king", "site_url": "javascript:alert(1)", "use_case": "x" * 5000}
    assert (await test_client.post(URL, json=body)).json() == {"status": "ok"}
    row = await _row(test_db)
    assert row.role is None and row.site_url is None
    assert len(row.use_case) == 1000


@pytest.mark.parametrize(
    "raw, stored",
    [
        ("example.com/a", "https://example.com/a"),
        ("example.com:8080", "https://example.com:8080"),
        ("HTTP://example.com", "HTTP://example.com"),
        ("data:text/html,x", None),
        ("java\nscript:alert(1)", None),
        ("https://", None),
        ("https://[bad", None),
        ("a" * 3000, None),
    ],
)
def test_site_url_cleaning(raw, stored):
    from apps.api.routers.demo import _clean_site_url

    assert _clean_site_url(raw) == stored


async def test_admin_email_escapes_applicant_text(test_client, _mock_email):
    await test_client.post(URL, json={**FORM, "site_url": 'https://x.com/"><img src=x>'})
    admin = _mock_email[-1]["body_html"]
    assert "<img" not in admin and "founder" in admin


async def test_a_failed_save_is_reported(test_client, monkeypatch, _mock_email):
    def _boom():
        raise RuntimeError("db down")

    monkeypatch.setattr("apps.api.routers.demo.async_session", _boom)
    assert (await test_client.post(URL, json=FORM)).json() == {"status": "error"}
    assert _mock_email == []


async def test_admin_sees_the_application(test_client, test_db):
    from apps.api.dependencies import require_admin
    from apps.api.main import app

    await test_client.post(URL, json=FORM)
    app.dependency_overrides[require_admin] = lambda: None
    try:
        signup = (await test_client.get("/api/v1/waitlist/")).json()["signups"][0]
    finally:
        app.dependency_overrides.pop(require_admin)
    assert signup["use_case"] == "Follow up with visitors"
    assert signup["plan_interest"] == "pro" and signup["applied_at"]


async def test_invite_gate_opens_on_the_approved_email(test_db):
    from apps.api.dependencies import _is_email_allowlisted

    test_db.add(WaitlistSignup(id=uuid.uuid4(), email="ok@shop.com", status="approved"))
    test_db.add(WaitlistSignup(id=uuid.uuid4(), email="wait@shop.com", status="pending"))
    await test_db.commit()
    assert await _is_email_allowlisted(test_db, "OK@shop.com")
    assert not await _is_email_allowlisted(test_db, "wait@shop.com")
    assert not await _is_email_allowlisted(test_db, "new@shop.com")
