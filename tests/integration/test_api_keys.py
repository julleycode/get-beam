"""BYOK api-key contract: which providers can be stored, and the full-BYOK gate.

Requires: PostgreSQL running locally (via docker-compose).
"""

import uuid as uuidlib

import pytest
import pytest_asyncio
from sqlalchemy import select

from apps.api.services.usage_limits import BYOK_REQUIRED_PROVIDERS, is_full_byok

pytestmark = pytest.mark.integration


@pytest_asyncio.fixture
async def owner(test_client, test_db):
    from apps.api.models.user import User

    email = f"keys-{uuidlib.uuid4().hex[:8]}@test.com"
    resp = await test_client.post(
        "/api/v1/auth/signup",
        json={"email": email, "password": "testpass123", "full_name": "Key Tester"},
    )
    assert resp.status_code == 200, resp.text
    user = (await test_db.execute(select(User).where(User.email == email))).scalar_one()
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}
    return {"user_id": user.id, "headers": headers}


async def _store(test_db, user_id, providers) -> None:
    """Insert rows directly: the POST endpoint probes the real provider."""
    from apps.api.models.api_key import UserApiKey

    for provider in providers:
        test_db.add(
            UserApiKey(
                user_id=user_id,
                provider=provider,
                encrypted_key="x",
                key_hint="...test",
                is_valid=True,
            )
        )
    await test_db.commit()


class TestSaveApiKey:
    async def test_proxycurl_is_rejected(self, test_client, owner):
        resp = await test_client.post(
            "/api/v1/api-keys/",
            json={"provider": "proxycurl", "api_key": "k" * 20},
            headers=owner["headers"],
        )
        assert resp.status_code == 400, resp.text
        assert "proxycurl" not in resp.json()["detail"]

    async def test_living_provider_is_stored(self, test_client, owner, monkeypatch):
        async def fake_test_key(provider, api_key):
            return True

        monkeypatch.setattr("apps.api.routers.api_keys._test_key", fake_test_key)
        resp = await test_client.post(
            "/api/v1/api-keys/",
            json={"provider": "openrouter", "api_key": "k" * 20},
            headers=owner["headers"],
        )
        assert resp.status_code == 200, resp.text
        listed = await test_client.get("/api/v1/api-keys/", headers=owner["headers"])
        assert [k["provider"] for k in listed.json()] == ["openrouter"]


class TestFullByok:
    async def test_all_living_providers_qualify(self, test_db, owner):
        assert BYOK_REQUIRED_PROVIDERS == {
            "anthropic", "openrouter", "rb2b", "twitter", "facebook",
        }
        await _store(test_db, owner["user_id"], BYOK_REQUIRED_PROVIDERS)
        assert await is_full_byok(test_db, owner["user_id"]) is True

    async def test_one_missing_provider_does_not_qualify(self, test_db, owner):
        await _store(test_db, owner["user_id"], BYOK_REQUIRED_PROVIDERS - {"rb2b"})
        assert await is_full_byok(test_db, owner["user_id"]) is False

    async def test_stale_proxycurl_row_is_inert(self, test_client, test_db, owner):
        await _store(
            test_db, owner["user_id"], BYOK_REQUIRED_PROVIDERS | {"proxycurl"}
        )
        assert await is_full_byok(test_db, owner["user_id"]) is True
        listed = await test_client.get("/api/v1/api-keys/", headers=owner["headers"])
        assert listed.status_code == 200, listed.text
