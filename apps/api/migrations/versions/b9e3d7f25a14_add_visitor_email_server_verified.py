"""add visitor_emails.server_verified

Revision ID: b9e3d7f25a14
Revises: f4a8c1d27e93
Create Date: 2026-12-24

Existing rows stay false: their source label came from the browser and cannot
be trusted after the fact.
"""

import sqlalchemy as sa
from alembic import op

revision = "b9e3d7f25a14"
down_revision = "f4a8c1d27e93"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "visitor_emails",
        sa.Column("server_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )


def downgrade() -> None:
    op.drop_column("visitor_emails", "server_verified")
