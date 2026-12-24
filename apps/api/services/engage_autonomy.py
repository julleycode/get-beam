"""The pure decision behind unattended replies (engage-learning-agent Phase 3a).

**Nothing calls this yet.** Shipping it sends nothing: there is no driver, no
sender and no configuration here. The first caller is Phase 3b, and
``tests/unit/test_engage_autonomy.py`` fails if anything imports it before then.

The decision depends only on measured history plus two thresholds the caller
passes in. A model's own confidence is deliberately not an input: a generator must
not be able to vouch for itself.

Starting thresholds Phase 3b must declare in ITS config block, to be tuned from
observed data: ``min_outcomes=20``, ``min_positive_rate=0.4``.
"""

from dataclasses import dataclass
from typing import Optional

# PlaybookStats carries the one definition of "positive" (a reply back or an
# attributed visit; never likes) and counts distinct contacts, not events.
from apps.api.services.engage_track_record import PlaybookStats


@dataclass(frozen=True)
class AutonomyDecision:
    allowed: bool
    # "insufficient_history" | "below_positive_rate" | "threshold_met"
    reason: str
    sample_n: int
    positive_rate: float


def autonomy_gate(
    stats: Optional[PlaybookStats], min_outcomes: int, min_positive_rate: float
) -> AutonomyDecision:
    """Has this playbook, on this site, earned the right to act unattended?

    ``stats`` is None when the playbook was never used. No evidence is always a
    refusal, even if a caller misconfigures ``min_outcomes`` to zero.
    """
    sample_n = stats.sample_size if stats else 0
    rate = (stats.positive_rate if stats else None) or 0.0
    if (
        stats is None
        or stats.positive_rate is None
        or sample_n < 1
        or sample_n < min_outcomes
    ):
        return AutonomyDecision(False, "insufficient_history", sample_n, rate)
    if rate < min_positive_rate:
        return AutonomyDecision(False, "below_positive_rate", sample_n, rate)
    return AutonomyDecision(True, "threshold_met", sample_n, rate)
