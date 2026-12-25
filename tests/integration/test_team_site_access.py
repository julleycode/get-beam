"""Integration tests — shared site access via team membership.

Covers plan §6 scenarios 1, 3, 4, 5, 9:
1.  invite -> accept -> access (member write OK; viewer GET 200 / write 404)
3.  no-leak posture (stranger 404 byte-equal to a nonexistent site; viewer and
    member both 404 on all three owner-only endpoints)
4.  owner-downgrade lockout (lapsed period suspends access; restore revives it;
    the row itself is untouched)
5.  quota charges the OWNER (member-triggered resolve increments the owner's
    monthly count, never the member's)
9.  GET /sites returns the union with correct roles, own sites first

Requires: PostgreSQL running locally (docker-compose, localhost:5433).
"""

import uuid as uuidlib
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _team_seats_on(monkeypatch):
    from apps.api.config import settings

    monkeypatch.setattr(settings, "team_seats_enabled", True)


async def _signup(test_client, email: str) -> str:
    resp = await test_client.post(
        "/api/v1/auth/signup",
        json={"email": email, "password": "testpass123", "full_name": "Access Tester"},
    )
    if resp.status_code != 200:
        resp = await test_client.post(
            "/api/v1/auth/login", json={"email": email, "password": "testpass123"}
        )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _mk_user(test_client, test_db, label: str, plan: str = "free"):
    from apps.api.models.user import User

    email = f"{label}-{uuidlib.uuid4().hex[:8]}@test.com"
    token = await _signup(test_client, email)
    user = (
        await test_db.execute(select(User).where(User.email == email))
    ).scalar_one()
    user.plan = plan
    if plan != "free":
        user.current_period_end = datetime.now(timezone.utc) + timedelta(days=30)
    await test_db.commit()
    await test_db.refresh(user)
    return token, user, email


async def _mk_site(test_db, user_id, label: str) -> str:
    from apps.api.models.site import Site

    site_id = f"{label}_{uuidlib.uuid4().hex[:8]}"
    test_db.add(
        Site(site_id=site_id, user_id=user_id, name="Team Site", url=f"https://{label}.example.com")
    )
    await test_db.commit()
    return site_id


async def _share(test_client, owner_token, member_token, member_email, role):
    """Invite + accept, returning the team_members row id."""
    created = await test_client.post(
        "/api/v1/team/invites",
        json={"email": member_email, "role": role},
        headers=_auth(owner_token),
    )
    assert created.status_code == 201, created.text
    token_str = created.json()["accept_url"].rsplit("/", 1)[-1]
    accepted = await test_client.post(
        "/api/v1/team/accept", json={"token": token_str}, headers=_auth(member_token)
    )
    assert accepted.status_code == 200, accepted.text
    return uuidlib.UUID(created.json()["id"])


@pytest_asyncio.fixture
async def shared(test_client, test_db):
    """A Max owner with one site, shared with a member and a viewer."""
    owner_token, owner_user, _ = await _mk_user(test_client, test_db, "own", plan="max")
    site_id = await _mk_site(test_db, owner_user.id, "shared")

    member_token, member_user, member_email = await _mk_user(test_client, test_db, "mem")
    viewer_token, viewer_user, viewer_email = await _mk_user(test_client, test_db, "vwr")
    stranger_token, _stranger, _ = await _mk_user(test_client, test_db, "str")

    member_row = await _share(test_client, owner_token, member_token, member_email, "member")
    viewer_row = await _share(test_client, owner_token, viewer_token, viewer_email, "viewer")

    return {
        "owner_token": owner_token,
        "owner_user": owner_user,
        # Plain UUIDs too: a request through test_client commits on its own
        # session, which EXPIRES these ORM objects — touching .id afterwards
        # would trigger a sync lazy-load (MissingGreenlet).
        "owner_id": owner_user.id,
        "member_id": member_user.id,
        "site_id": site_id,
        "member_token": member_token,
        "member_user": member_user,
        "member_row": member_row,
        "viewer_token": viewer_token,
        "viewer_row": viewer_row,
        "stranger_token": stranger_token,
    }


