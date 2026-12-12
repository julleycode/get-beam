"""Apollo + Hunter provider mixins: documented endpoint, placeholder no-match, mock mode.

Apollo's people search never reveals a verified address for someone who is not
already a saved contact — `email` is the fixed placeholder
`email_not_unlocked@domain.com` with `email_status: "verified"`. It is a
non-empty string, so `if p.get("email")` accepted it and every Apollo hit was
stored under, and deduped onto, the same fake key.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

import apps.api.main  # noqa: F401  (register ORM mappers before mixin import)
from apps.api.config import settings
from apps.api.services.identity_providers.apollo import (
    APOLLO_EMAIL_PLACEHOLDER,
    APOLLO_PEOPLE_SEARCH_URL,
    ApolloMixin,
)
from apps.api.services.identity_providers.base import HttpRetryMixin
from apps.api.services.identity_providers.hunter import HunterMixin

pytestmark = pytest.mark.unit


class _Apollo(ApolloMixin, HttpRetryMixin):
    pass


class _Hunter(HunterMixin, HttpRetryMixin):
    pass


def _client_returning(response):
    client = AsyncMock()
    client.post = AsyncMock(return_value=response)
    client.get = AsyncMock(return_value=response)
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=client)
    cm.__aexit__ = AsyncMock(return_value=False)
    return client, cm


def _json_response(payload: dict, status: int = 200) -> httpx.Response:
    return httpx.Response(
        status, json=payload, request=httpx.Request("POST", APOLLO_PEOPLE_SEARCH_URL)
    )


# A search hit for a person who is NOT one of the account's contacts — exactly
# what Apollo returns today: the placeholder plus email_status "verified".
UNREVEALED_PERSON = {
    "id": "67bdafd0c3a4c50001bbd7c2",
    "first_name": "Andrew",
    "last_name_obfuscated": "Hu***n",
    "name": "Andrew Huberman",
    "title": "Professor",
    "email": APOLLO_EMAIL_PLACEHOLDER,
    "email_status": "verified",
    "has_email": True,
    "city": "San Francisco",
    "state": "California",
    "country": "United States",
    "organization": {"name": "Scicomm Media"},
}

APOLLO_CLIENT = "apps.api.services.identity_providers.apollo.httpx.AsyncClient"
HUNTER_CLIENT = "apps.api.services.identity_providers.hunter.httpx.AsyncClient"


@pytest.fixture
def live_apollo(monkeypatch):
    """Key + toggle ON, mock OFF — regardless of the developer's .env."""
    monkeypatch.setattr(settings, "apollo_enabled", True, raising=False)
    monkeypatch.setattr(settings, "apollo_api_key", "test-key", raising=False)
    monkeypatch.setattr(settings, "mock_external_apis", False, raising=False)


@pytest.mark.asyncio
@pytest.mark.usefixtures("live_apollo")
class TestApolloPlaceholderIsNoMatch:
    async def _search(self, payload, offset=0):
        client, cm = _client_returning(_json_response(payload))
        with patch(APOLLO_CLIENT, return_value=cm):
            result = await _Apollo()._call_apollo_api("acme.com", offset=offset)
        return result, client

    async def test_placeholder_email_is_a_no_match(self):
        result, _ = await self._search({"people": [UNREVEALED_PERSON]})
        assert result is None

    async def test_placeholder_is_rejected_regardless_of_case(self):
        person = {**UNREVEALED_PERSON, "email": "Email_Not_Unlocked@Domain.com"}
        result, _ = await self._search({"people": [person]})
        assert result is None

    async def test_person_without_email_field_is_a_no_match(self):
        """The documented search shape carries only `has_email`, never `email`."""
        person = {k: v for k, v in UNREVEALED_PERSON.items() if k not in ("email", "email_status")}
        result, _ = await self._search({"people": [person]})
        assert result is None

    async def test_real_address_is_returned(self):
        """A person who IS already a contact comes back with the real address."""
        person = {**UNREVEALED_PERSON, "email": "andrew@acme.com"}
        result, _ = await self._search({"people": [person]})
        assert result == {
            "email": "andrew@acme.com",
            "full_name": "Andrew Huberman",
            "city": "San Francisco",
            "region": "California",
            "country": "United States",
            "confidence_score": 0.6,
        }

    async def test_empty_people_is_a_no_match(self):
        result, _ = await self._search({"people": []})
        assert result is None


