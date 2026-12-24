from __future__ import annotations

import pytest
from pydantic import ValidationError

from mtip.config import Settings, reset_settings_cache


def test_default_settings_are_paper_mode() -> None:
    reset_settings_cache()
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
    )
    assert settings.trading_mode == "paper"
    assert settings.live_trading_enabled is False
    assert settings.signer_enabled is False
    assert str(settings.max_position_pct) == "0.10"
    assert "mainnet-beta.solana.com" in settings.solana_rpc_urls
    assert settings.keyed_providers()["helius"] is False
    endpoints = settings.solana_rpc_endpoints()
    assert endpoints[0].startswith("https://")


def test_rejects_non_async_database_url() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="postgresql://mtip:mtip@localhost:5432/mtip")


def test_live_mode_requires_explicit_enablement() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
            trading_mode="live",
            live_trading_enabled=False,
        )


def test_live_trading_requires_signer() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
            trading_mode="live",
            live_trading_enabled=True,
            signer_enabled=False,
        )


def test_production_rejects_dev_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            environment="production",
            database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
            secret_key="dev-only-change-me-not-for-production",
        )
