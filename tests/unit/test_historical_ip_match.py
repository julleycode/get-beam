"""An identity-graph record for an older IP is matched against that visit's time."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from apps.api.services.identity_resolver import IdentityResolver

pytestmark = pytest.mark.unit

NOW = datetime(2026, 12, 1, 12, 0)
LAST_WEEK = NOW - timedelta(days=7)


@pytest.mark.parametrize(
    "seen_at, record_at, matches",
    [
        (LAST_WEEK, LAST_WEEK, True),
        (LAST_WEEK, NOW, False),
        (None, NOW, True),
        (None, LAST_WEEK, False),
    ],
)
def test_record_is_compared_with_the_visit_from_that_ip(seen_at, record_at, matches):
    resolver = IdentityResolver(db=None, redis_client=object())
    resolver._active_ip_seen_at = seen_at
    resolver._parse_record_timestamp = lambda record: record_at.replace(tzinfo=timezone.utc)
    visitor = SimpleNamespace(visitor_id="v-1", last_seen=NOW)

    matched, _ = resolver._record_matches_visitor({}, visitor, "leadpipe")

    assert matched is matches
