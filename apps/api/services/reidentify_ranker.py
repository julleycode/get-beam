"""Pick which of a visitor's IPs to look up next. Pure apart from a local ASN read."""

import ipaddress
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import datetime

from apps.api.services.asn_lookup import lookup_asn
from apps.api.services.company_resolver import is_privacy_relay_ip
from apps.api.services.ip_org_ingest import classify_ip_org_kind

# A priority order, not a filter: home connections still get their turn, because
# the person-graph providers do match residential IPs. "unknown" ranks above
# "eyeball" since it means no evidence, not evidence against.
_KIND_RANK = {"org": 0, "unknown": 1, "eyeball": 2, "cdn": 3, "datacenter": 4}


@dataclass(frozen=True)
class IpEvidence:
    """What one visitor did from one IP. ``last_seen`` is naive UTC."""

    ip: str
    last_seen: datetime
    distinct_days: int = 0
    max_scroll: int = 0
    avg_time: float = 0.0
    pageviews: int = 0


def _is_public(ip: str) -> bool:
    try:
        return ipaddress.ip_address(ip).is_global
    except ValueError:
        return False


def ip_kind(ip: str) -> str:
    asn, org = lookup_asn(ip)
    # Without an ASN the classifier would fall through to "org".
    return "unknown" if asn is None else classify_ip_org_kind(asn, org)


def pick_next_ip(
    evidence: Iterable[IpEvidence], excluded: Collection[str]
) -> IpEvidence | None:
    """Best IP not in ``excluded``, or None when nothing is left to try."""
    usable = [
        e
        for e in evidence
        if e.ip not in excluded and _is_public(e.ip) and not is_privacy_relay_ip(e.ip)
    ]
    # Recency ranks late on purpose: an office IP from last week identifies a
    # company better than today's mobile IP. The IP itself makes the order total.
    return min(
        usable,
        key=lambda e: (
            _KIND_RANK[ip_kind(e.ip)],
            -e.distinct_days,
            -e.max_scroll,
            -e.avg_time,
            -e.pageviews,
            -e.last_seen.timestamp(),
            e.ip,
        ),
        default=None,
    )