class TestSharedAccess:
    @pytest.mark.asyncio
    async def test_member_can_read_and_write(self, test_client, shared):
        got = await test_client.get(
            f"/api/v1/sites/{shared['site_id']}", headers=_auth(shared["member_token"])
        )
        assert got.status_code == 200
        assert got.json()["role"] == "member"

        patched = await test_client.patch(
            f"/api/v1/sites/{shared['site_id']}",
            json={"description": "edited by member"},
            headers=_auth(shared["member_token"]),
        )
        assert patched.status_code == 200, patched.text
        assert patched.json()["description"] == "edited by member"

    @pytest.mark.asyncio
    async def test_viewer_reads_but_cannot_write(self, test_client, shared):
        got = await test_client.get(
            f"/api/v1/sites/{shared['site_id']}", headers=_auth(shared["viewer_token"])
        )
        assert got.status_code == 200
        assert got.json()["role"] == "viewer"

        stats = await test_client.get(
            f"/api/v1/visitors/{shared['site_id']}/stats",
            headers=_auth(shared["viewer_token"]),
        )
        assert stats.status_code == 200

        patched = await test_client.patch(
            f"/api/v1/sites/{shared['site_id']}",
            json={"description": "viewer should not do this"},
            headers=_auth(shared["viewer_token"]),
        )
        assert patched.status_code == 404

    @pytest.mark.asyncio
    async def test_member_cannot_flip_coop_consent(self, test_client, shared):
        """Legal acceptance is owner-only even for a full member."""
        resp = await test_client.patch(
            f"/api/v1/sites/{shared['site_id']}",
            json={"contribution_enabled": False},
            headers=_auth(shared["member_token"]),
        )
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_member_cannot_flip_engage_learning_consent(
        self, test_client, test_db, shared
    ):
        """Same rule for the engage pooling opt-in; the owner still can."""
        from apps.api.models.site import Site

        async def _patch(who: str, enabled: bool):
            return await test_client.patch(
                f"/api/v1/sites/{shared['site_id']}",
                json={"engage_learning_contribution_enabled": enabled},
                headers=_auth(shared[f"{who}_token"]),
            )

        async def _stored() -> Site:
            await test_db.rollback()
            return (
                await test_db.execute(
                    select(Site)
                    .where(Site.site_id == shared["site_id"])
                    .execution_options(populate_existing=True)
                )
            ).scalar_one()

        assert (await _patch("member", True)).status_code == 404
        assert (await _stored()).engage_learning_contribution_enabled is False

        resp = await _patch("owner", True)
        assert resp.status_code == 200
        assert resp.json()["engage_learning_contribution_enabled"] is True
        site = await _stored()
        assert site.engage_learning_contribution_enabled is True
        assert not site.contribution_enabled
        assert not site.benchmark_contribution_enabled


class TestNoLeakPosture:
    @pytest.mark.asyncio
    async def test_stranger_404_is_byte_equal_to_nonexistent_site(
        self, test_client, shared
    ):
        real = await test_client.get(
            f"/api/v1/sites/{shared['site_id']}", headers=_auth(shared["stranger_token"])
        )
        fake = await test_client.get(
            "/api/v1/sites/site_does_not_exist", headers=_auth(shared["stranger_token"])
        )
        assert real.status_code == fake.status_code == 404
        assert real.content == fake.content

    @pytest.mark.asyncio
    @pytest.mark.parametrize("who", ["member_token", "viewer_token"])
    async def test_owner_only_endpoints_404_for_shared_roles(
        self, test_client, test_db, shared, who
    ):
        from apps.api.models.site import Site

        site_id = shared["site_id"]
        headers = _auth(shared[who])

        rotate = await test_client.post(
            f"/api/v1/outcomes/{site_id}/webhook-secret", headers=headers
        )
        assert rotate.status_code == 404

        clear = await test_client.post(
            f"/api/v1/visitors/{site_id}/some-visitor/clear-privacy-hold", headers=headers
        )
        assert clear.status_code == 404

        deleted = await test_client.delete(f"/api/v1/sites/{site_id}", headers=headers)
        assert deleted.status_code == 404

        # The site is still there — no owner-only action leaked through.
        still = (
            await test_db.execute(select(Site).where(Site.site_id == site_id))
        ).scalar_one_or_none()
        assert still is not None

    @pytest.mark.asyncio
    async def test_owner_can_rotate_webhook_secret(self, test_client, shared):
        resp = await test_client.post(
            f"/api/v1/outcomes/{shared['site_id']}/webhook-secret",
            headers=_auth(shared["owner_token"]),
        )
        assert resp.status_code == 200
        assert resp.json()["secret"]


class TestOwnerDowngradeLockout:
    @pytest.mark.asyncio
    async def test_lapsed_owner_period_suspends_then_restores_access(
        self, test_client, test_db, shared
    ):
        from apps.api.models.team_member import TeamMember
        from apps.api.models.user import User

        owner = (
            await test_db.execute(
                select(User).where(User.id == shared["owner_id"])
            )
        ).scalar_one()
        site_id = shared["site_id"]
        headers = _auth(shared["member_token"])

        assert (await test_client.get(f"/api/v1/sites/{site_id}", headers=headers)).status_code == 200

        owner.current_period_end = datetime.now(timezone.utc) - timedelta(days=3)
        await test_db.commit()

        assert (await test_client.get(f"/api/v1/sites/{site_id}", headers=headers)).status_code == 404
        listed = await test_client.get("/api/v1/sites/", headers=headers)
        assert listed.status_code == 200
        assert site_id not in [s["site_id"] for s in listed.json()]

        # The membership row itself is untouched — suspension, not deletion.
        row = (
            await test_db.execute(
                select(TeamMember).where(TeamMember.id == shared["member_row"])
            )
        ).scalar_one()
        assert row.status == "active"

        owner.current_period_end = datetime.now(timezone.utc) + timedelta(days=30)
        await test_db.commit()
        assert (await test_client.get(f"/api/v1/sites/{site_id}", headers=headers)).status_code == 200


