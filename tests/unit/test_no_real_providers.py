"""The suite must not be able to reach a real provider, whatever keys are present."""

import httpx
import pytest

from apps.api.config import settings
from apps.api.services.email_sender import EmailSender

pytestmark = pytest.mark.unit


async def test_email_sender_cannot_reach_sendgrid(monkeypatch):
    assert settings.sendgrid_api_key == ""
    # Even with a key and mock mode off, i.e. the worst developer machine.
    monkeypatch.setattr(settings, "sendgrid_api_key", "a-real-key")
    monkeypatch.setattr(settings, "mock_external_apis", False)
    with pytest.raises(httpx.ConnectError, match="may not call api.sendgrid.com"):
        await EmailSender().send("someone@example.com", "subject", "<p>body</p>")


def test_sync_client_is_blocked_too():
    with pytest.raises(httpx.ConnectError, match="may not call example.com"):
        httpx.get("https://example.com")
