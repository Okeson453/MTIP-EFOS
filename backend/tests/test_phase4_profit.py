"""Phase 4 adaptive profit, partial exits, trailing protection, and state machine."""

from __future__ import annotations

from decimal import Decimal

from mtip.profit.engines import (
    adaptive_trail_pct,
    capital_release,
    copy_divergence,
    decide_profit_action,
    executable_exit_quote,
    net_pnl,
    profit_band,
    remaining_after_partial,
    transition_state,
)
from mtip.rme.exit_optimizer import optimize_exit


def test_profit_bands_are_evaluations_not_forced_exits() -> None:
    assert profit_band(Decimal("0.04")) == "below_5"
    assert profit_band(Decimal("0.05")) == "eval_5"
    assert profit_band(Decimal("0.10")) == "eval_10"
    assert profit_band(Decimal("0.15")) == "eval_15"
    assert profit_band(Decimal("0.22")) == "eval_20_30"
    assert profit_band(Decimal("0.35")) == "trail_30_50"
    assert profit_band(Decimal("0.55")) == "trail_50_plus"
    hold = decide_profit_action(
        net_return=Decimal("0.16"),
        quote_executable=True,
        momentum_direction="up",
        higher_high=True,
        higher_low=True,
        volume_acceleration=Decimal("0.10"),
        liquidity_change=Decimal("0.02"),
        whale_distribution=False,
        whale_accumulation=True,
        adversarial_high_risk=False,
        security_failed=False,
        emergency=False,
        hard_risk_limit=False,
        thesis_invalid=False,
        trail_triggered=False,
        already_partial=False,
        hold_seconds=30,
        max_duration_seconds=None,
    )
    assert hold["action"] == "HOLD"
    assert hold["evidence"]["unconditional_15_exit"] is False
    assert hold["evidence"]["mandatory_hold"] is False


def test_net_pnl_requires_executable_quote_and_costs() -> None:
    missing = executable_exit_quote(
        quantity=Decimal("10"),
        quote_proceeds_usd=None,
        quote_age_seconds=None,
        max_age_seconds=20,
        mark_price_usd=Decimal("1.20"),
        source=None,
    )
    assert missing["executable"] is False
    assert missing["mark_price_used"] is False
    stale = executable_exit_quote(
        quantity=Decimal("10"),
        quote_proceeds_usd=Decimal("12"),
        quote_age_seconds=40,
        max_age_seconds=20,
        mark_price_usd=Decimal("1.20"),
        source="jupiter_sell_quote",
    )
    assert stale["reason"] == "executable_sell_quote_stale"
    pnl = net_pnl(
        exit_proceeds_usd=Decimal("12.00"),
        entry_cost_usd=Decimal("10.00"),
        entry_fees_usd=Decimal("0.05"),
        exit_fees_usd=Decimal("0.05"),
        priority_fees_usd=Decimal("0.01"),
        network_costs_usd=Decimal("0.01"),
        other_costs_usd=Decimal("0.00"),
        realized=False,
    )
    assert pnl["net_pnl_usd"] == "1.88000000"
    assert pnl["kind"] == "unrealized"
    realized = net_pnl(
        exit_proceeds_usd=Decimal("12.00"),
        entry_cost_usd=Decimal("10.00"),
        entry_fees_usd=Decimal("0.05"),
        exit_fees_usd=Decimal("0.05"),
        priority_fees_usd=Decimal("0.01"),
        network_costs_usd=Decimal("0.01"),
        other_costs_usd=Decimal("0.00"),
        realized=True,
    )
    assert realized["kind"] == "realized"


def test_partial_exit_recalculates_remaining_position() -> None:
    remaining = remaining_after_partial(
        quantity=Decimal("10"),
        sold_quantity=Decimal("4"),
        entry_cost_usd=Decimal("100"),
    )
    assert remaining["remaining_quantity"] == "6"
    assert remaining["remaining_cost_usd"] == "60.00000000"
    weak = decide_profit_action(
        net_return=Decimal("0.15"),
        quote_executable=True,
        momentum_direction="down",
        higher_high=False,
        higher_low=False,
        volume_acceleration=Decimal("-0.20"),
        liquidity_change=Decimal("0"),
        whale_distribution=False,
        whale_accumulation=False,
        adversarial_high_risk=False,
        security_failed=False,
        emergency=False,
        hard_risk_limit=False,
        thesis_invalid=False,
        trail_triggered=False,
        already_partial=False,
        hold_seconds=45,
        max_duration_seconds=None,
    )
    assert weak["action"] == "PARTIAL_EXIT"


