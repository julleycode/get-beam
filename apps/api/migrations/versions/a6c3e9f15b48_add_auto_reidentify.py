"""add automatic re-identify columns

Additive columns only, no new table, so there is no row level security to enable.

Revision ID: a6c3e9f15b48
Revises: b9e3d7f25a14
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "a6c3e9f15b48"
down_revision = "b9e3d7f25a14"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "visitors",
        sa.Column("auto_reidentify_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("visitors", sa.Column("auto_reidentify_next_at", sa.DateTime(), nullable=True))
    op.add_column("visitors", sa.Column("auto_reidentify_tried_ips", JSONB(), nullable=True))
    op.add_column(
        "visitors",
        sa.Column("auto_reidentify_skip_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "sites",
        sa.Column(
            "auto_reidentify_opt_out", sa.Boolean(), nullable=False, server_default="false"
        ),
    )


def downgrade() -> None:
    op.drop_column("sites", "auto_reidentify_opt_out")
    op.drop_column("visitors", "auto_reidentify_skip_count")
    op.drop_column("visitors", "auto_reidentify_tried_ips")
    op.drop_column("visitors", "auto_reidentify_next_at")
    op.drop_column("visitors", "auto_reidentify_count")
