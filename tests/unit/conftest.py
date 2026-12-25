"""Stand-ins for the database, so a unit test behaves the same on every machine.

What they stand in for is tested on real Postgres in
tests/integration/test_person_change.py and test_enrichment_resilience_flow.py.
"""

from collections import Counter
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest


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

    @asynccontextmanager
    async def begin(self):
        yield

    async def execute(self, _statement, params=None):
        if params:  # the lock names the cap about to be counted
            self.name = params["key"].partition(":")[2]

    async def scalar(self, _statement):
        return self.used[self.name]

    def add(self, row):
        assert row.operation == self.name and row.site_id is None
        self.used[row.operation] += 1


@pytest.fixture(autouse=True)
def claims(monkeypatch) -> Claims:
    fake = Claims()
    monkeypatch.setattr("apps.api.services.daily_cap.async_session", fake.session)
    return fake


@pytest.fixture(autouse=True)
def _the_same_person(monkeypatch):
    """Nobody is erased or replaced while a unit test runs."""
    for name, answer in {
        "apps.api.services.enricher.still_current": True,
        "apps.api.services.enricher.describes_someone_else": False,
        "apps.api.services.enricher.current_email": "jane@acme.example",
        "apps.api.services.enricher.forget_if_erased": None,
        "apps.api.services.social_resolver.still_current": True,
        "apps.api.services.identity_resolver.lock_visitor": True,
        "apps.api.services.identity_resolver.IdentityResolver._own_identity": None,
    }.items():
        monkeypatch.setattr(name, AsyncMock(return_value=answer))
