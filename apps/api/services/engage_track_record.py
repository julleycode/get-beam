"""Per-site, per-playbook track record of the replies Beam posted.

``playbook`` is ``Draft.strategy``. This module owns the single definition of a
positive outcome; the strategy selector and the autonomy gate both read it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.models.draft import Draft, DraftStatus
from apps.api.models.engage_outcome import EngageOutcome

# Likes are deliberately absent: they are cheap and never count as success.
POSITIVE_OUTCOMES: tuple[str, ...] = ("reply_received", "attributed_visit")


@dataclass(frozen=True)
class StrategyStats:
    """Observed history of one strategy on one site.

    ``sample_n`` and ``positive_contacts`` count DISTINCT CONTACTS, not replies,
    so replying to one friendly account many times cannot build a track record.
    """

    strategy: str
    sends: int = 0
    replies: int = 0
    positive_outcomes: int = 0
    sample_n: int = 0
    positive_contacts: int = 0

    @property
    def positive_rate(self) -> float:
        return self.positive_contacts / self.sample_n if self.sample_n else 0.0


async def compute_track_record(
    db: AsyncSession, site_id: str, since: datetime | None = None
) -> list[StrategyStats]:
    """Measure every strategy the site has sent with, live (no stats table).

    Starts from sent drafts so that replies nobody reacted to are counted, and reads
    the strategy there because attributed visits do not carry it. Outcomes without a
    contact key all share one bucket: they add at most one contact, which understates
    the record rather than inflating it.
    """
    contact = func.coalesce(EngageOutcome.contact_bidx, "")
    positive = EngageOutcome.outcome_type.in_(POSITIVE_OUTCOMES)
    stmt = (
        select(
            Draft.strategy,
            func.count(Draft.id.distinct()),
            func.count(EngageOutcome.id).filter(
                EngageOutcome.outcome_type == "reply_received"
            ),
            func.count(EngageOutcome.id).filter(positive),
            func.count(contact.distinct()).filter(EngageOutcome.id.isnot(None)),
            func.count(contact.distinct()).filter(positive),
        )
        .outerjoin(EngageOutcome, EngageOutcome.draft_id == Draft.id)
        .where(
            Draft.site_id == site_id,
            Draft.status == DraftStatus.sent,
            Draft.strategy.isnot(None),
        )
        .group_by(Draft.strategy)
        .order_by(Draft.strategy)
    )
    if since is not None:
        stmt = stmt.where(Draft.sent_at >= since)
    return [StrategyStats(*row) for row in (await db.execute(stmt)).all()]
