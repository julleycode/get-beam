"""Outcome-driven approach selection (engage-learning-agent Phase 3a, AC-13).

The two flag-ON tests run against the real ``settings`` value: they skip while the
flag is OFF, so run this file again with ENGAGE_OUTCOME_LEARNING_ENABLED=true.
"""

import uuid
from unittest.mock import AsyncMock

import pytest

from apps.api.config import Settings, settings
from apps.api.models.social_account import Platform
from apps.api.services import ai_reply
from apps.api.services.ai_reply import (
    OUTCOME_SAMPLE_FLOOR,
    determine_draft_mode,
    select_strategy_from_outcomes,
)
from apps.api.services.engage_track_record import PlaybookStats

pytestmark = pytest.mark.unit

requires_learning_flag = pytest.mark.skipif(
    not settings.engage_outcome_learning_enabled,
    reason="run with ENGAGE_OUTCOME_LEARNING_ENABLED=true",
)


def _stats(strategy: str, sample: int, positive: int) -> PlaybookStats:
    return PlaybookStats(
        strategy=strategy,
        sends=sample,
        replies_back=positive,
        positive_outcomes=positive,
        sample_size=sample,
        positive_contacts=positive,
        positive_rate=positive / sample if sample else None,
    )


class _Db:
    def begin_nested(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


@pytest.fixture
def world(monkeypatch):
    """A confident-mode user who approves 'direct'; `history` is what was measured."""
    from apps.api.services import engage_track_record, engagement_tracker

    history: list[PlaybookStats] = []
    reads = AsyncMock(side_effect=lambda db, site_id: history)
    monkeypatch.setattr(ai_reply, "_count_voice_examples", AsyncMock(return_value=9))
    monkeypatch.setattr(ai_reply, "_get_generation_count", AsyncMock(return_value=1))
    monkeypatch.setattr(
        ai_reply, "_get_preferred_strategy", AsyncMock(return_value="direct")
    )
    monkeypatch.setattr(
        engagement_tracker, "derive_draft_site_id", AsyncMock(return_value="site")
    )
    monkeypatch.setattr(engage_track_record, "compute_track_record", reads)
    return history, reads


async def _choose() -> list[str]:
    mode, strategies, preferred = await determine_draft_mode(
        Platform.twitter, _Db(), uuid.uuid4()
    )
    assert mode == "confident" and preferred == strategies[0]
    return strategies


@requires_learning_flag
async def test_approach_selection_shifts_with_outcome_history(world):
    history, _ = world
    assert await _choose() == ["direct"], "no history: approvals decide"
    history[:] = [_stats("direct", 20, 2), _stats("conversational", 20, 9)]
    assert await _choose() == ["conversational"]
    history[:] = [_stats("direct", 20, 15), _stats("conversational", 20, 9)]
    assert await _choose() == ["direct"]


@requires_learning_flag
async def test_approval_signal_wins_below_outcome_floor(world):
    history, _ = world
    history[:] = [_stats("conversational", OUTCOME_SAMPLE_FLOOR - 1, 4)]
    assert await _choose() == ["direct"]
    history[:] = [_stats("conversational", OUTCOME_SAMPLE_FLOOR, 4)]
    assert await _choose() == ["conversational"]


async def test_selection_unchanged_when_learning_flag_off(world, monkeypatch):
    history, reads = world
    history[:] = [_stats("conversational", 50, 50)]
    monkeypatch.setattr(settings, "engage_outcome_learning_enabled", False)
    assert await _choose() == ["direct"]
    reads.assert_not_awaited()


async def test_a_failed_lookup_falls_back_to_approvals(world, monkeypatch):
    _, reads = world
    monkeypatch.setattr(settings, "engage_outcome_learning_enabled", True)
    reads.side_effect = RuntimeError("db down")
    assert await _choose() == ["direct"]
    reads.assert_awaited_once()


async def test_learning_mode_is_untouched_by_the_flag(world, monkeypatch):
    history, reads = world
    history[:] = [_stats("conversational", 50, 50)]
    monkeypatch.setattr(settings, "engage_outcome_learning_enabled", True)
    monkeypatch.setattr(ai_reply, "_count_voice_examples", AsyncMock(return_value=0))
    mode, strategies, _ = await determine_draft_mode(
        Platform.twitter, _Db(), uuid.uuid4()
    )
    assert (mode, strategies) == ("learning", list(ai_reply.DRAFT_STRATEGIES))
    reads.assert_not_awaited()


@pytest.mark.parametrize(
    "stats,winner",
    [
        ([], None),
        ([_stats("direct", 50, 0)], None),
        ([_stats("not-a-strategy", 50, 50)], None),
        ([_stats("direct", 10, 5), _stats("conversational", 20, 10)], "conversational"),
        ([_stats("conversational", 10, 5), _stats("direct", 10, 5)], "direct"),
    ],
)
def test_selector_edge_cases_are_order_independent(stats, winner):
    assert select_strategy_from_outcomes(stats) == winner
    assert select_strategy_from_outcomes(reversed(stats)) == winner


def test_phase_adds_exactly_one_flag_and_no_autonomy_settings():
    fields = Settings.model_fields
    assert fields["engage_outcome_learning_enabled"].default is False
    assert not [name for name in fields if name.startswith("engage_autonomy")]
