"""add gtm_plan and postal_address to sites

Three additive nullable columns:

* ``gtm_plan``              — the owner's go-to-market plan (generated, then editable).
* ``gtm_plan_generated_at`` — naive UTC time of the last generation.
* ``postal_address``        — shown in the footer of cold outbound email. NULL blocks
                              cold sends; every other send path ignores it.

Revision ID: d9b4e7a2c615
Revises: c8f2a6d40e17
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "d9b4e7a2c615"
down_revision = "c8f2a6d40e17"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "sites",
        sa.Column("gtm_plan", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("sites", sa.Column("gtm_plan_generated_at", sa.DateTime(), nullable=True))
    op.add_column("sites", sa.Column("postal_address", sa.String(length=300), nullable=True))


def downgrade() -> None:
    op.drop_column("sites", "postal_address")
    op.drop_column("sites", "gtm_plan_generated_at")
    op.drop_column("sites", "gtm_plan")