@pytest.mark.asyncio
@pytest.mark.usefixtures("live_apollo")
class TestApolloDocumentedEndpoint:
    async def test_posts_to_api_search_with_query_params(self):
        client, cm = _client_returning(_json_response({"people": []}))
        with patch(APOLLO_CLIENT, return_value=cm):
            await _Apollo()._call_apollo_api("acme.com", offset=2)
        assert client.post.await_args.args[0] == "https://api.apollo.io/api/v1/mixed_people/api_search"
        kwargs = client.post.await_args.kwargs
        assert kwargs["params"] == {
            "q_organization_domains_list[]": ["acme.com"],
            "per_page": 1,
            "page": 3,  # offset 2 → 1-based page 3: page cycling preserved
        }
        assert "json" not in kwargs, "api_search takes query parameters, not a JSON body"
        assert kwargs["headers"] == {"X-Api-Key": "test-key"}


@pytest.mark.asyncio
class TestMockMode:
    async def test_apollo_mock_is_deterministic_and_keyless(self, monkeypatch):
        monkeypatch.setattr(settings, "apollo_enabled", True, raising=False)
        monkeypatch.setattr(settings, "apollo_api_key", "", raising=False)  # keyless on purpose
        monkeypatch.setattr(settings, "mock_external_apis", True, raising=False)
        with patch(APOLLO_CLIENT) as client:
            first = await _Apollo()._call_apollo_api("acme.com", offset=0)
            again = await _Apollo()._call_apollo_api("acme.com", offset=0)
            other_page = await _Apollo()._call_apollo_api("acme.com", offset=1)
            client.assert_not_called()
        assert first == again
        assert first["email"].endswith("@acme.com")
        assert first["confidence_score"] == 0.6
        assert other_page["email"] != first["email"], "offset cycling must still vary the contact"

    async def test_hunter_mock_is_deterministic_and_keyless(self, monkeypatch):
        monkeypatch.setattr(settings, "hunter_enabled", True, raising=False)
        monkeypatch.setattr(settings, "hunter_api_key", "", raising=False)  # keyless on purpose
        monkeypatch.setattr(settings, "mock_external_apis", True, raising=False)
        with patch(HUNTER_CLIENT) as client:
            first = await _Hunter()._call_hunter_api("acme.com", offset=0)
            again = await _Hunter()._call_hunter_api("acme.com", offset=0)
            other = await _Hunter()._call_hunter_api("acme.com", offset=1)
            client.assert_not_called()
        assert first == again
        assert first["email"].endswith("@acme.com")
        assert first["confidence_score"] == 0.5
        assert other["email"] != first["email"]

    async def test_disabled_provider_stays_off_in_mock_mode(self, monkeypatch):
        monkeypatch.setattr(settings, "mock_external_apis", True, raising=False)
        monkeypatch.setattr(settings, "apollo_enabled", False, raising=False)
        monkeypatch.setattr(settings, "hunter_enabled", False, raising=False)
        assert await _Apollo()._call_apollo_api("acme.com") is None
        assert await _Hunter()._call_hunter_api("acme.com") is None

    async def test_keyless_without_mock_still_short_circuits(self, monkeypatch):
        monkeypatch.setattr(settings, "mock_external_apis", False, raising=False)
        monkeypatch.setattr(settings, "apollo_enabled", True, raising=False)
        monkeypatch.setattr(settings, "apollo_api_key", "", raising=False)
        monkeypatch.setattr(settings, "hunter_enabled", True, raising=False)
        monkeypatch.setattr(settings, "hunter_api_key", "", raising=False)
        with patch(APOLLO_CLIENT) as a, patch(HUNTER_CLIENT) as h:
            assert await _Apollo()._call_apollo_api("acme.com") is None
            assert await _Hunter()._call_hunter_api("acme.com") is None
            a.assert_not_called()
            h.assert_not_called()
