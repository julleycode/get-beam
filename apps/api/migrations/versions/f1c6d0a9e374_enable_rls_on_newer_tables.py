"""enable row level security on public tables created after e8c4a1b67d02

``e8c4a1b67d02`` switched RLS on for every public table that existed when it ran.
RLS is per table, so ``agent_leads`` and ``agent_tool_calls`` (``c5e0f2b8d163``)
were created without it and the Supabase anon key could read and write them.

This enables RLS, with no policies, on every ordinary or partitioned public table
that still lacks it, ``alembic_version`` included. anon and authenticated are
denied. The API connects as the table owner, which RLS does not restrict; FORCE is
deliberately not used, because it would restrict the owner too.

Views are not handled: no migration creates one.

MERGE ORDER: open PRs #108-#111 add more tables. Their migrations must sit BELOW
this one: when they merge, keep this revision as the head by pointing its
``down_revision`` at theirs. That only works until this has run on production.
After that, a new table's own migration must enable RLS itself.
``tests/integration/test_public_tables_have_rls.py`` fails if one does not.

Idempotent: tables that already have RLS are skipped and not locked.

Revision ID: f1c6d0a9e374
Revises: a7d3f9c15e28
Create Date: 2026-12-24

"""
from alembic import op

revision = "f1c6d0a9e374"
down_revision = "a7d3f9c15e28"
branch_labels = None
depends_on = None

# relkind r = ordinary table (partitions included), p = partitioned table.
_UPGRADE_SQL = """
DO $$
DECLARE
  r record;
BEGIN
  FOR r IN
    SELECT n.nspname AS schema_name, c.relname AS rel_name
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public'
      AND c.relkind IN ('r', 'p')
      AND NOT c.relrowsecurity
    ORDER BY c.relname
  LOOP
    EXECUTE format(
      'ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY',
      r.schema_name,
      r.rel_name
    );
  END LOOP;
END $$;
"""


def upgrade() -> None:
    op.execute(_UPGRADE_SQL)


def downgrade() -> None:
    """Do nothing, on purpose.

    Turning RLS off would expose the tables to the anon key again. It is also not
    recorded which tables this revision changed. Older code works with RLS on.
    """
