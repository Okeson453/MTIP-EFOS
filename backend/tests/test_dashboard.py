from __future__ import annotations

from mtip.config import Settings
from mtip.dashboard.config import _integration


def test_integration_status_never_returns_secret_values() -> None:
    configured = _integration(True)
    missing = _integration(False)
    public_feed = _integration(False, public_feed=True)
    assert configured["value"] is None
    assert missing["status"] == "unconfigured"
    assert public_feed["status"] == "public_feed"
    assert configured["secret_present"] is True
    assert missing["secret_present"] is False


def test_settings_expose_configuration_flags_without_secret_strings() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
        telegram_bot_token=None,
        telegram_chat_id=None,
    )
    assert settings.telegram_configured is False
    assert settings.grok_configured is False
    assert settings.keyed_providers()["birdeye"] is False
