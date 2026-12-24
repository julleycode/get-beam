"""Which IP the automatic re-identify sweep looks up next."""

from datetime import datetime, timedelta

import pytest

from apps.api.services import reidentify_ranker
from apps.api.services.reidentify_ranker import IpEvidence, ip_kind, pick_next_ip

pytestmark = pytest.mark.unit

NOW = datetime(2026, 12, 1, 12, 0)


def _seen(ip: str, *, days_ago: int = 0, **kw) -> IpEvidence:
    return IpEvidence(ip, NOW - timedelta(days=days_ago), **kw)


@pytest.fixture
def kinds(monkeypatch):
    table: dict[str, str] = {}
    monkeypatch.setattr(
        reidentify_ranker, "ip_kind", lambda ip: table.get(ip, "unknown")
    )
    return table


def test_network_kind_outranks_everything_else(kinds):
    kinds.update({"8.8.0.1": "org", "8.8.0.2": "eyeball", "8.8.0.3": "cdn", "8.8.0.4": "datacenter"})
    pool = [
        _seen("8.8.0.4", distinct_days=9),
        _seen("8.8.0.3", distinct_days=9),
        _seen("8.8.0.2", distinct_days=9),
        _seen("8.8.0.5", distinct_days=5),
        _seen("8.8.0.1", days_ago=60),
    ]
    order, tried = [], set()
    while (best := pick_next_ip(pool, tried)) is not None:
        order.append(best.ip)
        tried.add(best.ip)
    assert order == ["8.8.0.1", "8.8.0.5", "8.8.0.2", "8.8.0.3", "8.8.0.4"]


def test_a_steady_old_location_beats_a_fresh_one_off(kinds):
    steady = _seen("8.8.0.1", days_ago=20, distinct_days=6)
    fresh = _seen("8.8.0.2", distinct_days=1, max_scroll=100, pageviews=40)
    assert pick_next_ip([fresh, steady], set()) is steady


def test_order_does_not_depend_on_input_order(kinds):
    pool = [_seen(f"8.8.0.{n}") for n in (3, 1, 2)]
    assert pick_next_ip(pool, set()) == pick_next_ip(pool[::-1], set())


@pytest.mark.parametrize(
    "ip", ["", "nonsense", "10.0.0.4", "127.0.0.1", "192.168.1.9", "::1", "2a09:bac3:1::5"]
)
def test_unusable_addresses_are_never_chosen(kinds, ip):
    assert pick_next_ip([_seen(ip)], set()) is None


def test_excluded_ips_are_never_chosen(kinds):
    assert pick_next_ip([_seen("8.8.0.1")], {"8.8.0.1"}) is None


def test_missing_asn_is_unknown_not_org(monkeypatch):
    """The classifier returns "org" for an unrecognised owner, so a missing ASN
    database would otherwise make every IP look like a company."""
    monkeypatch.setattr(reidentify_ranker, "lookup_asn", lambda ip: (None, None))
    assert ip_kind("8.8.0.1") == "unknown"
