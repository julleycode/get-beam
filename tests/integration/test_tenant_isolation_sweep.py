"""Every signed-in route that takes a site_id, called by people who must not get in.

The route list comes from the app itself, so a new endpoint is covered the day it is
added. A stranger is refused everywhere; a team viewer is refused every write; a
member is refused what only the owner may do.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from fastapi.routing import APIRoute
from sqlalchemy import select

from apps.api.config import settings
from apps.api.dependencies import get_current_user, require_admin

pytestmark = pytest.mark.integration

FLAGS = (
    "account_rollup_enabled",
    "ad_audiences_enabled",
    "ad_conversions_enabled",
    "ad_insights_enabled",
    "agent_concierge_qualification_enabled",
    "agent_detection_enabled",
    "agent_gateway_enabled",
    "company_facts_lookup_enabled",
    "email_verification_enabled",
    "email_verify_provider_enabled",
    "enrichment_extended_fields_enabled",
    "provider_phone_enabled",
    "reach_out_reasons_enabled",
    "closed_won_lookalikes_enabled",
    "cold_outbound_enabled",
    "company_exclusion_enabled",
    "enable_osint_scan",
    "engage_memory_enabled",
    "cta_types_enabled",
    "gtm_plan_enabled",
    "onsite_greeting_enabled",
    "site_analysis_enabled",
    "slack_approval_enabled",
    "team_seats_enabled",
    "tinyfish_enrichment_enabled",
)

# Valid bodies, so a refusal is the access check and not request validation.
_ID = "00000000-0000-0000-0000-000000000001"
_CSV = {"files": {"file": ("a.csv", b"email\na@b.com\n", "text/csv")}}
BODIES: dict[str, dict] = {
    "GET /api/v1/exports/{site_id}/{segment_id}": {"params": {"platform": "meta"}},
    "PATCH /api/v1/ad-insights/{site_id}/opportunities/{opportunity_id}": {"json": {"status": "new"}},
    "PATCH /api/v1/campaigns/{site_id}/{campaign_id}/email": {"json": {"subject": "s", "body": "b"}},
    "PATCH /api/v1/campaigns/{site_id}/{campaign_id}/status": {"json": {"status": "approved"}},
    "PATCH /api/v1/crm/{site_id}/connections/{provider}": {"json": {"field_mapping": {}}},
    "POST /api/v1/ads/{site_id}/closed-won/csv": {"json": {"csv": "email"}},
    "POST /api/v1/ads/{site_id}/closed-won/lookalike": {"json": {"provider": "meta", "country": "US"}},
    "POST /api/v1/ads/{site_id}/connections/{provider}/push": {"json": {"segment_id": _ID}},
    "POST /api/v1/campaigns/{site_id}/{campaign_id}/test-send": {"json": {"email": "a@example.com"}},
    "POST /api/v1/crm/{site_id}/connections/{provider}/push": {"json": {"segment_id": _ID}},
    "POST /api/v1/outcomes/{site_id}/goals": {"json": {"name": "g", "pattern": "/thanks"}},
    "POST /api/v1/sites/{site_id}/contacts-outbound": {
        "json": {
            "source": "my list",
            "postal_address": "1 Main Street, Town",
            "confirm_permission": True,
        }
    },
    "POST /api/v1/sites/{site_id}/contacts/import": _CSV,
    "POST /api/v1/sites/{site_id}/exclusions": {"json": {"domain": "x.com"}},
    "POST /api/v1/sites/{site_id}/exclusions/import": _CSV,
    "POST /api/v1/sites/{site_id}/known-contacts/upload": _CSV,
    "POST /api/v1/sites/{site_id}/shopify/connect": {"json": {"shop_domain": "x.myshopify.com"}},
    "POST /api/v1/sites/{site_id}/tracked-links": {
        "json": {"url": "https://iso.example.com", "emails": ["a@example.com"]}
    },
    "POST /api/v1/visitors/{site_id}/{visitor_id}/identify": {"json": {"email": "a@example.com"}},
    "PUT /api/v1/crm/{site_id}/connections/generic_webhook": {
        "json": {"webhook_url": "https://example.com/h", "secret": "longsecret"}
    },
    "PUT /api/v1/sites/{site_id}/analysis": {"json": {"profile": {}}},
}

OWNER_ONLY = {
    ("DELETE", "/api/v1/sites/{site_id}"),
    ("POST", "/api/v1/outcomes/{site_id}/webhook-secret"),
    ("POST", "/api/v1/visitors/{site_id}/{visitor_id}/clear-privacy-hold"),
    ("POST", "/api/v1/slack/{site_id}/connect"),
    ("DELETE", "/api/v1/slack/{site_id}/connection"),
}


def _signed_in(route: APIRoute) -> bool:
    """True for user routes. Admin routes answer 403 before any site is looked up."""
    calls, todo = set(), [route.dependant]
    while todo:
        dep = todo.pop()
        calls.add(dep.call)
        todo.extend(dep.dependencies)
    return get_current_user in calls and require_admin not in calls


def _site_routes() -> list[tuple[str, str]]:
    from apps.api.main import app

    return sorted(
        (method, route.path)
        for route in app.routes
        if isinstance(route, APIRoute) and "{site_id}" in route.path and _signed_in(route)
        for method in route.methods
    )


@pytest.fixture(autouse=True)
def _all_features_on(monkeypatch):
    for flag in FLAGS:
        monkeypatch.setattr(settings, flag, True)
    monkeypatch.setattr(settings, "shopify_api_key", "test-key")


async def _person(test_client, test_db, label):
    from apps.api.models.user import User

    email = f"{label}-{uuid.uuid4().hex[:8]}@test.com"
    resp = await test_client.post(
        "/api/v1/auth/signup",
        json={"email": email, "password": "testpass123", "full_name": label},
    )
    user = (await test_db.execute(select(User).where(User.email == email))).scalar_one()
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}, user


@pytest_asyncio.fixture
async def people(test_client, test_db):
    from apps.api.models.site import Site
    from apps.api.models.team_member import TeamMember

    headers, users = {}, {}
    for label in ("owner", "member", "viewer", "stranger"):
        headers[label], users[label] = await _person(test_client, test_db, label)
    users["owner"].plan = "max"
    users["owner"].current_period_end = datetime.now(timezone.utc) + timedelta(days=30)
    site_id = f"iso_{uuid.uuid4().hex[:8]}"
    test_db.add(
        Site(site_id=site_id, user_id=users["owner"].id, name="Iso", url="https://iso.example.com")
    )
    test_db.add_all(
        TeamMember(
            owner_user_id=users["owner"].id,
            member_user_id=users[role].id,
            email=users[role].email,
            role=role,
            status="active",
        )
        for role in ("member", "viewer")
    )
    await test_db.commit()
    return headers, site_id


async def _let_in(test_client, headers, site_id, routes) -> list[str]:
    """Routes that did anything other than answer "Site not found"."""
    bad = []
    for method, path in routes:
        url = path.replace("{site_id}", site_id)
        provider = "hubspot" if "/crm/" in path else "meta"
        url = url.replace("{platform}", "meta").replace("{provider}", provider)
        while "{" in url:
            url = url[: url.index("{")] + str(uuid.uuid4()) + url[url.index("}") + 1 :]
        body = BODIES.get(f"{method} {path}") or ({"json": {}} if method in ("POST", "PUT", "PATCH") else {})
        resp = await test_client.request(method, url, headers=headers, **body)
        if resp.status_code != 404 or resp.json().get("detail") != "Site not found":
            bad.append(f"{method} {path} -> {resp.status_code} {resp.text[:150]}")
    return bad


async def test_stranger_is_refused_everywhere(test_client, people):
    headers, site_id = people
    routes = _site_routes()
    assert len(routes) > 90
    bad = await _let_in(test_client, headers["stranger"], site_id, routes)
    assert not bad, "\n".join(bad)


async def test_viewer_is_refused_every_write(test_client, people):
    headers, site_id = people
    writes = [r for r in _site_routes() if r[0] != "GET"]
    bad = await _let_in(test_client, headers["viewer"], site_id, writes)
    assert not bad, "\n".join(bad)


async def test_member_is_refused_owner_only_actions(test_client, people):
    headers, site_id = people
    assert OWNER_ONLY <= set(_site_routes())
    bad = await _let_in(test_client, headers["member"], site_id, sorted(OWNER_ONLY))
    assert not bad, "\n".join(bad)


async def test_viewer_can_open_the_site(test_client, people):
    headers, site_id = people
    for path in ("sites", "gtm", "accounts", "campaigns", "visitors", "segments"):
        resp = await test_client.get(f"/api/v1/{path}/{site_id}", headers=headers["viewer"])
        assert resp.status_code == 200, f"{path}: {resp.text}"


async def test_flag_off_suspends_every_share(test_client, people, monkeypatch):
    headers, site_id = people
    monkeypatch.setattr(settings, "team_seats_enabled", False)
    for role in ("member", "viewer"):
        resp = await test_client.get(f"/api/v1/sites/{site_id}", headers=headers[role])
        assert resp.status_code == 404
    assert (await test_client.get("/api/v1/team", headers=headers["owner"])).status_code == 404


async def test_a_site_id_in_the_body_is_checked_too(test_client, people):
    """The sweep above only sees routes with the site in their path."""
    headers, site_id = people
    body = {"platform": "twitter", "site_id": site_id}
    for role in ("stranger", "viewer"):
        resp = await test_client.post(
            "/api/v1/engagement/track", headers=headers[role], json=body
        )
        assert resp.status_code == 404, role
    resp = await test_client.post(
        "/api/v1/engagement/track", headers=headers["member"], json=body
    )
    assert resp.status_code == 200
    resp = await test_client.post(
        "/api/v1/engagement/track",
        headers=headers["member"],
        json={**body, "draft_id": str(uuid.uuid4())},
    )
    assert resp.status_code == 404