class TestRevokeEndsAccess:
    @pytest.mark.asyncio
    async def test_revoke_removes_access_immediately(self, test_client, shared):
        site_id = shared["site_id"]
        headers = _auth(shared["member_token"])
        assert (await test_client.get(f"/api/v1/sites/{site_id}", headers=headers)).status_code == 200

        resp = await test_client.delete(
            f"/api/v1/team/members/{shared['member_row']}",
            headers=_auth(shared["owner_token"]),
        )
        assert resp.status_code == 204
        assert (await test_client.get(f"/api/v1/sites/{site_id}", headers=headers)).status_code == 404


class TestSiteListingUnion:
    @pytest.mark.asyncio
    async def test_list_sites_returns_union_own_first(
        self, test_client, test_db, shared
    ):
        member_own = await _mk_site(test_db, shared["member_user"].id, "mine")

        listed = await test_client.get(
            "/api/v1/sites/", headers=_auth(shared["member_token"])
        )
        assert listed.status_code == 200
        rows = listed.json()
        ids = [r["site_id"] for r in rows]
        assert set(ids) == {member_own, shared["site_id"]}
        # Own sites come first.
        assert ids[0] == member_own
        by_id = {r["site_id"]: r["role"] for r in rows}
        assert by_id[member_own] == "owner"
        assert by_id[shared["site_id"]] == "member"

    @pytest.mark.asyncio
    async def test_dashboard_overview_includes_shared_site(self, test_client, shared):
        resp = await test_client.get(
            "/api/v1/dashboard/overview", headers=_auth(shared["member_token"])
        )
        assert resp.status_code == 200, resp.text
        ids = [s["site_id"] for s in resp.json()["sites"]]
        assert shared["site_id"] in ids


class _FakeResolver:
    """Marks the visitor identified and persists an IdentifiedVisitor, like a
    real provider hit. Mirrors tests/integration/test_privacy_hold_clear.py."""

    def __init__(self, db, redis_client=None):
        self.db = db

    async def resolve(self, visitor, source_agent_visit_id=None, force_retry=False):
        from apps.api.models.visitor import IdentifiedVisitor

        visitor.identity_status = "identified"
        iv = IdentifiedVisitor(
            site_id=visitor.site_id,
            visitor_id=visitor.visitor_id,
            email="found@acme.com",
            full_name="Found Person",
            resolution_provider="leadpipe",
            confidence_score=0.9,
        )
        self.db.add(iv)
        await self.db.commit()
        return iv


class _FakeEnricher:
    def __init__(self, db):
        self.db = db

    async def enrich_tier1(self, visitor, identified):
        return None


class TestQuotaChargesOwner:
    @pytest.mark.asyncio
    async def test_member_resolve_increments_owner_count_only(
        self, test_client, test_db, shared, monkeypatch
    ):
        from apps.api.models.user import User
        from apps.api.models.visitor import Visitor

        monkeypatch.setattr("apps.api.routers.visitors.IdentityResolver", _FakeResolver)
        monkeypatch.setattr("apps.api.routers.visitors.Enricher", _FakeEnricher)

        site_id = shared["site_id"]
        visitor_id = f"v-{uuidlib.uuid4().hex[:8]}"
        test_db.add(
            Visitor(
                site_id=site_id,
                visitor_id=visitor_id,
                first_seen=datetime.utcnow(),
                last_seen=datetime.utcnow(),
                pages_visited=[],
                ip_address="203.0.113.9",
                intent_score=95.0,
                identity_status="anonymous",
                enrichment_status="pending",
                do_not_resolve=False,
            )
        )
        await test_db.commit()

        owner_id = shared["owner_id"]
        member_id = shared["member_id"]
        owner_before = (
            await test_db.execute(
                select(User.monthly_identified_count).where(User.id == owner_id)
            )
        ).scalar_one() or 0

        resp = await test_client.post(
            f"/api/v1/visitors/{site_id}/{visitor_id}/resolve",
            headers=_auth(shared["member_token"]),
        )
        assert resp.status_code == 200, resp.text

        test_db.expire_all()
        owner_after = (
            await test_db.execute(
                select(User.monthly_identified_count).where(User.id == owner_id)
            )
        ).scalar_one()
        member_after = (
            await test_db.execute(
                select(User.monthly_identified_count).where(User.id == member_id)
            )
        ).scalar_one()

        # The owner pays for the lookup a member triggered; the member's own
        # counter must never move.
        assert owner_after == owner_before + 1
        assert member_after == 0
