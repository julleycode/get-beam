"""Team seats — membership resolution and access helpers.

Every read here derives a member's access from a LIVE `team_members` row PLUS
the OWNER's current entitlement: if the owner's plan lapses or drops below a
tier that includes seats, shared access is suspended (rows are kept intact, so a
re-upgrade restores it instantly). That gate lives in `get_membership_role` and
is reused by `accessible_sites`, so there is exactly one place that decides
whether a share is in force.
"""

from datetime import datetime, timedelta, timezone
from html import escape
from typing import Optional

import structlog
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.config import settings
from apps.api.models.site import Site
from apps.api.models.team_member import TEAM_INVITE_TTL_DAYS, TeamMember
from apps.api.models.user import User
from apps.api.services.billing import get_effective_plan, get_seat_limit
from apps.api.services.pii import mask_email

logger = structlog.get_logger()


def invite_expired(invited_at: Optional[datetime]) -> bool:
    """True if the invite was issued more than TEAM_INVITE_TTL_DAYS ago.

    Mirrors the waitlist ``_invite_expired`` precedent: read-time evaluation, no
    cron. Rows with no ``invited_at`` are treated as non-expired rather than
    locking out a legitimately issued token.
    """
    if invited_at is None:
        return False
    # Column is timestamptz; asyncpg returns tz-aware values. Normalize in case
    # a driver/test DB hands back a naive datetime (stored as UTC).
    if invited_at.tzinfo is None:
        invited_at = invited_at.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - invited_at > timedelta(days=TEAM_INVITE_TTL_DAYS)


def _owner_has_seats(plan: str, current_period_end: Optional[datetime]) -> bool:
    """True if sharing is switched on and this owner's plan still includes seats."""
    return settings.team_seats_enabled and get_seat_limit(get_effective_plan(plan, current_period_end)) > 0


async def get_membership_role(
    db: AsyncSession, owner_user_id, member_user_id
) -> Optional[str]:
    """Return the member's role on ``owner_user_id``'s account, or None.

    None means "no access": no row, a non-active row, or the owner no longer has
    an entitlement that includes team seats (downgrade suspends every share).
    One query — the owner's plan columns are joined in rather than fetched
    separately, because this sits on the non-owner branch of every authed
    site-scoped request.
    """
    row = (
        await db.execute(
            select(TeamMember.role, User.plan, User.current_period_end)
            .join(User, User.id == TeamMember.owner_user_id)
            .where(
                TeamMember.member_user_id == member_user_id,
                TeamMember.owner_user_id == owner_user_id,
                TeamMember.status == "active",
            )
            .limit(1)
        )
    ).first()
    if row is None:
        return None
    role, plan, current_period_end = row
    if not _owner_has_seats(plan, current_period_end):
        return None
    return role


async def accessible_sites(db: AsyncSession, user: User) -> list[tuple[Site, str]]:
    """Every site this user can see, paired with their role on it.

    Own sites first (role "owner"), then sites shared with them via an active
    membership whose owner still has seats.
    """
    own = (
        (await db.execute(select(Site).where(Site.user_id == user.id))).scalars().all()
    )
    result: list[tuple[Site, str]] = [(s, "owner") for s in own]

    shared = (
        await db.execute(
            select(Site, TeamMember.role, User.plan, User.current_period_end)
            .join(TeamMember, TeamMember.owner_user_id == Site.user_id)
            .join(User, User.id == TeamMember.owner_user_id)
            .where(
                TeamMember.member_user_id == user.id,
                TeamMember.status == "active",
            )
        )
    ).all()
    for site, role, plan, current_period_end in shared:
        if _owner_has_seats(plan, current_period_end):
            result.append((site, role))
    return result


async def get_site_role(db: AsyncSession, site: Site, user: User) -> Optional[str]:
    """Role of ``user`` on ``site``: "owner", "member", "viewer", or None."""
    if site.user_id == user.id:
        return "owner"
    return await get_membership_role(db, site.user_id, user.id)


async def count_live_seats(db: AsyncSession, owner_user_id) -> int:
    """Seats currently occupied on an owner's account.

    Pending invites count: a seat is reserved the moment it is offered, so a
    burst of invites can't overshoot the plan. An EXPIRED pending invite still
    counts until the owner revokes it (surfaced in the UI as an "expired" badge
    next to a Revoke button) — expiry only blocks acceptance, it never silently
    frees capacity.
    """
    return (
        await db.execute(
            select(func.count())
            .select_from(TeamMember)
            .where(
                TeamMember.owner_user_id == owner_user_id,
                or_(TeamMember.status == "pending", TeamMember.status == "active"),
            )
        )
    ).scalar_one()


async def has_pending_team_invite(db: AsyncSession, email: str) -> bool:
    """True if a live, unexpired team invite exists for this address.

    Used by the INVITE_ONLY signup gate so an invited teammate can create the
    account they were invited to join. Dormant while invite_only is False.
    """
    if not settings.team_seats_enabled:
        return False
    rows = (
        await db.execute(
            select(TeamMember.invited_at).where(
                func.lower(TeamMember.email) == email.lower(),
                TeamMember.status == "pending",
            )
        )
    ).scalars().all()
    return any(not invite_expired(invited_at) for invited_at in rows)


async def send_team_invite_email(owner: User, invite: TeamMember) -> bool:
    """Best-effort invite email. Never raises, never blocks the request.

    The invite link is ALWAYS also returned by the API so the owner can copy it
    manually — email delivery is a convenience, not the mechanism. Any failure
    (missing SendGrid key, MOCK_EXTERNAL_APIS, provider outage) is logged and
    swallowed, exactly like the welcome-email path.
    """
    try:
        from apps.api.services.email_sender import EmailSender

        # The name is typed by the user and this mail leaves from Beam's own domain:
        # one line for the subject, escaped for the HTML body.
        owner_name = " ".join((owner.full_name or owner.email).split())[:80]
        accept_url = f"{settings.frontend_url}/team-invite/{invite.invite_token}"
        await EmailSender().send(
            to_email=invite.email,
            subject=f"{owner_name} invited you to their Beam team",
            body_html=f"""
<div style="font-family: 'Inter', -apple-system, sans-serif; max-width: 520px; margin: 0 auto; color: #2b2530;">
  <p style="font-size: 16px; line-height: 1.7; color: #4a3f50;">hey,</p>
  <p style="font-size: 16px; line-height: 1.7; color: #4a3f50;">
    <strong>{escape(owner_name)}</strong> invited you to join their Beam team as a
    <strong>{invite.role}</strong>.
  </p>
  <p style="margin: 28px 0;">
    <a href="{accept_url}"
       style="display: inline-block; padding: 14px 28px; background: #FF3366; color: white;
              text-decoration: none; border-radius: 10px; font-weight: 500; font-size: 15px;">
      accept the invite &rarr;
    </a>
  </p>
  <p style="font-size: 14px; line-height: 1.7; color: #6b6070;">
    this link expires in {TEAM_INVITE_TTL_DAYS} days.
  </p>
</div>
""",
            from_name="Beam",
            from_email="hello@getbeam.fyi",
            branding=True,
        )
        logger.info("team_invite_email_sent", email=mask_email(invite.email))
        return True
    except Exception as e:
        logger.warning(
            "team_invite_email_failed", email=mask_email(invite.email), error=str(e)
        )
        return False
