"""Apollo.io provider mixin: company domain → contact."""

import time

import httpx
import structlog

from apps.api.config import settings
from apps.api.models.visitor import IdentifiedVisitor, Visitor
from apps.api.services.identity_providers.base import _http_retry

logger = structlog.get_logger()

# Documented People API Search endpoint. Apollo moved its REST base URL to
# `/api/v1` and renamed the verb `search` → `api_search`; the old
# `/v1/mixed_people/search` path is absent from the current OpenAPI spec
# (https://docs.apollo.io/openapi/apollo-rest-api.json). Filters are QUERY
# parameters — the spec declares no request body for this operation.
# Reference: https://docs.apollo.io/reference/people-api-search
APOLLO_PEOPLE_SEARCH_URL = "https://api.apollo.io/api/v1/mixed_people/api_search"

# Apollo never reveals a verified address for a person who is not already one of
# the account's saved contacts. Instead of the address — and instead of null —
# `email` carries this fixed placeholder for EVERY unrevealed person, while
# `email_status` still reads "verified". It is a non-empty string, so a
# truthiness check accepts it, and every Apollo hit would then be stored under,
# and deduped onto, the same fake key. Apollo's docs say to compare against the
# literal and treat a match as "no email available yet".
APOLLO_EMAIL_PLACEHOLDER = "email_not_unlocked@domain.com"
_APOLLO_PLACEHOLDER_LOCAL_PART = "email_not_unlocked"


def _apollo_real_email(person: dict) -> str | None:
    """Return the person's email only when it is a real address.

    None for the unrevealed placeholder, an empty string, a non-string, or a
    missing field (the current documented search shape only carries `has_email`).
    """
    email = person.get("email")
    if not isinstance(email, str):
        return None
    email = email.strip()
    if not email or "@" not in email:
        return None
    if email.lower().split("@", 1)[0] == _APOLLO_PLACEHOLDER_LOCAL_PART:
        return None
    return email


class ApolloMixin:
    async def _try_apollo(
        self, visitor: Visitor, company_domain: str
    ) -> IdentifiedVisitor | None:
        """Use Apollo.io to find contacts at a company domain."""
        start = time.monotonic()

        offset = await self._count_identified_for_domain(visitor.site_id, company_domain)
        data = await self._call_apollo_api(company_domain, offset=offset)
        success = data is not None

        elapsed_ms = int((time.monotonic() - start) * 1000)
        cost = 0.0  # People search is documented at 0 credits (docs.apollo.io/docs/api-pricing)
        await self._log_resolution(visitor, "apollo", success, cost, elapsed_ms)

        if data:
            return await self._save_identified(visitor, data, "apollo")
        return None

    @_http_retry
    async def _call_apollo_api(self, company_domain: str, offset: int = 0) -> dict | None:
        """Apollo people search by company domain — uses page cycling to avoid dedup.

        Retries up to 3× on transient errors (5xx, 429, timeouts).

        A hit whose `email` is the unrevealed placeholder (or absent) is a
        NO-MATCH: the person is not stored and never becomes a dedup key. The
        real address is a separate metered call (`people/match`, 1 credit) that
        this step deliberately does not make.
        """
        if not settings.apollo_enabled:
            return None
        # Apollo uses 1-based page numbers; offset 0→page 1, offset 1→page 2, etc.
        page = offset + 1
        if settings.mock_external_apis:
            # Deterministic per-domain/page fake so dev/tests/demo run keyless;
            # page cycling still yields a different contact per visitor.
            return {
                "email": f"mock.contact{page}@{company_domain}",
                "full_name": f"Mock Contact {page}",
                "city": "Mockville",
                "region": "CA",
                "country": "US",
                "confidence_score": 0.6,
            }
        if not settings.apollo_api_key:
            return None
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                APOLLO_PEOPLE_SEARCH_URL,
                headers={"X-Api-Key": settings.apollo_api_key},
                params={
                    "q_organization_domains_list[]": [company_domain],
                    "per_page": 1,
                    "page": page,
                },
            )
            if resp.status_code == 200:
                people = resp.json().get("people", [])
                if people:
                    p = people[0]
                    email = _apollo_real_email(p)
                    if email is None:
                        # Unrevealed person: a real answer, but not a contact.
                        logger.debug("apollo_email_not_unlocked", domain=company_domain)
                        return None
                    return {
                        "email": email,
                        "full_name": p.get("name"),
                        "city": p.get("city"),
                        "region": p.get("state"),
                        "country": p.get("country"),
                        "confidence_score": 0.6,
                    }
            elif resp.status_code == 404:
                logger.debug("apollo_no_match", domain=company_domain)
            else:
                logger.warning("apollo_api_error", status=resp.status_code)
                self._raise_if_transient(resp)
        return None
