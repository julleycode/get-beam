"""Run the real Alembic chain on a throwaway database.

The rest of the lane builds its schema with ``create_all``, so nothing else here
executes a migration.
"""

import os
import subprocess
import sys
import uuid

import asyncpg
import pytest
from sqlalchemy.engine import make_url

pytestmark = pytest.mark.integration

LAST_RELEASED = "c5e0f2b8d163"


def _alembic(url: str, *args: str) -> None:
    done = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "apps/api/alembic.ini", *args],
        env={**os.environ, "DATABASE_URL": url, "PYTHONPATH": "."},
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert done.returncode == 0, done.stderr[-3000:]


async def test_chain_applies_round_trips_and_leaves_rls_on_everywhere():
    base = make_url(os.environ["DATABASE_URL"])
    assert base.host in ("localhost", "127.0.0.1", "postgres"), "refusing a non-local database"
    name = f"chain_{uuid.uuid4().hex[:12]}"
    dsn = base.set(drivername="postgresql")

    async def run(target, sql):
        conn = await asyncpg.connect(target.render_as_string(hide_password=False))
        try:
            return await conn.fetch(sql)
        finally:
            await conn.close()

    await run(dsn, f'CREATE DATABASE "{name}"')
    try:
        url = base.set(database=name).render_as_string(hide_password=False)
        _alembic(url, "upgrade", "head")
        _alembic(url, "downgrade", LAST_RELEASED)
        _alembic(url, "upgrade", "head")
        exposed = await run(
            dsn.set(database=name),
            "SELECT relname FROM pg_class WHERE relnamespace = 'public'::regnamespace"
            " AND relkind IN ('r', 'p') AND NOT relrowsecurity",
        )
        assert [r["relname"] for r in exposed] == []
    finally:
        await run(dsn, f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
