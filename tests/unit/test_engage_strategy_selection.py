"""AC-13: measured outcomes change which reply strategy is preferred."""

import random
from unittest.mock import AsyncMock

import pytest

from apps.api.config import settings
from apps.api.models.social_account import Platform
from apps.api.services import ai_reply
from apps.api.services.ai_reply import (
    DRAFT_STRATEGIES,
    OUTCOME_FLOOR,
    determine_draft_mode,
    select_strategy_from_outcomes,
)
from apps.api.services.engage_track_record import StrategyStats

pytestmark = pytest.mark.unit


def _stats(strategy: str, sample_n: int, positive: int) -> StrategyStats:
    return StrategyStats(strategy, sample_n=sample_n, positive_contacts=positive)


WINNER = [_stats("direct", 20, 2), _stats("thought_provoking", 20, 12)]


@pytest.fixture
def confident(monkeypatch):
    """A user past the learning phase whose approvals favour "direct"."""
    monkeypatch.setattr(ai_reply, "_count_voice_examples", AsyncMock(return_value=9))
    monkeypatch.setattr(ai_reply, "_get_generation_count", AsyncMock(return_value=3))
    monkeypatch.setattr(ai_reply, "_get_preferred_strategy", AsyncMock(return_value="direct"))
    monkeypatch.setattr(settings, "engage_outcome_learning_enabled", True)


async def test_approach_selection_shifts_with_outcome_history(confident):
    """Replay seeded outcomes: the real winner's share grows as history accrues."""
    rng = random.Random(7)
    true_rate = {"direct": 0.1, "conversational": 0.2, "thought_provoking": 0.7}
    seen = dict.fromkeys(DRAFT_STRATEGIES, (0, 0))
    picks = []
    for _ in range(60):
        for name, (n, hits) in seen.items():
            seen[name] = (n + 1, hits + (rng.random() < true_rate[name]))
        stats = [_stats(name, n, hits) for name, (n, hits) in seen.items()]
        _, strategies, preferred = await determine_draft_mode(
            Platform.twitter, outcome_stats=stats
        )
        assert strategies == [preferred]
        picks.append(preferred)

    assert set(picks[: OUTCOME_FLOOR - 1]) == {"direct"}
    early, late = picks[:20], picks[-20:]
    assert late.count("thought_provoking") > early.count("thought_provoking")
    assert late.count("thought_provoking") == 20


async def test_selection_unchanged_when_learning_flag_off(confident, monkeypatch):
    monkeypatch.setattr(settings, "engage_outcome_learning_enabled", False)
    with_stats = await determine_draft_mode(Platform.twitter, outcome_stats=WINNER)
    assert with_stats == await determine_draft_mode(Platform.twitter)
    assert with_stats == ("confident", ["direct"], "direct")


async def test_approval_signal_wins_below_outcome_floor(confident):
    async def preferred(n: int) -> str | None:
        stats = [_stats("thought_provoking", n, n)]
        return (await determine_draft_mode(Platform.twitter, outcome_stats=stats))[2]

    assert await preferred(OUTCOME_FLOOR - 1) == "direct"
    assert await preferred(OUTCOME_FLOOR) == "thought_provoking"


async def test_learning_mode_still_explores_every_strategy(confident, monkeypatch):
    monkeypatch.setattr(ai_reply, "_count_voice_examples", AsyncMock(return_value=0))
    assert await determine_draft_mode(Platform.twitter, outcome_stats=WINNER) == (
        "learning",
        list(DRAFT_STRATEGIES),
        None,
    )


async def test_staleness_recheck_still_offers_an_alternative(confident, monkeypatch):
    monkeypatch.setattr(ai_reply, "_get_generation_count", AsyncMock(return_value=10))
    _, strategies, preferred = await determine_draft_mode(
        Platform.twitter, outcome_stats=WINNER
    )
    assert preferred == "thought_provoking"
    assert len(strategies) == 2 and strategies[0] == "thought_provoking"


def test_selector_ignores_unknown_and_never_positive_strategies():
    assert select_strategy_from_outcomes([]) is None
    assert select_strategy_from_outcomes([_stats("direct", 50, 0)]) is None
    assert select_strategy_from_outcomes([_stats("helpful", 50, 50)]) is None


def test_selector_is_order_independent():
    tied = [_stats("direct", 10, 5), _stats("conversational", 20, 10)]
    assert select_strategy_from_outcomes(tied) == "conversational"
    assert select_strategy_from_outcomes(tied[::-1]) == "conversational"
