"""Phase 3a against real Postgres: recorded outcomes change the drafted approach.

The unit lane stubs the aggregate; this proves the flag, the site lookup and the
real query work together.
"""

from unittest.mock import AsyncMock

import pytest

from apps.api.config import settings
from apps.api.models.social_account import Platform
from apps.api.services import ai_reply
from tests.integration.test_engage_memory_privacy import (  # noqa: F401 — fixture
    _draft,
    _owner,
    _reply,
    sessions,
)

pytestmark = pytest.mark.integration


async def test_recorded_outcomes_change_the_preferred_approach(
    sessions, monkeypatch  # noqa: F811
):
    monkeypatch.setattr(ai_reply, "_count_voice_examples", AsyncMock(return_value=9))
    async with sessions() as s:
        owner = await _owner(s, "learn")
        for i in range(ai_reply.OUTCOME_SAMPLE_FLOOR):
            await _reply(
                s, await _draft(s, owner, f"contact{i}", strategy="conversational")
            )
        await s.commit()

        async def preferred() -> str | None:
            result = await ai_reply.determine_draft_mode(
                Platform.twitter, s, owner[0].id
            )
            return result[2]

        monkeypatch.setattr(settings, "engage_outcome_learning_enabled", False)
        assert await preferred() is None
        monkeypatch.setattr(settings, "engage_outcome_learning_enabled", True)
        assert await preferred() == "conversational"
