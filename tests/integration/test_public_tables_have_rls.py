"""Every public table must have row level security after `alembic upgrade head`.

Supabase exposes the public schema to its anon key, and RLS is what blocks it.
The other integration tests build tables with ``create_all``, which never runs a
migration, so this one migrates its own empty scratch database.
"""

import os
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tests.e2e_disposable.conftest import LOCAL_HOSTS, alembic_or_raise

pytestmark = pytest.mark.integration


@pytest.fixture
async def scratch_dsn():
    """An empty database on the test server, dropped afterwards."""
    server = make_url(os.environ["DATABASE_URL"])
    if server.host not in LOCAL_HOSTS:
        pytest.fail(f"refusing to create a scratch database on {server.host!r}")

    name = f"rls_scratch_{uuid.uuid4().hex[:12]}"
    admin = create_async_engine(server, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    async with admin.connect() as conn:
        await conn.execute(text(f"CREATE DATABASE {name}"))
    try:
        yield server.set(database=name).render_as_string(hide_password=False)
    finally:
        async with admin.connect() as conn:
            await conn.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
        await admin.dispose()


async def test_every_public_table_has_row_level_security(scratch_dsn):
    alembic_or_raise(scratch_dsn, "upgrade", "head")

    engine = create_async_engine(scratch_dsn, poolclass=NullPool)
    async with engine.connect() as conn:
        rows = await conn.execute(
            text(
                "SELECT c.relname, c.relrowsecurity FROM pg_class c "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')"
            )
        )
        has_rls = {name: enabled for name, enabled in rows}
    await engine.dispose()

    # Guards against passing on a schema that was never built.
    assert {"alembic_version", "users", "agent_leads", "agent_tool_calls"} <= has_rls.keys()

    exposed = sorted(name for name, enabled in has_rls.items() if not enabled)
    assert not exposed, (
        f"Supabase's anon key can read and write these tables: {', '.join(exposed)}.\n"
        "In the migration that creates each one, add after op.create_table(...):\n"
        + "\n".join(
            f'    op.execute("ALTER TABLE public.{name} ENABLE ROW LEVEL SECURITY")'
            for name in exposed
        )
    )
