"""Team seats API — invite, accept, manage.

Account-level sharing: one invite grants access to ALL of the owner's sites,
present and future. There is no workspace entity; a row here plus the owner's
live entitlement IS the grant (see services/team + dependencies.verify_site_access).

Audit logging is structlog, keys/ids only — every email goes through mask_email.
"""

import secrets
import uuid
from datetime import datetime, timezone

import structlog
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.dependencies import get_current_user
from apps.api.models.database import get_db
from apps.api.models.team_member import TeamMember
from apps.api.models.user import User
from apps.api.schemas.team import (
    TeamAcceptRequest,
    TeamAcceptResponse,
    TeamInviteCreate,
    TeamInvitePreview,
    TeamMemberOut,
    TeamMembershipOut,
    TeamOut,
    TeamRoleUpdate,
)
from apps.api.services.billing import get_effective_plan, get_seat_limit
from apps.api.services.pii import mask_email
from apps.api.services.team import (
    count_live_seats,
    invite_expired,
    send_team_invite_email,
)

logger = structlog.get_logger()


def _require_enabled() -> None:
    if not settings.team_seats_enabled:
        raise HTTPException(status_code=404, detail="Not Found")


router = APIRouter(dependencies=[Depends(_require_enabled)])


def _accept_url(token: str) -> str:
    return f"{settings.frontend_url}/team-invite/{token}"


def _effective_seat_limit(user: User) -> tuple[str, int]:
    plan = get_effective_plan(user.plan, user.current_period_end)
    return plan, get_seat_limit(plan)


def _mask_for_preview(email: str) -> str:
    return mask_email(email) or ""


