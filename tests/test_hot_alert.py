"""Unit tests for the hot-visitor alert gate (pure — no DB/Redis/email)."""

import pytest

from apps.api.services.hot_alert import HIGH_INTENT, should_alert


@pytest.mark.parametrize(
    "country,intent,enabled,expected",
    [
        ("US", 80, True, True),          # the happy path
        ("US", HIGH_INTENT, True, True),  # exactly at the bar
        ("us", 90, True, True),          # case-insensitive country
        ("US", HIGH_INTENT - 1, True, False),  # just below intent bar
        ("US", 95, False, False),        # toggle off
        ("VN", 95, True, False),         # non-US never pings
        (None, 95, True, False),         # missing geo
        ("US", None, True, False),       # missing intent
    ],
)
def test_should_alert(country, intent, enabled, expected) -> None:
    assert should_alert(country, intent, enabled) is expected


async def test_agent_origin_visitor_is_never_named(monkeypatch) -> None:
    """AC10 at the alert call site: an agent-origin identity is alerted about
    generically — its email/name must never reach the owner's inbox."""
    from unittest.mock import AsyncMock, MagicMock

    from apps.api.services import hot_alert as mod

    site = MagicMock(user_id="u1", name="Acme", hot_alert_enabled=True)
    owner = MagicMock(email="owner@example.com")
    site_result, owner_result = MagicMock(), MagicMock()
    site_result.scalar_one_or_none.return_value = site
    owner_result.scalar_one_or_none.return_value = owner
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[site_result, owner_result])

    monkeypatch.setattr(mod, "get_redis", lambda: MagicMock(set=AsyncMock(return_value=True)))
    sender = MagicMock(send=AsyncMock(return_value=True))
    monkeypatch.setattr(mod, "EmailSender", lambda: sender)

    visitor = MagicMock(site_id="site-1", visitor_id="vid-1", country_code="US", intent_score=90)
    identified = MagicMock(
        resolution_provider="rb2b",           # person-level: emailable absent the marker
        source_agent_visit_id="agent-visit",  # …but agent-origin, so never named
        is_abuse_flagged=False,
        full_name="Jane Doe",
        email="jane@example.com",
    )

    assert await mod.maybe_send_hot_alert(db, visitor, identified) is True
    body = sender.send.await_args.kwargs["body_html"]
    assert "A high-intent visitor" in body
    assert "Jane Doe" not in body and "jane@example.com" not in body
