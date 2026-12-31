"""EOIU Phase 8 exit optimization and capital efficiency."""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

from mtip.config import Settings
from mtip.rme.capital import efficient_size, observed_volatility, reserve_allows
from mtip.rme.checks import evaluate_pre_trade
from mtip.rme.exit_optimizer import optimize_exit
from mtip.rme.limits import limits_from_settings
from mtip.rme.types import PreTradeContext


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
    )


def test_partial_profit_and_unverified_exit_inputs() -> None:
    missing = optimize_exit(
        entry_price_usd=None,
        current_price_usd=Decimal("1.30"),
        quantity=Decimal("10"),
        liquidity_change=None,
        whale_distribution=None,
        already_partial=False,
        trailing_triggered=False,
        stop_triggered=False,
    )
    assert missing["action"] == "hold"
    assert "exit_inputs_unverified" in missing["reasons"]
    partial = optimize_exit(
        entry_price_usd=Decimal("1.00"),
        current_price_usd=Decimal("1.25"),
        quantity=Decimal("10"),
        liquidity_change=Decimal("0"),
        whale_distribution=None,
        already_partial=False,
        trailing_triggered=False,
        stop_triggered=False,
    )
    assert partial["action"] == "partial_exit"
    assert partial["quantity"] == Decimal("5.000000000000000000")


def test_liquidity_and_volatility_adjust_size_without_inventing_volatility() -> None:
    limits = limits_from_settings(_settings())
    plain = efficient_size(
        capital_usd=Decimal("10000"),
        requested_size_usd=Decimal("1000"),
        liquidity_usd=Decimal("80000"),
        volatility=None,
        limits=limits,
    )
    assert plain["size_usd"] == Decimal("1000.00000000")
    assert plain["volatility"] == "unverified"
    assert observed_volatility([Decimal("1"), Decimal("1.01")]) is None
    assert observed_volatility([Decimal("1"), Decimal("1.2"), Decimal("0.9")]) is not None
    reduced = efficient_size(
        capital_usd=Decimal("10000"),
        requested_size_usd=Decimal("1000"),
        liquidity_usd=Decimal("20000"),
        volatility=Decimal("0.20"),
        limits=limits,
    )
    assert reduced["size_usd"] == Decimal("200.00000000")
    assert (
        reserve_allows(
            capital_usd=Decimal("100"),
            exposure_usd=Decimal("0"),
            size_usd=Decimal("90"),
            gas_reserve_usd=Decimal("25"),
        )
        is False
    )


def test_unverified_correlation_blocks_additional_entries() -> None:
    limits = limits_from_settings(_settings())
    context = PreTradeContext(
        mode="paper",
        integrity_reliable=True,
        integrity_reasons=(),
        capital_usd=Decimal("10000"),
        capital_source="owner_configured_paper_capital",
        open_position_count=1,
        daily_loss_pct=Decimal("0"),
        daily_loss_source="empty_ledger",
        drawdown_pct=Decimal("0"),
        drawdown_source="empty_ledger",
        liquidity_usd=Decimal("80000"),
        slippage_bps=None,
        mcie_verdict="pass",
        strategy_enabled=True,
        chain_exposure_usd=Decimal("0"),
        strategy_exposure_usd=Decimal("0"),
        cluster_exposure_usd=Decimal("0"),
        correlation_status="unverified",
        requested_size_usd=Decimal("500"),
        side="buy",
        token_id=uuid4(),
        current_exposure_usd=Decimal("500"),
    )
    result = evaluate_pre_trade(context, limits)
    assert result.decision == "reject"
    assert "correlated_exposure_unverified" in result.reasons
