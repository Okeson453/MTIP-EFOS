"""Phase 9 accounting, daily return, compounding, and reservation rules."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from mtip.capital.engines import (
    accounting_books,
    allocation_recommendation,
    classify_cashflow,
    compound_realized,
    daily_return,
    objective_progress,
    reservation_fits,
)
from mtip.mae.decision_checker import challenge_handoff


def test_deposits_and_transfers_are_not_trading_profit() -> None:
    deposit = classify_cashflow("deposit")
    transfer = classify_cashflow("transfer")
    airdrop = classify_cashflow("airdrop")
    assert deposit["trading_profit"] is False
    assert transfer["trading_profit"] is False
    assert airdrop["trading_profit"] is False
    books = accounting_books(
        starting_capital_usd=Decimal("1000"),
        cash_usd=Decimal("1200"),
        equity_usd=Decimal("1200"),
        realized_pnl_usd=Decimal("50"),
        unrealized_pnl_usd=Decimal("10"),
        fees_usd=Decimal("5"),
        reserved_usd=Decimal("0"),
        deployed_usd=Decimal("0"),
        protected_reserve_usd=Decimal("25"),
        cashflow_net_usd=Decimal("150"),
        failed_cost_usd=Decimal("0"),
    )
    assert books["deposits_counted_as_profit"] is False
    assert books["realized_net_pnl_usd"] == "50"
    assert books["unrealized_counted_as_realized"] is False


def test_daily_return_uses_starting_of_day_equity() -> None:
    result = daily_return(
        starting_of_day_equity_usd=Decimal("1000"),
        current_equity_usd=Decimal("1100"),
        realized_pnl_usd=Decimal("40"),
        unrealized_pnl_usd=Decimal("60"),
    )
    assert result["daily_net_return_pct"] == "0.10000000"
    assert result["daily_realized_return_pct"] == "0.04000000"
    assert result["unrealized_counted_as_realized"] is False
    missing = daily_return(
        starting_of_day_equity_usd=None,
        current_equity_usd=Decimal("1100"),
        realized_pnl_usd=Decimal("40"),
        unrealized_pnl_usd=Decimal("60"),
    )
    assert missing["daily_net_return_pct"] is None


def test_compounding_uses_realized_profit_only() -> None:
    blocked = compound_realized(
        starting_capital_usd=Decimal("1000"),
        realized_net_pnl_usd=Decimal("100"),
        cashflow_net_usd=Decimal("0"),
        unrealized_pnl_usd=Decimal("500"),
        reinvestment_fraction=Decimal("1"),
        compounding_enabled=True,
        unresolved_positions=0,
        unresolved_reservations=1,
        protected_reserve_usd=Decimal("25"),
    )
    assert blocked["compounded"] is False
    compounded = compound_realized(
        starting_capital_usd=Decimal("1000"),
        realized_net_pnl_usd=Decimal("100"),
        cashflow_net_usd=Decimal("0"),
        unrealized_pnl_usd=Decimal("500"),
        reinvestment_fraction=Decimal("1"),
        compounding_enabled=True,
        unresolved_positions=0,
        unresolved_reservations=0,
        protected_reserve_usd=Decimal("25"),
    )
    assert compounded["compounded_capital_usd"] == "1100.00000000"
    assert compounded["used_unrealized"] is False
    loss = compound_realized(
        starting_capital_usd=Decimal("1000"),
        realized_net_pnl_usd=Decimal("-40"),
        cashflow_net_usd=Decimal("0"),
        unrealized_pnl_usd=Decimal("20"),
        reinvestment_fraction=Decimal("1"),
        compounding_enabled=True,
        unresolved_positions=0,
        unresolved_reservations=0,
        protected_reserve_usd=Decimal("25"),
    )
    assert loss["compounded_capital_usd"] == "960.00000000"


def test_objective_does_not_force_trades_or_treat_unrealized_as_realized() -> None:
    progress = objective_progress(
        realized_return_pct=Decimal("0.10"),
        unrealized_return_pct=Decimal("3.00"),
        objective_pct=Decimal("2.50"),
    )
    assert progress["objective_is_aspiration"] is True
    assert progress["force_trades"] is False
    assert progress["increase_risk_if_unmet"] is False
    assert progress["stop_evaluating_if_exceeded"] is False
    assert progress["objective_reached_on_realized"] is False
    assert progress["progress_uses_unrealized_as_realized"] is False


def test_deposit_does_not_become_unrealized_pnl() -> None:
    paper_cash = Decimal("1000")
    paper_equity = Decimal("1000")
    reconstructed_cash = paper_cash + Decimal("50")
    unrealized = paper_equity - paper_cash
    equity = reconstructed_cash + unrealized
    assert unrealized == Decimal("0")
    assert equity == Decimal("1050")
    books = accounting_books(
        starting_capital_usd=Decimal("1000"),
        cash_usd=reconstructed_cash,
        equity_usd=equity,
        realized_pnl_usd=Decimal("0"),
        unrealized_pnl_usd=unrealized,
        fees_usd=Decimal("0"),
        reserved_usd=Decimal("0"),
        deployed_usd=Decimal("0"),
        protected_reserve_usd=Decimal("25"),
        cashflow_net_usd=Decimal("50"),
        failed_cost_usd=Decimal("0"),
    )
    assert books["unrealized_pnl_usd"] == "0"
    assert books["current_equity_usd"] == "1050"
    assert books["deposits_counted_as_profit"] is False


def test_reservations_cannot_overspend_available_capital() -> None:
    first = reservation_fits(
        available_usd=Decimal("100"),
        reserved_usd=Decimal("0"),
        requested_usd=Decimal("80"),
        protected_reserve_usd=Decimal("25"),
    )
    assert first["allowed"] is False
    second = reservation_fits(
        available_usd=Decimal("100"),
        reserved_usd=Decimal("40"),
        requested_usd=Decimal("40"),
        protected_reserve_usd=Decimal("25"),
    )
    assert second["allowed"] is False
    allowed = reservation_fits(
        available_usd=Decimal("100"),
        reserved_usd=Decimal("20"),
        requested_usd=Decimal("40"),
        protected_reserve_usd=Decimal("25"),
    )
    assert allowed["allowed"] is True


def test_allocation_requires_evidence_and_never_authorizes() -> None:
    blocked = allocation_recommendation(
        available_usd=Decimal("1000"),
        reserved_usd=Decimal("0"),
        requested_usd=Decimal("50"),
        liquidity_usd=None,
        open_positions=0,
        max_positions=5,
        token_exposure_usd=Decimal("0"),
        max_token_exposure_usd=Decimal("100"),
        portfolio_exposure_usd=Decimal("0"),
        max_portfolio_exposure_usd=Decimal("1000"),
        protected_reserve_usd=Decimal("25"),
        drawdown_pct=None,
        max_drawdown_pct=Decimal("0.15"),
        opportunity_score=Decimal("0.8"),
        strategy_validated=True,
        exit_capacity_usd=Decimal("40"),
    )
    assert blocked["eligible"] is False
    assert "executable_liquidity_unverified" in blocked["reasons"]
    accepted = allocation_recommendation(
        available_usd=Decimal("1000"),
        reserved_usd=Decimal("0"),
        requested_usd=Decimal("50"),
        liquidity_usd=Decimal("10000"),
        open_positions=0,
        max_positions=5,
        token_exposure_usd=Decimal("0"),
        max_token_exposure_usd=Decimal("100"),
        portfolio_exposure_usd=Decimal("0"),
        max_portfolio_exposure_usd=Decimal("1000"),
        protected_reserve_usd=Decimal("25"),
        drawdown_pct=Decimal("0.02"),
        max_drawdown_pct=Decimal("0.15"),
        opportunity_score=Decimal("0.8"),
        strategy_validated=True,
        exit_capacity_usd=Decimal("40"),
    )
    assert accepted["eligible"] is True
    assert accepted["authorizes_trade"] is False
    challenge = challenge_handoff({}, {"phase9_authorizes_trade": True})
    assert "phase9_must_not_authorize_trade" in challenge["reasons"]
    assert datetime(2026, 12, 31, tzinfo=UTC).tzinfo is not None