def test_trailing_protection_is_volatility_adjusted() -> None:
    calm = adaptive_trail_pct(
        volatility=Decimal("0.03"),
        liquidity_usd=Decimal("80000"),
        momentum_direction="flat",
    )
    wild = adaptive_trail_pct(
        volatility=Decimal("0.12"),
        liquidity_usd=Decimal("80000"),
        momentum_direction="up",
    )
    assert calm is not None and wild is not None and wild > calm
    assert (
        adaptive_trail_pct(volatility=None, liquidity_usd=Decimal("1"), momentum_direction="up")
        is None
    )


def test_safety_overrides_hold_and_thesis_can_exit_early() -> None:
    blocked = decide_profit_action(
        net_return=Decimal("0.40"),
        quote_executable=True,
        momentum_direction="up",
        higher_high=True,
        higher_low=True,
        volume_acceleration=Decimal("0.2"),
        liquidity_change=Decimal("0"),
        whale_distribution=False,
        whale_accumulation=True,
        adversarial_high_risk=False,
        security_failed=True,
        emergency=False,
        hard_risk_limit=False,
        thesis_invalid=False,
        trail_triggered=False,
        already_partial=False,
        hold_seconds=10,
        max_duration_seconds=None,
    )
    assert blocked["action"] == "FULL_EXIT"
    early = decide_profit_action(
        net_return=Decimal("0.02"),
        quote_executable=True,
        momentum_direction="down",
        higher_high=False,
        higher_low=False,
        volume_acceleration=Decimal("-0.1"),
        liquidity_change=Decimal("0"),
        whale_distribution=False,
        whale_accumulation=False,
        adversarial_high_risk=False,
        security_failed=False,
        emergency=False,
        hard_risk_limit=False,
        thesis_invalid=True,
        trail_triggered=False,
        already_partial=False,
        hold_seconds=8,
        max_duration_seconds=None,
    )
    assert early["action"] == "FULL_EXIT"
    long_hold = decide_profit_action(
        net_return=Decimal("0.18"),
        quote_executable=True,
        momentum_direction="up",
        higher_high=True,
        higher_low=True,
        volume_acceleration=Decimal("0.1"),
        liquidity_change=Decimal("0"),
        whale_distribution=False,
        whale_accumulation=True,
        adversarial_high_risk=False,
        security_failed=False,
        emergency=False,
        hard_risk_limit=False,
        thesis_invalid=False,
        trail_triggered=False,
        already_partial=False,
        hold_seconds=3600,
        max_duration_seconds=None,
    )
    assert long_hold["action"] == "HOLD"


def test_state_machine_and_capital_release_are_idempotent() -> None:
    assert transition_state("OPEN", "PROFIT_EVALUATION")["allowed"] is True
    assert transition_state("OPEN", "CLOSED")["allowed"] is False
    assert transition_state("EXIT_PENDING", "CLOSED")["allowed"] is True
    assert transition_state("CLOSED", "OPEN")["allowed"] is False
    first = capital_release(
        confirmed_exit=True,
        already_released=False,
        recovered_usd=Decimal("25"),
        partial=False,
    )
    second = capital_release(
        confirmed_exit=True,
        already_released=True,
        recovered_usd=Decimal("25"),
        partial=False,
    )
    assert first["released_usd"] == "25"
    assert second["reason"] == "duplicate_release_prevented"
    unconfirmed = capital_release(
        confirmed_exit=False,
        already_released=False,
        recovered_usd=Decimal("25"),
        partial=False,
    )
    assert unconfirmed["released_usd"] is None


def test_copy_divergence_and_legacy_partial_rule() -> None:
    divergence = copy_divergence(
        mode="intelligent",
        source_exited=True,
        mt_action="HOLD",
        reliability=Decimal("0.70"),
    )
    assert divergence["diverged"] is True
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
