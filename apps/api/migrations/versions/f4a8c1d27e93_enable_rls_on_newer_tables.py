"""enable row level security on tables added after e8c4a1b67d02

e8c4a1b67d02 switched RLS on for the tables that existed at the time. Every table
created later started with it off again, which on Supabase leaves the table readable
and writable with the public anon key (see that revision for the full reasoning).

Any later migration that creates a table must enable RLS on it itself;
tests/integration/test_migration_chain.py fails when one doesn't.

Idempotent. The downgrade leaves RLS on: turning it off would only re-expose data.

Revision ID: f4a8c1d27e93
Revises: a2d5f9c31e07
Create Date: 2026-12-24
"""

from alembic import op

revision = "f4a8c1d27e93"
down_revision = "a2d5f9c31e07"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        DECLARE
          r record;
        BEGIN
          FOR r IN
            SELECT c.relname
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public'
              AND c.relkind IN ('r', 'p')
              AND NOT c.relrowsecurity
          LOOP
            EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', r.relname);
          END LOOP;
        END $$;
        """
    )


def downgrade() -> None:
    pass
