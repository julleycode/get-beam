"""add slack_connections + slack_messages + approved_via (slack-approval)

Additive only. Dormant until SLACK_APPROVAL_ENABLED is True.

Revision ID: c8f2a6d40e17
Revises: b3e9c4d71a58
Create Date: 2026-12-22

"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "c8f2a6d40e17"
down_revision = "b3e9c4d71a58"
branch_labels = None
depends_on = None


def _base_cols() -> list:
    return [
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "slack_connections",
        *_base_cols(),
        sa.Column("site_id", sa.String(50), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("team_id", sa.String(32), nullable=True),
        sa.Column("team_name", sa.String(255), nullable=True),
        sa.Column("channel_id", sa.String(32), nullable=True),
        sa.Column("channel_name", sa.String(255), nullable=True),
        sa.Column("bot_user_id", sa.String(32), nullable=True),
        sa.Column("owner_slack_user_id", sa.String(32), nullable=True),
        sa.Column("access_token", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="connected"),
        sa.UniqueConstraint("site_id", name="uq_slack_connections_site"),
    )
    op.create_index("ix_slack_connections_team_id", "slack_connections", ["team_id"])

    op.create_table(
        "slack_messages",
        *_base_cols(),
        sa.Column("site_id", sa.String(50), nullable=False),
        sa.Column("object_type", sa.String(20), nullable=False),
        sa.Column("object_id", sa.String(64), nullable=False),
        sa.Column("channel_id", sa.String(32), nullable=False),
        sa.Column("message_ts", sa.String(32), nullable=False),
        sa.UniqueConstraint("object_type", "object_id", name="uq_slack_messages_object"),
    )
    op.create_index("ix_slack_messages_site_id", "slack_messages", ["site_id"])

    op.add_column("drafts", sa.Column("approved_via", sa.String(20), nullable=True))
    op.add_column("campaigns", sa.Column("approved_via", sa.String(20), nullable=True))


def downgrade() -> None:
    op.drop_column("campaigns", "approved_via")
    op.drop_column("drafts", "approved_via")
    op.drop_index("ix_slack_messages_site_id", table_name="slack_messages")
    op.drop_table("slack_messages")
    op.drop_index("ix_slack_connections_team_id", table_name="slack_connections")
    op.drop_table("slack_connections")
