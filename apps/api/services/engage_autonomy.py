"""Decides whether observed history would justify sending without a human.

Pure on purpose: the inputs are measured outcomes and two thresholds, so no model
output or stated confidence can influence the answer. Nothing calls this yet; the
autonomous-send phase is its first caller.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:
    from apps.api.services.engage_track_record import StrategyStats


class AutonomyDecision(TypedDict):
    allowed: bool
    reason: str
    sample_n: int
    positive_rate: float


def autonomy_gate(
    stats: StrategyStats | None, min_outcomes: int, min_positive_rate: float
) -> AutonomyDecision:
    """Allow only when enough distinct contacts were observed and enough reacted.

    Suggested thresholds are 20 and 0.4: conservative placeholders the caller must
    tune from real data.
    """
    sample_n = stats.sample_n if stats else 0
    rate = stats.positive_rate if stats else 0.0
    if sample_n == 0 or sample_n < min_outcomes:
        reason = "insufficient_history"
    elif rate < min_positive_rate:
        reason = "below_positive_rate"
    else:
        reason = "track_record_met"
    return {
        "allowed": reason == "track_record_met",
        "reason": reason,
        "sample_n": sample_n,
        "positive_rate": rate,
    }
