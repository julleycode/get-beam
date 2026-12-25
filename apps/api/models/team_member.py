"""Team seats — account-level access sharing.

One row per invite/membership, keyed on the *owner* user. There is deliberately
NO workspace entity and no ownership migration: ``Site.user_id`` always stays
the owner, and a member's access is derived at request time by
``verify_site_access`` from an active row here. That keeps quota, billing, and
every existing owner-scoped sweep untouched — a member's activity charges the
owner exactly as before.

Lifecycle: ``pending`` (invite sent, ``member_user_id`` NULL) →
``active`` (accepted: ``member_user_id`` + ``accepted_at`` set, ``invite_token``
NULLed so the link is single-use) → ``revoked`` (revoke / remove / leave;
terminal, kept as an audit trail and no longer occupying a seat). A re-invite
after a revoke is a NEW row — hence the live-only partial uniques below.

Invite expiry (``TEAM_INVITE_TTL_DAYS``) is evaluated at READ time, mirroring
the waitlist ``_invite_expired`` precedent — no cron. An expired pending invite
still occupies a seat until the owner explicitly revokes it.
"""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from apps.api.models.database import Base

# Role precedence. "owner" is implicit (it is Site.user_id, never a row here)
# but takes part in the comparison so `min_role="owner"` can be expressed with
# the same ordering as member/viewer.
ROLE_ORDER: dict[str, int] = {"viewer": 0, "member": 1, "owner": 2}

# How long a pending invite link stays usable. Checked at read time.
TEAM_INVITE_TTL_DAYS = 14


class TeamMember(Base):
    __tablename__ = "team_members"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    # NULL until the invite is accepted — a pending invite has no account yet.
    member_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    # Lowercased at the API boundary so the partial unique below is a real
    # case-insensitive duplicate guard.
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    role: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(
        String(10), nullable=False, default="pending", server_default="pending"
    )
    # secrets.token_urlsafe(32); NULLed on accept/revoke (single use).
    invite_token: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    invited_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    # Every index is declared HERE, not only in the migration: tests build their
    # schema with Base.metadata.create_all and never run alembic, so a
    # migration-only index would be silently absent from every test run.
    __table_args__ = (
        CheckConstraint("role IN ('member','viewer')", name="ck_team_members_role"),
        CheckConstraint(
            "status IN ('pending','active','revoked')", name="ck_team_members_status"
        ),
        CheckConstraint(
            "member_user_id IS NULL OR member_user_id <> owner_user_id",
            name="ck_team_members_not_self",
        ),
        # One live invite/membership per (owner, email). Revoked rows are
        # excluded so a re-invite after a revoke inserts cleanly.
        Index(
            "uq_team_members_owner_email_live",
            "owner_user_id",
            "email",
            unique=True,
            postgresql_where=text("status IN ('pending','active')"),
        ),
        Index(
            "uq_team_members_owner_member_active",
            "owner_user_id",
            "member_user_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        Index("uq_team_members_invite_token", "invite_token", unique=True),
        # Hot path: verify_site_access non-owner lookup.
        Index("ix_team_members_member_status", "member_user_id", "status"),
        Index("ix_team_members_owner_user_id", "owner_user_id"),
    )
