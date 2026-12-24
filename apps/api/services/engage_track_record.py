"""Per-playbook track record for one site (engage-learning-agent Phase 2, AC-8).

Computed at read time from ``engage_outcomes``. There is deliberately no stats
table: a materialized copy is one more thing that can silently stop updating.

``playbook == Draft.strategy``. Keyed on site x playbook only; the SPEC's segment
dimension has no data source in this repo (KG-2).

**How the rate is counted.** Per distinct CONTACT, not per event, so one chatty
person cannot look like five successes. Rows whose contact is unknown add at most
ONE to the denominator and never to the numerator, which makes the figure
slightly conservative. When no contact is known the rate is None, not zero.

Rows with a NULL ``site_id`` never match a site and are therefore excluded.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models.draft import Draft, DraftStatus
from apps.api.models.engage_outcome import EngageOutcome

# THE definition of a positive outcome. Import it; never restate it. Likes and
# other counters (`metrics_snapshot`) are measured but are never positive.
POSITIVE_OUTCOME_TYPES: tuple[str, ...] = ("reply_received", "attributed_visit")


@dataclass(frozen=True)
class PlaybookStats:
    strategy: str
    sends: int
    replies_back: int
    positive_outcomes: int
    # Distinct contacts measured (unknown contacts collapse to one).
    sample_size: int
    positive_contacts: int
    positive_rate: Optional[float]


async def compute_track_record(
    db: AsyncSession,
    site_id: str,
    *,
    since: Optional[datetime] = None,
    until: Optional[datetime] = None,
) -> list[PlaybookStats]:
    """Stats per strategy for a site, optionally over ``[since, until)``.

    Read-only. The caller must already have authorized access to ``site_id``.
    """
    contact = EngageOutcome.contact_bidx
    positive = EngageOutcome.outcome_type.in_(POSITIVE_OUTCOME_TYPES)
    outcomes = (
        select(
            EngageOutcome.strategy,
            func.count().filter(EngageOutcome.outcome_type == "reply_received"),
            func.count().filter(positive),
            func.count(contact.distinct()),
            func.count(contact.distinct()).filter(positive),
            func.count().filter(contact.is_(None)),
        )
        .where(EngageOutcome.site_id == site_id, EngageOutcome.strategy.isnot(None))
        .group_by(EngageOutcome.strategy)
    )
    # A reply nobody reacted to may have no outcome row, so sends come from the
    # drafts themselves rather than being inferred from outcomes.
    sent = (
        select(Draft.strategy, func.count())
        .where(
            Draft.site_id == site_id,
            Draft.status == DraftStatus.sent,
            Draft.strategy.isnot(None),
        )
        .group_by(Draft.strategy)
    )
    if since is not None:
        outcomes = outcomes.where(EngageOutcome.created_at >= since)
        sent = sent.where(Draft.sent_at >= since)
    if until is not None:
        outcomes = outcomes.where(EngageOutcome.created_at < until)
        sent = sent.where(Draft.sent_at < until)

    measured = {row[0]: row[1:] for row in (await db.execute(outcomes)).all()}
    sends = {row[0]: row[1] for row in (await db.execute(sent)).all()}

    stats: list[PlaybookStats] = []
    for strategy in sorted(measured.keys() | sends.keys()):
        replies, positives, known, positive_contacts, unknown_rows = measured.get(
            strategy, (0, 0, 0, 0, 0)
        )
        sample = known + (1 if unknown_rows else 0)
        stats.append(
            PlaybookStats(
                strategy=strategy,
                sends=sends.get(strategy, 0),
                replies_back=replies,
                positive_outcomes=positives,
                sample_size=sample,
                positive_contacts=positive_contacts,
                positive_rate=positive_contacts / sample if known else None,
            )
        )
    return stats
