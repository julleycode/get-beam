"""add engage contact memory, engage benchmarks and their erasure keys

engage-learning-agent Phase 2:

1. ``engage_contact_memory`` and ``engage_benchmarks`` (both with RLS on).
2. ``sites.engage_learning_contribution_enabled``, consent for the benchmark.
3. ``erasure_requests.author_bidx_list``, the social match key.
4. ``engage_outcomes.contact_bidx``. Existing rows stay NULL: deriving a key for
   them could re-create one for a person who was already erased.

Erasure requests still open during the deploy were queued with the old target list,
so both new targets are added to them.

Revision ID: b3d9e6a2f174
Revises: f4a8c1d27e93
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "b3d9e6a2f174"
down_revision = "f4a8c1d27e93"
branch_labels = None
depends_on = None

BACKFILL_OPEN_REQUESTS = """
UPDATE erasure_requests
SET targets = targets || ARRAY['engage_contact_memory', 'engage_outcomes']::varchar[]
WHERE status IN ('pending', 'processing')
  AND NOT targets && ARRAY['engage_contact_memory', 'engage_outcomes']::varchar[]
"""


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            name,
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        )
        for name in ("created_at", "updated_at")
    ]


def upgrade() -> None:
    op.create_table(
        "engage_contact_memory",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "site_id",
            sa.String(length=50),
            sa.ForeignKey("sites.site_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "platform",
            postgresql.ENUM(name="platform", create_type=False),
            nullable=False,
        ),
        sa.Column("author_bidx", sa.String(length=64), nullable=False),
        sa.Column("handle_ciphertext", sa.Text(), nullable=False),
        sa.Column("email_bidx", sa.String(length=64), nullable=True),
        sa.Column("fact_kind", sa.String(length=32), nullable=False),
        sa.Column("fact_count", sa.Integer(), nullable=False),
        sa.Column("last_observed_at", sa.DateTime(timezone=True), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "fact_kind IN ('reply_received', 'attributed_visit')",
            name="ck_engage_contact_memory_fact_kind",
        ),
    )
    op.create_index(
        "uq_engage_contact_memory_fact",
        "engage_contact_memory",
        ["site_id", "platform", "author_bidx", "fact_kind"],
        unique=True,
    )
    for column in ("author_bidx", "email_bidx"):
        op.create_index(
            f"ix_engage_contact_memory_{column}", "engage_contact_memory", [column]
        )

    op.create_table(
        "engage_benchmarks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("category_normalized", sa.String(length=50), nullable=False),
        sa.Column("strategy", sa.String(length=50), nullable=False),
        sa.Column("period", sa.String(length=20), nullable=False),
        sa.Column("sends", sa.Integer(), nullable=False),
        sa.Column("replies", sa.Integer(), nullable=False),
        sa.Column("contacts", sa.Integer(), nullable=False),
        sa.Column("positive_contacts", sa.Integer(), nullable=False),
        sa.Column("contributing_site_count", sa.Integer(), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint(
            "category_normalized",
            "strategy",
            "period",
            name="uq_engage_benchmarks_category_strategy_period",
        ),
    )
    for table in ("engage_contact_memory", "engage_benchmarks"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")

    op.add_column(
        "sites",
        sa.Column(
            "engage_learning_contribution_enabled",
            sa.Boolean(),
            server_default="false",
            nullable=False,
        ),
    )
    op.add_column(
        "erasure_requests",
        sa.Column("author_bidx_list", postgresql.ARRAY(sa.String(64)), nullable=True),
    )
    op.add_column(
        "engage_outcomes", sa.Column("contact_bidx", sa.String(length=64), nullable=True)
    )
    op.create_index(
        "ix_engage_outcomes_contact_bidx", "engage_outcomes", ["contact_bidx"]
    )
    op.execute(BACKFILL_OPEN_REQUESTS)


def downgrade() -> None:
    op.execute(
        "UPDATE erasure_requests SET targets = array_remove("
        "array_remove(targets, 'engage_contact_memory'), 'engage_outcomes')"
    )
    op.drop_index("ix_engage_outcomes_contact_bidx", table_name="engage_outcomes")
    op.drop_column("engage_outcomes", "contact_bidx")
    op.drop_column("erasure_requests", "author_bidx_list")
    op.drop_column("sites", "engage_learning_contribution_enabled")
    op.drop_table("engage_benchmarks")
    op.drop_table("engage_contact_memory")
