"""add team_members

Backs the Team Seats feature: an owner on the Max plan may share account-level
access to ALL of their sites with up to N teammates (see PLAN_SEAT_LIMITS in
apps/api/services/billing.py). One row per invite/membership, keyed on the
owner. No workspace entity, no ownership migration -- ``sites.user_id`` still
identifies the owner, so quota metering, billing, and every owner-scoped
background sweep are untouched.

Lifecycle is encoded in ``status``: pending -> active -> revoked (terminal,
retained as an audit trail). ``invite_token`` is NULLed on accept/revoke, which
is what makes an invite link single-use. Re-inviting a revoked address inserts a
NEW row, which is why the (owner, email) and (owner, member) uniques are PARTIAL
-- they cover only the live statuses.

Additive and reversible: one new table plus five indexes. No column
added/dropped/altered on any existing table, no backfill, nothing that locks an
existing table.

Chained after c5a91f3e07d4 (the current alembic head).

Revision ID: a2d5f9c31e07
Revises: c5a91f3e07d4
Create Date: 2026-08-21

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "a2d5f9c31e07"
down_revision = "c5a91f3e07d4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "team_members",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # NULL until accepted -- a pending invite has no account behind it yet.
        sa.Column(
            "member_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("role", sa.String(length=10), nullable=False),
        sa.Column(
            "status", sa.String(length=10), nullable=False, server_default="pending"
        ),
        sa.Column("invite_token", sa.String(length=64), nullable=True),
        sa.Column(
            "invited_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("role IN ('member','viewer')", name="ck_team_members_role"),
        sa.CheckConstraint(
            "status IN ('pending','active','revoked')", name="ck_team_members_status"
        ),
        sa.CheckConstraint(
            "member_user_id IS NULL OR member_user_id <> owner_user_id",
            name="ck_team_members_not_self",
        ),
    )
    # Partial uniques: only live rows collide, so a re-invite after revoke works.
    op.create_index(
        "uq_team_members_owner_email_live",
        "team_members",
        ["owner_user_id", "email"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending','active')"),
    )
    op.create_index(
        "uq_team_members_owner_member_active",
        "team_members",
        ["owner_user_id", "member_user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_index(
        "uq_team_members_invite_token", "team_members", ["invite_token"], unique=True
    )
    # Hot path: the non-owner branch of verify_site_access.
    op.create_index(
        "ix_team_members_member_status", "team_members", ["member_user_id", "status"]
    )
    op.create_index("ix_team_members_owner_user_id", "team_members", ["owner_user_id"])


def downgrade() -> None:
    op.drop_index("ix_team_members_owner_user_id", table_name="team_members")
    op.drop_index("ix_team_members_member_status", table_name="team_members")
    op.drop_index("uq_team_members_invite_token", table_name="team_members")
    op.drop_index("uq_team_members_owner_member_active", table_name="team_members")
    op.drop_index("uq_team_members_owner_email_live", table_name="team_members")
    op.drop_table("team_members")
