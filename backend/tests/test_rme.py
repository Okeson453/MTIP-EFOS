from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

from mtip.config import Settings
from mtip.rme.checks import (
    evaluate_during_execution,
    evaluate_post_execution,
    evaluate_pre_trade,
    should_trigger_stop,
    stop_price,
    trailing_activated,
    trailing_stop_price,
)
from mtip.rme.limits import limits_from_settings
from mtip.rme.sizing import size_position
from mtip.rme.types import PreTradeContext
from mtip.security.rbac import Permission, RoleName, has_permission


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
    )


def _context(**overrides: object) -> PreTradeContext:
    payload: dict[str, object] = {
        "mode": "paper",
        "integrity_reliable": True,
        "integrity_reasons": (),
        "capital_usd": Decimal("10000"),
        "capital_source": "owner_configured_paper_capital",
        "open_position_count": 0,
        "daily_loss_pct": Decimal("0"),
        "daily_loss_source": "empty_ledger",
        "drawdown_pct": Decimal("0"),
        "drawdown_source": "empty_ledger",
        "liquidity_usd": Decimal("80000"),
        "slippage_bps": None,
        "mcie_verdict": "pass",
        "strategy_enabled": True,
        "chain_exposure_usd": Decimal("0"),
        "strategy_exposure_usd": Decimal("0"),
        "cluster_exposure_usd": Decimal("0"),
        "correlation_status": "verified",
        "requested_size_usd": None,
        "side": "buy",
        "token_id": uuid4(),
    }
    payload.update(overrides)
    return PreTradeContext(**payload)  # type: ignore[arg-type]


def test_position_size_is_capped_at_ten_percent() -> None:
    limits = limits_from_settings(_settings())
    sized, reason = size_position(
        capital_usd=Decimal("10000"),
        requested_size_usd=Decimal("5000"),
        limits=limits,
    )
    assert reason is None
    assert sized == Decimal("1000.00000000")


def test_missing_capital_fails_closed() -> None:
    limits = limits_from_settings(_settings())
    sized, reason = size_position(
        capital_usd=None,
        requested_size_usd=None,
        limits=limits,
    )
    assert sized is None
    assert reason == "capital_unavailable"


def test_pre_trade_approves_when_all_gates_pass() -> None:
    result = evaluate_pre_trade(_context(), limits_from_settings(_settings()))
    assert result.decision == "approve"
    assert result.sized_usd == Decimal("1000.00000000")


def test_emergency_mode_suspends_new_entries() -> None:
    result = evaluate_pre_trade(
        _context(mode="emergency_suspension"),
        limits_from_settings(_settings()),
    )
    assert result.decision == "suspend"
    assert "emergency_suspension_blocks_new_entries" in result.reasons


def test_emergency_mode_allows_risk_reducing_sells() -> None:
    result = evaluate_pre_trade(
        _context(mode="emergency_suspension", side="sell", requested_size_usd=Decimal("250")),
        limits_from_settings(_settings()),
    )
    assert result.decision == "approve"
    assert "emergency_risk_reducing_exit_authorized" in result.reasons


def test_integrity_failure_blocks_new_entries() -> None:
    result = evaluate_pre_trade(
        _context(integrity_reliable=False, integrity_reasons=("rpc down",)),
        limits_from_settings(_settings()),
    )
    assert result.decision == "reject"
    assert "market_data_integrity_failed" in result.reasons


def test_unconfigured_capital_rejects_new_entries() -> None:
    result = evaluate_pre_trade(
        _context(capital_usd=None, capital_source="paper_capital_unconfigured"),
        limits_from_settings(_settings()),
    )
    assert result.decision == "reject"
    assert "capital_unavailable" in result.reasons


def test_cluster_correlation_limit_is_enforced() -> None:
    result = evaluate_pre_trade(
        _context(cluster_exposure_usd=Decimal("1500"), correlation_status="verified"),
        limits_from_settings(_settings()),
    )
    assert result.decision == "reject"
    assert "correlated_cluster_exposure_limit_breached" in result.reasons


def test_during_execution_detects_failures_and_emergency() -> None:
    limits = limits_from_settings(_settings())
    failed = evaluate_during_execution(
        mode="paper",
        order_status="failed",
        observed_slippage_bps=None,
        limits=limits,
        integrity_reliable=True,
    )
    assert failed.decision == "reject"
    emergency = evaluate_during_execution(
        mode="emergency_suspension",
        order_status="pending",
        observed_slippage_bps=None,
        limits=limits,
        integrity_reliable=True,
    )
    assert "emergency_suspension_cancels_pending_order" in emergency.reasons
    emergency_sell = evaluate_during_execution(
        mode="emergency_suspension",
        order_status="pending",
        observed_slippage_bps=None,
        limits=limits,
        integrity_reliable=True,
        side="sell",
    )
    assert emergency_sell.decision == "approve"


def test_post_execution_requires_verified_fill() -> None:
    result = evaluate_post_execution(
        filled=False,
        expected_price_usd=Decimal("1"),
        fill_price_usd=None,
        limits=limits_from_settings(_settings()),
    )
    assert result.decision == "reject"
    assert "fill_price_unavailable" in result.reasons


def test_stop_and_trailing_rules_are_deterministic() -> None:
    entry = Decimal("1.00")
    stop = stop_price(entry, Decimal("-0.08"))
    assert stop == Decimal("0.920000000000000000")
    assert should_trigger_stop(current_price_usd=Decimal("0.91"), stop_price_usd=stop)
    assert trailing_activated(
        entry_price_usd=entry,
        current_price_usd=Decimal("1.16"),
        activation_pct=Decimal("0.15"),
    )
    trail = trailing_stop_price(high_water_mark_usd=Decimal("1.20"), trail_pct=Decimal("0.08"))
    assert trail == Decimal("1.104000000000000000")


def test_agents_cannot_override_or_sign() -> None:
    assert has_permission([RoleName.AGENT.value], Permission.RISK_OVERRIDE) is False
    assert has_permission([RoleName.AGENT.value], Permission.SIGNING) is False
    assert has_permission([RoleName.OWNER.value], Permission.RISK_OVERRIDE) is True
