from __future__ import annotations

from datetime import UTC, datetime

import pytest

from mtip.aal.reports import book_sample_state, daily_period, weekly_period
from mtip.aal.telegram import TelegramSender
from mtip.aal.types import AAL_NOTE
from mtip.config import Settings, reset_settings_cache
from mtip.security.audit import GENESIS_HASH, compute_event_hash, sha256_hex


def _settings(**overrides: object) -> Settings:
    reset_settings_cache()
    payload: dict[str, object] = {
        "_env_file": None,
        "database_url": "postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
    }
    payload.update(overrides)
    return Settings(**payload)  # type: ignore[arg-type]


def test_telegram_unconfigured_without_credentials() -> None:
    sender = TelegramSender(_settings())
    payload = sender.status_payload()
    assert sender.configured is False
    assert payload["status"] == "unconfigured"
    assert payload["sent"] is False
    assert payload["configured"] is False


@pytest.mark.asyncio
async def test_telegram_send_never_fabricates_receipt_when_unconfigured() -> None:
    sender = TelegramSender(_settings())
    result = await sender.send("should not send")
    assert result.sent is False
    assert result.status == "unconfigured"
    assert result.provider_message_id is None


def test_telegram_requires_both_token_and_chat() -> None:
    token_only = TelegramSender(_settings(telegram_bot_token="token-only"))
    chat_only = TelegramSender(_settings(telegram_chat_id="123"))
    both = TelegramSender(_settings(telegram_bot_token="token", telegram_chat_id="123"))
    assert token_only.configured is False
    assert chat_only.configured is False
    assert both.configured is True


def test_daily_and_weekly_periods_are_utc_aligned() -> None:
    now = datetime(2026, 12, 24, 18, 30, tzinfo=UTC)
    daily_start, daily_end = daily_period(now)
    weekly_start, weekly_end = weekly_period(now)
    assert daily_start == datetime(2026, 12, 24, 0, 0, tzinfo=UTC)
    assert daily_end == datetime(2026, 12, 25, 0, 0, tzinfo=UTC)
    assert weekly_start == datetime(2026, 12, 21, 0, 0, tzinfo=UTC)
    assert weekly_end == datetime(2026, 12, 28, 0, 0, tzinfo=UTC)


@pytest.mark.asyncio
async def test_weekly_strategy_report_reads_nested_win_rate() -> None:
    from mtip.aal.reports import build_weekly_strategy

    class _Engine:
        async def strategy_attribution(self) -> list[dict[str, object]]:
            return [
                {
                    "book": "paper",
                    "result_label": "paper",
                    "key": "hybrid-intelligence",
                    "family": "hybrid",
                    "sample_state": "sampled",
                    "realized_pnl": {"available": True, "value": "1.25"},
                    "performance": {
                        "win_rate": {"available": True, "value": "0.500000", "state": "available"}
                    },
                    "live_realized_pnl": False,
                }
            ]

    report = await build_weekly_strategy(_Engine())  # type: ignore[arg-type]
    assert report["strategies"][0]["win_rate"]["value"] == "0.500000"
    assert report["strategies"][0]["live_realized_pnl"] is False


def test_report_sample_state_never_invents_pnl() -> None:
    unconfigured = book_sample_state(
        {
            "capital_state": "unconfigured",
            "pnl": {"realized": {"available": False, "value": None, "reason": "unconfigured"}},
        }
    )
    sampled = book_sample_state(
        {
            "capital_state": "available",
            "pnl": {"realized": {"available": True, "value": "1.25", "reason": None}},
        }
    )
    missing = book_sample_state(
        {
            "capital_state": "available",
            "pnl": {
                "realized": {"available": False, "value": None, "reason": "insufficient_sample"}
            },
        }
    )
    assert unconfigured == "unconfigured"
    assert sampled == "sampled"
    assert missing == "insufficient_sample"
    assert "never fabricate PnL" in AAL_NOTE


def test_audit_hash_changes_when_payload_is_tampered() -> None:
    payload_hash = sha256_hex('{"ok":true}')
    original = compute_event_hash(
        prev_hash=GENESIS_HASH,
        occurred_at="2026-12-24T00:00:00+00:00",
        actor="system",
        action="aal.cycle",
        resource_type="aal",
        resource_id="default",
        payload_hash=payload_hash,
    )
    tampered = compute_event_hash(
        prev_hash=GENESIS_HASH,
        occurred_at="2026-12-24T00:00:00+00:00",
        actor="system",
        action="aal.cycle",
        resource_type="aal",
        resource_id="default",
        payload_hash=sha256_hex('{"ok":false}'),
    )
    assert original != tampered