@router.get("", response_model=TeamOut)
@router.get("/", response_model=TeamOut)
async def get_team(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TeamOut:
    """Both sides of the relationship: seats the caller owns, and teams they belong to."""
    plan, seat_limit = _effective_seat_limit(user)

    rows = (
        await db.execute(
            select(TeamMember, User)
            .outerjoin(User, User.id == TeamMember.member_user_id)
            .where(
                TeamMember.owner_user_id == user.id,
                or_(TeamMember.status == "pending", TeamMember.status == "active"),
            )
            .order_by(TeamMember.invited_at)
        )
    ).all()
    members = [
        TeamMemberOut(
            id=tm.id,
            email=tm.email,
            role=tm.role,
            status=tm.status,
            invited_at=tm.invited_at,
            accepted_at=tm.accepted_at,
            member_name=member.full_name if member else None,
            member_avatar_url=member.avatar_url if member else None,
            expired=tm.status == "pending" and invite_expired(tm.invited_at),
            accept_url=_accept_url(tm.invite_token)
            if tm.status == "pending" and tm.invite_token
            else None,
        )
        for tm, member in rows
    ]

    membership_rows = (
        await db.execute(
            select(TeamMember, User)
            .join(User, User.id == TeamMember.owner_user_id)
            .where(
                TeamMember.member_user_id == user.id,
                TeamMember.status == "active",
            )
            .order_by(TeamMember.accepted_at)
        )
    ).all()
    memberships = [
        TeamMembershipOut(
            id=tm.id,
            owner_name=owner.full_name,
            owner_email=owner.email,
            role=tm.role,
            accepted_at=tm.accepted_at,
        )
        for tm, owner in membership_rows
    ]

    return TeamOut(
        members=members,
        memberships=memberships,
        seats_used=len(members),
        seat_limit=seat_limit,
        plan=plan,
    )


@router.post("/invites", response_model=TeamMemberOut, status_code=201)
async def create_invite(
    body: TeamInviteCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TeamMemberOut:
    """Invite an address onto the caller's account. Seat is reserved immediately."""
    email = body.email.strip().lower()
    if email == user.email.strip().lower():
        raise HTTPException(status_code=422, detail="You cannot invite yourself.")

    plan, seat_limit = _effective_seat_limit(user)
    if seat_limit == 0:
        # Distinct from limit-reached: this plan has no seats AT ALL, so the UI
        # shows an upsell rather than a "free up a seat" message. Same structured
        # 402 shape as site_limit_reached so the shared client handler applies.
        raise HTTPException(
            status_code=402,
            detail={
                "code": "team_seats_unavailable",
                "message": (
                    f"Your {plan.capitalize()} plan doesn't include team seats. "
                    "Upgrade to Max to invite teammates."
                ),
                "plan": plan,
                "limit": 0,
                "current_count": 0,
                "upgrade_url": "/pricing",
            },
        )

    used = await count_live_seats(db, user.id)
    if used >= seat_limit:
        raise HTTPException(
            status_code=402,
            detail={
                "code": "team_seat_limit_reached",
                "message": (
                    f"Your {plan.capitalize()} plan includes {seat_limit} team "
                    f"seat{'s' if seat_limit != 1 else ''}. "
                    "Remove a teammate or upgrade to add more."
                ),
                "plan": plan,
                "limit": seat_limit,
                "current_count": used,
                "upgrade_url": "/pricing",
            },
        )

    existing = (
        await db.execute(
            select(TeamMember.id).where(
                TeamMember.owner_user_id == user.id,
                func.lower(TeamMember.email) == email,
                or_(TeamMember.status == "pending", TeamMember.status == "active"),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=409, detail="That address is already on your team."
        )

    invite = TeamMember(
        id=uuid.uuid4(),
        owner_user_id=user.id,
        email=email,
        role=body.role,
        status="pending",
        invite_token=secrets.token_urlsafe(32),
        invited_at=datetime.now(timezone.utc),
    )
    db.add(invite)
    try:
        await db.commit()
    except IntegrityError:
        # Two concurrent invites for the same address — the partial unique is
        # the real guard; the pre-check above is only for a friendly message.
        await db.rollback()
        raise HTTPException(
            status_code=409, detail="That address is already on your team."
        )
    await db.refresh(invite)

    logger.info(
        "team_invite_created",
        owner_id=str(user.id),
        invite_id=str(invite.id),
        role=invite.role,
        email=mask_email(email),
    )
    await send_team_invite_email(user, invite)

    return TeamMemberOut(
        id=invite.id,
        email=invite.email,
        role=invite.role,
        status=invite.status,
        invited_at=invite.invited_at,
        accepted_at=None,
        expired=False,
        accept_url=_accept_url(invite.invite_token),
    )


@router.get("/invites/{token}/preview", response_model=TeamInvitePreview)
async def preview_invite(
    token: str,
    db: AsyncSession = Depends(get_db),
) -> TeamInvitePreview:
    """PUBLIC (no auth): lets the invite landing page render before sign-in.

    Returns a MASKED email only — the token is a 256-bit secret, so holding it
    already implies possession of the link, but there is no reason to echo a full
    address back to an unauthenticated caller.
    """
    row = (
        await db.execute(
            select(TeamMember, User)
            .join(User, User.id == TeamMember.owner_user_id)
            .where(TeamMember.invite_token == token, TeamMember.status == "pending")
        )
    ).first()
    if row is None:
        return TeamInvitePreview(valid=False)
    invite, owner = row
    if invite_expired(invite.invited_at):
        return TeamInvitePreview(valid=False, expired=True)
    return TeamInvitePreview(
        valid=True,
        expired=False,
        owner_name=owner.full_name or owner.email.split("@")[0],
        role=invite.role,
        invited_email_masked=_mask_for_preview(invite.email),
    )


@router.post("/accept", response_model=TeamAcceptResponse)
async def accept_invite(
    body: TeamAcceptRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TeamAcceptResponse:
    """Claim a pending invite. Single-use: the token is NULLed on success.

    Accepting is allowed even when the owner is currently below the seat-bearing
    tier — the access gate lives in verify_site_access, so a lapsed owner simply
    yields no visible sites until they re-upgrade.
    """
    token = body.token.strip()
    row = (
        await db.execute(
            select(TeamMember, User)
            .join(User, User.id == TeamMember.owner_user_id)
            .where(TeamMember.invite_token == token, TeamMember.status == "pending")
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Invite not found")
    invite, owner = row
    if invite_expired(invite.invited_at):
        raise HTTPException(status_code=404, detail="Invite not found")
    if invite.owner_user_id == user.id:
        raise HTTPException(
            status_code=400, detail="You can't accept your own invite."
        )
    if invite.email.strip().lower() != user.email.strip().lower():
        # Deliberate divergence from the 404-never-403 posture: the caller
        # already holds a 256-bit token, so nothing is leaked by naming the
        # mismatch — and the most common failure here is signing in with the
        # wrong account, which a bare 404 makes undebuggable.
        logger.info(
            "team_invite_email_mismatch",
            invite_id=str(invite.id),
            user_id=str(user.id),
        )
        raise HTTPException(
            status_code=403,
            detail={
                "code": "email_mismatch",
                "message": "This invite was sent to a different email address.",
                "invited_email_masked": _mask_for_preview(invite.email),
            },
        )

    invite.member_user_id = user.id
    invite.status = "active"
    invite.accepted_at = datetime.now(timezone.utc)
    invite.invite_token = None  # single use
    try:
        await db.commit()
    except IntegrityError:
        # Already an active member of this owner's team via another row.
        await db.rollback()
        raise HTTPException(
            status_code=409, detail="You're already on this team."
        )

    logger.info(
        "team_invite_accepted",
        invite_id=str(invite.id),
        owner_id=str(invite.owner_user_id),
        user_id=str(user.id),
        role=invite.role,
    )
    return TeamAcceptResponse(
        id=invite.id,
        owner_name=owner.full_name,
        owner_email=owner.email,
        role=invite.role,
        status=invite.status,
    )


@router.patch("/members/{member_id}", response_model=TeamMemberOut)
async def update_member_role(
    member_id: uuid.UUID,
    body: TeamRoleUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TeamMemberOut:
    """Owner-only: switch a seat between member and viewer."""
    invite = (
        await db.execute(
            select(TeamMember).where(
                TeamMember.id == member_id,
                TeamMember.owner_user_id == user.id,
                or_(TeamMember.status == "pending", TeamMember.status == "active"),
            )
        )
    ).scalar_one_or_none()
    if invite is None:
        raise HTTPException(status_code=404, detail="Team member not found")

    invite.role = body.role
    await db.commit()
    await db.refresh(invite)
    logger.info(
        "team_member_role_changed",
        invite_id=str(invite.id),
        owner_id=str(user.id),
        role=invite.role,
    )
    return TeamMemberOut(
        id=invite.id,
        email=invite.email,
        role=invite.role,
        status=invite.status,
        invited_at=invite.invited_at,
        accepted_at=invite.accepted_at,
        expired=invite.status == "pending" and invite_expired(invite.invited_at),
        accept_url=_accept_url(invite.invite_token)
        if invite.status == "pending" and invite.invite_token
        else None,
    )


@router.delete("/members/{member_id}", status_code=204)
async def remove_member(
    member_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Owner-only: revoke a pending invite or remove an active member.

    The row is kept (status "revoked") as an audit trail; it no longer occupies
    a seat, and the freed capacity is immediately re-invitable because the
    uniqueness constraints cover live rows only.
    """
    invite = (
        await db.execute(
            select(TeamMember).where(
                TeamMember.id == member_id,
                TeamMember.owner_user_id == user.id,
                or_(TeamMember.status == "pending", TeamMember.status == "active"),
            )
        )
    ).scalar_one_or_none()
    if invite is None:
        raise HTTPException(status_code=404, detail="Team member not found")

    was_pending = invite.status == "pending"
    invite.status = "revoked"
    invite.revoked_at = datetime.now(timezone.utc)
    invite.invite_token = None
    await db.commit()
    logger.info(
        "team_invite_revoked" if was_pending else "team_member_removed",
        invite_id=str(invite.id),
        owner_id=str(user.id),
    )
    return Response(status_code=204)


@router.delete("/memberships/{membership_id}", status_code=204)
async def leave_team(
    membership_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Member-side exit. Same terminal state as an owner-side removal."""
    invite = (
        await db.execute(
            select(TeamMember).where(
                TeamMember.id == membership_id,
                TeamMember.member_user_id == user.id,
                TeamMember.status == "active",
            )
        )
    ).scalar_one_or_none()
    if invite is None:
        raise HTTPException(status_code=404, detail="Membership not found")

    invite.status = "revoked"
    invite.revoked_at = datetime.now(timezone.utc)
    invite.invite_token = None
    await db.commit()
    logger.info(
        "team_member_left",
        invite_id=str(invite.id),
        owner_id=str(invite.owner_user_id),
        user_id=str(user.id),
    )
    return Response(status_code=204)
