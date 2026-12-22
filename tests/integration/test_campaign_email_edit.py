"""PATCH /campaigns/{site}/{campaign}/email, and reuse of launched edits.

Requires PostgreSQL + Redis (see TESTING.md).
"""

import pytest

from apps.api.agents import campaign_planner
from apps.api.services.campaign_email_edit import EDIT_KEY, past_edits_note
from tests.integration.test_campaign_start_beam import (
    _auth,
    _make_campaign,
    _mock_sender,
    _signup,
)

pytestmark = pytest.mark.integration

EMAIL = "email-edit-user@test.com"
EDIT = {"subject": "Quick question", "body": "Short and plain.", "note": "too formal"}


def _url(setup: dict, action: str) -> str:
    return f"/api/v1/campaigns/{setup['site_id']}/{setup['campaign_id']}/{action}"


@pytest.mark.asyncio
async def test_edit_is_sent_then_taught_to_planner_after_launch(
    test_client, test_db, monkeypatch
):
    token = await _signup(test_client, EMAIL)
    setup = await _make_campaign(test_db, site_id="email_edit_a", user_email=EMAIL)

    resp = await test_client.patch(_url(setup, "email"), json=EDIT, headers=_auth(token))
    assert resp.status_code == 200, resp.text
    assert resp.json()["plan"][EDIT_KEY]["ai_subject"] == "Hi {{first_name}}"

    # Still a draft: the owner has not committed to this copy yet.
    assert await past_edits_note(test_db, setup["site_id"]) == ""

    sent: list = []
    _mock_sender(monkeypatch, sent)
    resp = await test_client.post(_url(setup, "start"), headers=_auth(token))
    assert resp.status_code == 200, resp.text
    assert [m["subject"] for m in sent] == ["Quick question"]

    note = await campaign_planner.past_edits_note(test_db, setup["site_id"])
    assert "Short and plain." in note and "too formal" in note
    # Never leaks into another site's prompt.
    assert await past_edits_note(test_db, "some_other_site") == ""


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["approved", "active", "completed"])
async def test_only_drafts_are_editable(test_client, test_db, status):
    token = await _signup(test_client, EMAIL)
    setup = await _make_campaign(
        test_db, site_id="email_edit_b", user_email=EMAIL, status=status
    )
    resp = await test_client.patch(_url(setup, "email"), json=EDIT, headers=_auth(token))
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_other_users_cannot_edit(test_client, test_db):
    await _signup(test_client, EMAIL)
    setup = await _make_campaign(test_db, site_id="email_edit_c", user_email=EMAIL)
    stranger = await _signup(test_client, "email-edit-stranger@test.com")
    resp = await test_client.patch(
        _url(setup, "email"), json=EDIT, headers=_auth(stranger)
    )
    assert resp.status_code in (403, 404)


@pytest.mark.asyncio
async def test_campaign_without_email_returns_400(test_client, test_db):
    token = await _signup(test_client, EMAIL)
    setup = await _make_campaign(
        test_db, site_id="email_edit_d", user_email=EMAIL, campaign_type="social"
    )
    resp = await test_client.patch(_url(setup, "email"), json=EDIT, headers=_auth(token))
    assert resp.status_code == 400
