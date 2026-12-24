"""add engage memory: contact memory, benchmarks, erasure keys, consent flag

engage-learning-agent Phase 2. Five additive objects:

1. ``engage_contact_memory`` — per-contact facts (PII, erasable).
2. ``engage_benchmarks`` — k-anonymous cross-tenant aggregates (no PII).
3. ``sites.engage_learning_contribution_enabled`` — its own consent, default OFF.
4. ``erasure_requests.author_bidx_list`` — social-handle keys, GIN-indexed because
   every outcome write looks a contact up in it.
5. ``engage_outcomes.contact_bidx`` — for NEW rows only. Never backfilled: minting
   a key for someone whose erasure already completed would re-create erased PII.

Erasure requests snapshot their targets when enqueued, so in-flight rows are
extended with both new targets; finished rows predate the data and are left alone.

Both new tables get ROW LEVEL SECURITY with no policies. ``e8c4a1b67d02`` enabled
it for the tables that existed then; a table created later is exposed to the
Supabase anon key unless its own migration does the same.

Revision ID: a7d3f9c15e28
Revises: c5e0f2b8d163
Create Date: 2026-12-24

"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a7d3f9c15e28"
down_revision = "c5e0f2b8d163"
branch_labels = None
depends_on = None

BACKFILL_TARGETS_SQL = """
UPDATE erasure_requests
SET targets = targets || ARRAY(
    SELECT t
    FROM unnest(ARRAY['engage_contact_memory', 'engage_outcomes']::varchar[]) AS t
    WHERE NOT (t = ANY(targets))
)
WHERE status IN ('pending', 'processing')
"""

_UNDO_BACKFILL_SQL = """
UPDATE erasure_requests
SET targets = array_remove(
    array_remove(targets, 'engage_contact_memory'), 'engage_outcomes'
)
WHERE status IN ('pending', 'processing')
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
        sa.Column("site_id", sa.String(length=50), nullable=False),
        sa.Column(
            "platform",
            postgresql.ENUM(name="platform", create_type=False),
            nullable=False,
        ),
        sa.Column("author_bidx", sa.String(length=64), nullable=False),
        sa.Column("handle_ciphertext", sa.Text(), nullable=True),
        sa.Column("email_bidx", sa.String(length=64), nullable=True),
        sa.Column("fact_kind", sa.String(length=32), nullable=False),
        sa.Column(
            "observation_count", sa.Integer(), server_default="1", nullable=False
        ),
        sa.Column("last_observed_at", sa.DateTime(timezone=True), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["site_id"], ["sites.site_id"], ondelete="CASCADE"),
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
    op.create_index(
        "ix_engage_contact_memory_author_bidx",
        "engage_contact_memory",
        ["author_bidx"],
    )
    op.create_index(
        "ix_engage_contact_memory_email_bidx", "engage_contact_memory", ["email_bidx"]
    )

    op.create_table(
        "engage_benchmarks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("category_normalized", sa.String(length=50), nullable=False),
        sa.Column("strategy", sa.String(length=50), nullable=False),
        sa.Column("period", sa.String(length=20), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sends", sa.Integer(), nullable=False),
        sa.Column("sample_contacts", sa.Integer(), nullable=False),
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
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")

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
        "engage_outcomes", sa.Column("contact_bidx", sa.String(length=64), nullable=True)
    )
    op.create_index(
        "ix_engage_outcomes_contact_bidx", "engage_outcomes", ["contact_bidx"]
    )
    op.add_column(
        "erasure_requests",
        sa.Column(
            "author_bidx_list", postgresql.ARRAY(sa.String(length=64)), nullable=True
        ),
    )
    op.create_index(
        "ix_erasure_requests_author_bidx_list",
        "erasure_requests",
        ["author_bidx_list"],
        postgresql_using="gin",
    )
    op.execute(BACKFILL_TARGETS_SQL)


def downgrade() -> None:
    op.execute(_UNDO_BACKFILL_SQL)
    op.drop_index(
        "ix_erasure_requests_author_bidx_list", table_name="erasure_requests"
    )
    op.drop_column("erasure_requests", "author_bidx_list")
    op.drop_index("ix_engage_outcomes_contact_bidx", table_name="engage_outcomes")
    op.drop_column("engage_outcomes", "contact_bidx")
    op.drop_column("sites", "engage_learning_contribution_enabled")
    op.drop_table("engage_benchmarks")
    op.drop_table("engage_contact_memory")
