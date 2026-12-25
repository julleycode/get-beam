"""Integration tests — team seats API (invite / accept / manage).

Covers plan §6 scenarios 2, 6, 7, 8, 10:
- seat limits (5 live -> 6th 402 team_seat_limit_reached; pro/free owner ->
  402 team_seats_unavailable; pending occupies a seat; revoke frees one)
- accept edges (email mismatch 403, token reuse 404, expired 404, owner
  self-accept 400, self-invite 422, duplicate 409)
- revoke / remove / leave, and re-invite after revoke
- INVITE_ONLY interplay via the has_pending_team_invite helper
- GET /team shape, PATCH role, public preview valid/expired/missing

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
        json={"email": email, "password": "testpass123", "full_name": "Team Tester"},
    )
    if resp.status_code != 200:
        resp = await test_client.post(
            "/api/v1/auth/login", json={"email": email, "password": "testpass123"}
        )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _mk_user(test_client, test_db, label: str, plan: str = "max"):
    """Sign up a user and put them on `plan` with a live billing period."""
    from apps.api.models.user import User

    email = f"{label}-{uuidlib.uuid4().hex[:8]}@test.com"
    token = await _signup(test_client, email)
    user = (
        await test_db.execute(select(User).where(User.email == email))
    ).scalar_one()
    user.plan = plan
    user.current_period_end = datetime.now(timezone.utc) + timedelta(days=30)
    await test_db.commit()
    await test_db.refresh(user)
    return token, user, email


@pytest_asyncio.fixture
async def owner(test_client, test_db):
    token, user, email = await _mk_user(test_client, test_db, "owner", plan="max")
    return {"token": token, "user": user, "email": email}


@pytest_asyncio.fixture
async def teammate(test_client, test_db):
    token, user, email = await _mk_user(test_client, test_db, "mate", plan="free")
    return {"token": token, "user": user, "email": email}


async def _invite(test_client, token: str, email: str, role: str = "member"):
    return await test_client.post(
        "/api/v1/team/invites", json={"email": email, "role": role}, headers=_auth(token)
    )


class TestInviteSeatLimits:
    @pytest.mark.asyncio
    async def test_invite_creates_pending_seat(self, test_client, owner):
        resp = await _invite(test_client, owner["token"], "a@example.com")
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["status"] == "pending"
        assert body["role"] == "member"
        assert body["accept_url"] and "/team-invite/" in body["accept_url"]

        team = await test_client.get("/api/v1/team", headers=_auth(owner["token"]))
        assert team.status_code == 200
        assert team.json()["seats_used"] == 1
        assert team.json()["seat_limit"] == 5
        assert team.json()["plan"] == "max"

    @pytest.mark.asyncio
    async def test_email_is_lowercased(self, test_client, owner):
        resp = await _invite(test_client, owner["token"], "MiXeD@Example.COM")
        assert resp.status_code == 201
        assert resp.json()["email"] == "mixed@example.com"

    @pytest.mark.asyncio
    async def test_self_invite_422(self, test_client, owner):
        resp = await _invite(test_client, owner["token"], owner["email"].upper())
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_duplicate_live_invite_409(self, test_client, owner):
        assert (await _invite(test_client, owner["token"], "dup@example.com")).status_code == 201
        resp = await _invite(test_client, owner["token"], "DUP@example.com")
        assert resp.status_code == 409

    @pytest.mark.asyncio
    async def test_sixth_invite_hits_seat_limit_402(self, test_client, owner):
        for i in range(5):
            r = await _invite(test_client, owner["token"], f"s{i}@example.com")
            assert r.status_code == 201, r.text
        resp = await _invite(test_client, owner["token"], "s5@example.com")
        assert resp.status_code == 402
        detail = resp.json()["detail"]
        assert detail["code"] == "team_seat_limit_reached"
        assert detail["limit"] == 5
        assert detail["current_count"] == 5
        assert detail["upgrade_url"] == "/pricing"

    @pytest.mark.asyncio
    async def test_pro_owner_gets_seats_unavailable_402(self, test_client, test_db):
        token, _user, _email = await _mk_user(test_client, test_db, "pro", plan="pro")
        resp = await _invite(test_client, token, "x@example.com")
        assert resp.status_code == 402
        assert resp.json()["detail"]["code"] == "team_seats_unavailable"

    @pytest.mark.asyncio
    async def test_free_owner_gets_seats_unavailable_402(self, test_client, test_db):
        token, _user, _email = await _mk_user(test_client, test_db, "fr", plan="free")
        resp = await _invite(test_client, token, "x@example.com")
        assert resp.status_code == 402
        assert resp.json()["detail"]["code"] == "team_seats_unavailable"

    @pytest.mark.asyncio
    async def test_revoke_frees_a_seat_and_allows_reinvite(self, test_client, owner):
        created = await _invite(test_client, owner["token"], "gone@example.com")
        member_id = created.json()["id"]

        resp = await test_client.delete(
            f"/api/v1/team/members/{member_id}", headers=_auth(owner["token"])
        )
        assert resp.status_code == 204

        team = await test_client.get("/api/v1/team", headers=_auth(owner["token"]))
        assert team.json()["seats_used"] == 0

        # Re-invite the SAME address: the uniques are live-only, so this inserts.
        again = await _invite(test_client, owner["token"], "gone@example.com")
        assert again.status_code == 201


class TestAcceptFlow:
    @pytest.mark.asyncio
    async def test_accept_activates_and_burns_token(
        self, test_client, test_db, owner, teammate
    ):
        from apps.api.models.team_member import TeamMember

        created = await _invite(test_client, owner["token"], teammate["email"])
        token_str = created.json()["accept_url"].rsplit("/", 1)[-1]

        resp = await test_client.post(
            "/api/v1/team/accept",
            json={"token": token_str},
            headers=_auth(teammate["token"]),
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == "active"
        assert resp.json()["owner_email"] == owner["email"]

        row = (
            await test_db.execute(
                select(TeamMember).where(TeamMember.id == uuidlib.UUID(created.json()["id"]))
            )
        ).scalar_one()
        assert row.status == "active"
        assert row.invite_token is None
        assert row.member_user_id == teammate["user"].id

        # Token reuse -> 404 (single use).
        reuse = await test_client.post(
            "/api/v1/team/accept",
            json={"token": token_str},
            headers=_auth(teammate["token"]),
        )
        assert reuse.status_code == 404

    @pytest.mark.asyncio
    async def test_email_mismatch_403_leaves_row_pending(
        self, test_client, test_db, owner, teammate
    ):
        from apps.api.models.team_member import TeamMember

        created = await _invite(test_client, owner["token"], "someone-else@example.com")
        token_str = created.json()["accept_url"].rsplit("/", 1)[-1]

        resp = await test_client.post(
            "/api/v1/team/accept",
            json={"token": token_str},
            headers=_auth(teammate["token"]),
        )
        assert resp.status_code == 403
        detail = resp.json()["detail"]
        assert detail["code"] == "email_mismatch"
        assert detail["invited_email_masked"].endswith("@example.com")
        assert "someone-else@example.com" != detail["invited_email_masked"]

        row = (
            await test_db.execute(
                select(TeamMember).where(TeamMember.id == uuidlib.UUID(created.json()["id"]))
            )
        ).scalar_one()
        assert row.status == "pending"
        assert row.invite_token is not None

    @pytest.mark.asyncio
    async def test_owner_self_accept_400(self, test_client, owner):
        created = await _invite(test_client, owner["token"], owner["email"].replace("@", "+alt@"))
        token_str = created.json()["accept_url"].rsplit("/", 1)[-1]
        resp = await test_client.post(
            "/api/v1/team/accept",
            json={"token": token_str},
            headers=_auth(owner["token"]),
        )
        assert resp.status_code == 400

    @pytest.mark.asyncio
    async def test_expired_invite_404(self, test_client, test_db, owner, teammate):
        from apps.api.models.team_member import TeamMember

        created = await _invite(test_client, owner["token"], teammate["email"])
        row = (
            await test_db.execute(
                select(TeamMember).where(TeamMember.id == uuidlib.UUID(created.json()["id"]))
            )
        ).scalar_one()
        token_str = row.invite_token
        row.invited_at = datetime.now(timezone.utc) - timedelta(days=30)
        await test_db.commit()

        resp = await test_client.post(
            "/api/v1/team/accept",
            json={"token": token_str},
            headers=_auth(teammate["token"]),
        )
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_unknown_token_404(self, test_client, teammate):
        resp = await test_client.post(
            "/api/v1/team/accept",
            json={"token": "not-a-real-token"},
            headers=_auth(teammate["token"]),
        )
        assert resp.status_code == 404


class TestPreview:
    @pytest.mark.asyncio
    async def test_preview_is_public_and_masks_email(self, test_client, owner):
        created = await _invite(test_client, owner["token"], "preview@example.com")
        token_str = created.json()["accept_url"].rsplit("/", 1)[-1]

        # No Authorization header at all.
        resp = await test_client.get(f"/api/v1/team/invites/{token_str}/preview")
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["valid"] is True
        assert body["role"] == "member"
        assert body["invited_email_masked"] != "preview@example.com"
        assert body["invited_email_masked"].endswith("@example.com")

    @pytest.mark.asyncio
    async def test_preview_missing_token(self, test_client):
        resp = await test_client.get("/api/v1/team/invites/nope/preview")
        assert resp.status_code == 200
        assert resp.json()["valid"] is False

    @pytest.mark.asyncio
    async def test_preview_expired_token(self, test_client, test_db, owner):
        from apps.api.models.team_member import TeamMember

        created = await _invite(test_client, owner["token"], "old@example.com")
        row = (
            await test_db.execute(
                select(TeamMember).where(TeamMember.id == uuidlib.UUID(created.json()["id"]))
            )
        ).scalar_one()
        token_str = row.invite_token
        row.invited_at = datetime.now(timezone.utc) - timedelta(days=30)
        await test_db.commit()

        resp = await test_client.get(f"/api/v1/team/invites/{token_str}/preview")
        assert resp.json() == {
            "valid": False,
            "expired": True,
            "owner_name": None,
            "role": None,
            "invited_email_masked": None,
        }


class TestManage:
    @pytest.mark.asyncio
    async def test_patch_role_member_to_viewer(self, test_client, owner):
        created = await _invite(test_client, owner["token"], "role@example.com")
        member_id = created.json()["id"]
        resp = await test_client.patch(
            f"/api/v1/team/members/{member_id}",
            json={"role": "viewer"},
            headers=_auth(owner["token"]),
        )
        assert resp.status_code == 200
        assert resp.json()["role"] == "viewer"

    @pytest.mark.asyncio
    async def test_stranger_cannot_manage_someone_elses_seat(
        self, test_client, owner, teammate
    ):
        created = await _invite(test_client, owner["token"], "x@example.com")
        member_id = created.json()["id"]
        patch = await test_client.patch(
            f"/api/v1/team/members/{member_id}",
            json={"role": "viewer"},
            headers=_auth(teammate["token"]),
        )
        assert patch.status_code == 404
        delete = await test_client.delete(
            f"/api/v1/team/members/{member_id}", headers=_auth(teammate["token"])
        )
        assert delete.status_code == 404

    @pytest.mark.asyncio
    async def test_member_can_leave(self, test_client, test_db, owner, teammate):
        created = await _invite(test_client, owner["token"], teammate["email"])
        token_str = created.json()["accept_url"].rsplit("/", 1)[-1]
        await test_client.post(
            "/api/v1/team/accept",
            json={"token": token_str},
            headers=_auth(teammate["token"]),
        )

        me = await test_client.get("/api/v1/team", headers=_auth(teammate["token"]))
        memberships = me.json()["memberships"]
        assert len(memberships) == 1
        assert memberships[0]["owner_email"] == owner["email"]

        resp = await test_client.delete(
            f"/api/v1/team/memberships/{memberships[0]['id']}",
            headers=_auth(teammate["token"]),
        )
        assert resp.status_code == 204

        after = await test_client.get("/api/v1/team", headers=_auth(teammate["token"]))
        assert after.json()["memberships"] == []
        owner_view = await test_client.get("/api/v1/team", headers=_auth(owner["token"]))
        assert owner_view.json()["seats_used"] == 0

    @pytest.mark.asyncio
    async def test_owner_cannot_leave_via_membership_route(self, test_client, owner):
        created = await _invite(test_client, owner["token"], "y@example.com")
        resp = await test_client.delete(
            f"/api/v1/team/memberships/{created.json()['id']}",
            headers=_auth(owner["token"]),
        )
        assert resp.status_code == 404


class TestInviteOnlyInterplay:
    @pytest.mark.asyncio
    async def test_pending_invite_counts_as_an_admission_ticket(
        self, test_client, test_db, owner
    ):
        from apps.api.services.team import has_pending_team_invite

        await _invite(test_client, owner["token"], "newbie@example.com")
        assert await has_pending_team_invite(test_db, "newbie@example.com") is True
        assert await has_pending_team_invite(test_db, "NEWBIE@example.com") is True
        assert await has_pending_team_invite(test_db, "nobody@example.com") is False

    @pytest.mark.asyncio
    async def test_expired_invite_is_not_an_admission_ticket(
        self, test_client, test_db, owner
    ):
        from apps.api.models.team_member import TeamMember
        from apps.api.services.team import has_pending_team_invite

        created = await _invite(test_client, owner["token"], "stale@example.com")
        row = (
            await test_db.execute(
                select(TeamMember).where(TeamMember.id == uuidlib.UUID(created.json()["id"]))
            )
        ).scalar_one()
        row.invited_at = datetime.now(timezone.utc) - timedelta(days=30)
        await test_db.commit()
        assert await has_pending_team_invite(test_db, "stale@example.com") is False
