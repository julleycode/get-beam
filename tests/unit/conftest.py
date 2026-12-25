"""Stand-ins for the database, so a unit test behaves the same on every machine.

What they stand in for is tested on real Postgres in
tests/integration/test_previous_identities.py and test_enrichment_resilience_flow.py.
"""

from collections import Counter
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import fakeredis.aioredis
import pytest
from sqlalchemy import func, select

from apps.api.models.visitor import IdentifiedVisitor


class Claims:
    """Today's rows of services/daily_cap.py, counted by cap name."""

    def __init__(self):
        self.used: Counter[str] = Counter()
        self.down = False

    @asynccontextmanager
    async def session(self):
        if self.down:
            raise ConnectionError("database is down")
        yield self

    async def scalar(self, statement):
        return self.used[statement.compile().params["operation_1"]]

    def add(self, row):
        assert row.site_id is None
        self.used[row.operation] += 1

    async def commit(self):
        pass


@pytest.fixture(autouse=True)
def claims(monkeypatch) -> Claims:
    fake = Claims()
    redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr("apps.api.services.daily_cap.async_session", fake.session)
    monkeypatch.setattr("apps.api.services.daily_cap.get_redis", lambda: redis)
    return fake


@pytest.fixture(autouse=True)
def _the_same_person(monkeypatch):
    """Nobody is erased or replaced while a unit test runs."""
    for name, answer in {
        "apps.api.services.enricher.still_current": True,
        "apps.api.services.enricher.set_strays_aside": None,
        "apps.api.services.enricher.current_identity": ("jane@acme.example", "Jane Doe"),
        "apps.api.services.enricher.forget_if_erased": None,
        "apps.api.services.social_resolver.still_current": True,
        "apps.api.services.auto_drafter.still_current": True,
        "apps.api.services.auto_drafter.current_identity": ("jane@acme.example", "Jane Doe"),
        "apps.api.services.identity_resolver.settle_identity_change": False,
        "apps.api.services.identity_resolver.IdentityResolver._own_identity": None,
    }.items():
        monkeypatch.setattr(name, AsyncMock(return_value=answer))

    async def join(_db, visitor, canonical):
        visitor.canonical_visitor_id = canonical.visitor_id

    async def lock(db, visitor, *, email=None):
        if not email:
            return None
        # The lookup of the real lock_people: a test's database may read the statement.
        found = await db.execute(
            select(IdentifiedVisitor).where(
                IdentifiedVisitor.site_id == visitor.site_id,
                func.lower(IdentifiedVisitor.email) == email,
                IdentifiedVisitor.visitor_id != visitor.visitor_id,
            )
        )
        return found.scalar_one_or_none()

    monkeypatch.setattr("apps.api.services.identity_resolver.join_visitor", join)
    monkeypatch.setattr("apps.api.services.identity_resolver.lock_people", lock)
