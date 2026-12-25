"""One provider tier down, the other answering: the retry must actually run.

Requires: PostgreSQL + Redis.

The tier that answered writes a ResolutionLog row. The 30-day recency gate reads
that row, so before the fix every retry the deferral scheduled returned early:
the visitor stayed `anonymous`, held a sweep slot, and was never looked up again.
These tests keep the real ledger and the real gate.
"""

import uuid
from datetime import datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import func, select

from apps.api.config import settings
from apps.api.models.visitor import ResolutionLog, Visitor
from apps.api.services.identity_providers.base import ProviderUnavailableError
from apps.api.services.identity_resolver import (
    RESOLUTION_DEFER_BACKOFF,
    IdentityResolver,
)

pytestmark = pytest.mark.integration

MAX_DISPATCHES = len(RESOLUTION_DEFER_BACKOFF) + 1


@pytest.fixture(autouse=True)
def _providers(monkeypatch):
    """One provider per tier, so 'tier down' and 'provider down' coincide."""
    for name, value in {
        "leadpipe_enabled": False,
        "capturify_enabled": False,
        "rb2b_enabled": True,
        "rb2b_api_key": "k",
        "pdl_ip_enabled": True,
        "people_data_labs_api_key": "k",
        "ipinfo_enabled": False,
        "ipinfo_token": "",
    }.items():
        monkeypatch.setattr(settings, name, value)


@pytest_asyncio.fixture
async def visitor(test_db):
    row = Visitor(
        site_id=f"partial_{uuid.uuid4().hex[:8]}",
        visitor_id=f"v-{uuid.uuid4().hex[:10]}",
        identity_status="anonymous",
        ip_address=f"8.8.{uuid.uuid4().int % 250}.{uuid.uuid4().int % 250}",
        intent_score=80,
        first_seen=datetime.utcnow(),
        last_seen=datetime.utcnow(),
    )
    test_db.add(row)
    await test_db.commit()
    return row


def _resolver(db, *, person_down: bool, ip_down: bool):
    calls = {"person": 0, "ip": 0}

    def _provider(tier: str, down: bool):
        async def _call(_visitor):
            calls[tier] += 1
            if down:
                raise ProviderUnavailableError("HTTP 403")
            return None

        return _call

    resolver = IdentityResolver(db)
    resolver._call_rb2b_api = _provider("person", person_down)
    resolver._call_pdl_ip_enrich = _provider("ip", ip_down)
    return resolver, calls


async def _run_until_final(db, resolver, visitor) -> int:
    """Resolve on schedule until the visitor leaves `anonymous`. Returns runs."""
    for run in range(1, 20):
        await resolver.resolve(visitor)
        if visitor.identity_status != "anonymous":
            return run
        assert visitor.resolution_defer_count == run
        visitor.resolution_deferred_until = datetime.utcnow() - timedelta(seconds=1)
        await db.commit()
    raise AssertionError("never reached a final state")


@pytest.mark.parametrize(
    "down", [{"person_down": True, "ip_down": False}, {"person_down": False, "ip_down": True}]
)
async def test_partial_outage_retries_on_schedule_then_stops(test_db, visitor, down):
    resolver, calls = _resolver(test_db, **down)

    runs = await _run_until_final(test_db, resolver, visitor)

    assert runs == MAX_DISPATCHES
    assert visitor.identity_status == "unresolvable"
    assert visitor.resolution_deferred_until is None
    assert visitor.resolution_defer_count == 0
    # The dead tier is asked every time; nothing is ever asked more often.
    assert max(calls.values()) == MAX_DISPATCHES

    # Final means final: the 30-day gate is back in force.
    before = dict(calls)
    visitor.identity_status = "anonymous"
    await resolver.resolve(visitor)
    assert calls == before


async def test_partial_outage_recovers_when_the_tier_comes_back(test_db, visitor):
    down, _ = _resolver(test_db, person_down=True, ip_down=False)
    await down.resolve(visitor)
    assert visitor.identity_status == "anonymous"
    visitor.resolution_deferred_until = datetime.utcnow() - timedelta(seconds=1)
    await test_db.commit()

    up, calls = _resolver(test_db, person_down=False, ip_down=False)
    await up.resolve(visitor)

    assert calls["person"] == 1
    assert visitor.identity_status == "unresolvable"
    assert visitor.resolution_defer_count == 0


async def test_a_deferral_still_waiting_does_not_open_the_gate(test_db, visitor):
    resolver, calls = _resolver(test_db, person_down=True, ip_down=False)
    await resolver.resolve(visitor)
    before = dict(calls)

    await resolver.resolve(visitor)

    assert calls == before
    assert visitor.resolution_defer_count == 1


async def test_both_tiers_down_is_unchanged(test_db, visitor):
    resolver, calls = _resolver(test_db, person_down=True, ip_down=True)

    runs = await _run_until_final(test_db, resolver, visitor)

    assert runs == MAX_DISPATCHES
    assert calls == {"person": MAX_DISPATCHES, "ip": MAX_DISPATCHES}
    assert visitor.identity_status == "unresolvable"
    logs = await test_db.execute(
        select(func.count())
        .select_from(ResolutionLog)
        .where(ResolutionLog.visitor_id == visitor.visitor_id)
    )
    assert logs.scalar_one() == 0
