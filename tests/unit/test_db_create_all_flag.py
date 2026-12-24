"""``DB_CREATE_ALL_ON_BOOT`` decides whether booting the API may write schema."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from apps.api import main
from apps.api.config import Settings


@pytest.fixture
def boot(monkeypatch):
    """Run the real lifespan with the scheduler and the database replaced."""
    monkeypatch.setattr(main, "start_scheduler", lambda: None)
    monkeypatch.setattr(main, "stop_scheduler", lambda: None)
    engine = MagicMock()
    connection = AsyncMock()
    engine.begin.return_value.__aenter__ = AsyncMock(return_value=connection)
    engine.begin.return_value.__aexit__ = AsyncMock(return_value=False)
    engine.dispose = AsyncMock()
    monkeypatch.setattr(main, "engine", engine)

    async def run(enabled: bool):
        monkeypatch.setattr(main.settings, "db_create_all_on_boot", enabled)
        async with main.lifespan(main.app):
            pass
        return engine, connection

    return run


def test_default_keeps_todays_behaviour():
    assert Settings.model_fields["db_create_all_on_boot"].default is True


async def test_on_creates_missing_tables(boot):
    _, connection = await boot(True)
    connection.run_sync.assert_awaited_once_with(main.Base.metadata.create_all)


async def test_off_never_opens_a_transaction(boot):
    engine, connection = await boot(False)
    engine.begin.assert_not_called()
    connection.run_sync.assert_not_awaited()
