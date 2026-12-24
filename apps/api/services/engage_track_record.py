"""Per-site, per-playbook track record of the replies Beam posted.

``playbook`` is ``Draft.strategy``. This module owns the single definition of a
positive outcome; the strategy selector and the autonomy gate both read it.
"""

from __future__ import annotations

from dataclasses import dataclass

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
