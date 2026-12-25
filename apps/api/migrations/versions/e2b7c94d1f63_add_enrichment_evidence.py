"""add enrichment evidence, email verifications and previous identities

``enrichment_field_values`` keeps which source gave each enriched value,
``email_verifications`` the latest check of a visitor's address, and
``previous_identities`` what was known about somebody a visitor is no longer taken
for. Nothing is backfilled: values from before this have no recorded source, and the API says so.

``idx_visitors_canonical`` finds the visitors merged into another one. Creating it blocks
writes to ``visitors`` (a SHARE lock, reads go on) while the table is read once: 34 ms
measured for 300,000 rows. Production is small and the API is offline while
migrations run, so it is not built CONCURRENTLY, which could not share this transaction.

Revision ID: e2b7c94d1f63
Revises: b3d9e6a2f174
Create Date: 2026-12-25
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "e2b7c94d1f63"
down_revision = "b3d9e6a2f174"
branch_labels = None
depends_on = None

TABLES = ("enrichment_field_values", "email_verifications", "previous_identities")


def _visitor_columns() -> list[sa.Column]:
    return [
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "site_id",
            sa.String(length=50),
            sa.ForeignKey("sites.site_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("visitor_id", sa.String(length=100), nullable=False),
    ]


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
        "enrichment_field_values",
        *_visitor_columns(),
        sa.Column("field", sa.String(length=40), nullable=False),
        sa.Column("source", sa.String(length=30), nullable=False),
        sa.Column("subject_bidx", sa.String(length=64), nullable=True),
        sa.Column("value", postgresql.JSONB(none_as_null=True), nullable=True),
        sa.Column("value_ciphertext", sa.Text(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("confidence_basis", sa.String(length=40), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_url", sa.String(length=500), nullable=True),
        *_timestamps(),
        sa.UniqueConstraint(
            "site_id", "visitor_id", "field", "source", name="uq_enrichment_field_value"
        ),
        sa.CheckConstraint(
            "(value IS NULL) <> (value_ciphertext IS NULL)",
            name="ck_enrichment_field_values_one_value",
        ),
        sa.CheckConstraint(
            "source IN ('manual', 'pdl', 'apollo', 'tinyfish', 'email_domain', 'unrecorded')",
            name="ck_enrichment_field_values_source",
        ),
    )
    op.create_table(
        "email_verifications",
        *_visitor_columns(),
        sa.Column("email_bidx", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("reason", sa.String(length=40), nullable=True),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("site_id", "visitor_id", name="uq_email_verification_visitor"),
        sa.CheckConstraint(
            "status IN ('valid', 'invalid', 'catch_all', 'unknown')",
            name="ck_email_verifications_status",
        ),
    )
    op.create_table(
        "previous_identities",
        *_visitor_columns(),
        sa.Column("email_bidx", sa.String(length=64), nullable=True),
        sa.Column("snapshot", sa.Text(), nullable=False),
        sa.Column("reason", sa.String(length=20), nullable=False),
        sa.Column("kept_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "reason IN ('identity_change', 'job_change')", name="ck_previous_identities_reason"
        ),
    )
    op.create_index(
        "idx_previous_identities_visitor", "previous_identities", ["site_id", "visitor_id"]
    )
    op.create_index("idx_previous_identities_email_bidx", "previous_identities", ["email_bidx"])
    op.create_index(
        "idx_visitors_canonical",
        "visitors",
        ["site_id", "canonical_visitor_id"],
        postgresql_where=sa.text("canonical_visitor_id IS NOT NULL"),
    )
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index("idx_visitors_canonical", table_name="visitors")
    for table in reversed(TABLES):
        op.drop_table(table)
