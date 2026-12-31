"""Phase 7 strategy registry, tournament ranking, promotion, and allocation rules."""

from __future__ import annotations

from decimal import Decimal

from mtip.tournament.engines import (
    allocate,
    diagnose_underperformance,
    evaluate_performance,
    leakage_check,
    mae_payloads,
    optimize_parameters,
    promote,
    rank_strategies,
    register_strategy,
    reservation_allows,
    venue_allows_short,
)


def test_registry_and_short_venues_fail_closed() -> None:
    rejected = register_strategy({"name": "x"})
    assert rejected["accepted"] is False
    accepted = register_strategy(
        {
            "name": "chase-the-high",
            "family": "chase_high",
            "entry_rules": {"momentum_breakout": True},
            "exit_rules": {"momentum_fade": True},
            "sizing_rules": {"method": "risk_adjusted_fraction"},
            "risk_params": {"max_position_pct": "0.05"},
        }
    )
    assert accepted["accepted"] is True
    assert accepted["status"] == "DRAFT"
    blocked = venue_allows_short(family="short_hype", short_supported=False)
    assert blocked["allowed"] is False
    allowed = venue_allows_short(family="chase_high", short_supported=False)
    assert allowed["allowed"] is True


def test_performance_excludes_transfers_and_separates_unrealized() -> None:
    metrics = evaluate_performance(
        [
            {"status": "closed", "pnl_usd": "10", "fees_usd": "1", "cashflow_type": "trade"},
            {"status": "closed", "pnl_usd": "-4", "fees_usd": "1", "cashflow_type": "trade"},
            {"status": "closed", "pnl_usd": "100", "cashflow_type": "deposit"},
        ],
        capital=Decimal("1000"),
        unrealized_pnl_usd=Decimal("50"),
        regime="bull",
    )
    assert metrics["net_realized_pnl_usd"] == "6"
    assert metrics["unrealized_pnl_usd"] == "50"
    assert metrics["unrealized_counted_as_realized"] is False
    assert metrics["live_realized_pnl"] is False
    ranked = rank_strategies(
        [
            {
                "strategy_id": "a",
                "validated": False,
                "risk_adjusted_return": "9",
                "max_drawdown": "0.1",
            },
            {
                "strategy_id": "b",
                "validated": True,
                "risk_adjusted_return": "1",
                "max_drawdown": "0.2",
            },
        ]
    )
    assert ranked[0]["strategy_id"] == "b"


def test_optimization_promotion_and_allocation_require_evidence() -> None:
    leak = leakage_check(feature_end="2026-01-01", label_start="2026-01-02")
    assert leak["safe"] is True
    leaked = leakage_check(feature_end="2026-01-03", label_start="2026-01-02")
    assert leaked["safe"] is False
    small = optimize_parameters(
        baseline={"oos_score": "0.40"},
        candidates=[],
        sample_size=5,
        seed=7,
    )
    assert small["accepted"] is False
    optimized = optimize_parameters(
        baseline={"oos_score": "0.40"},
        candidates=[
            {
                "params": {"min_follow_through": "0.02"},
                "bounds": {"min_follow_through": ["0.00", "0.05"]},
                "parameter_count": 1,
                "in_sample_score": "0.55",
                "oos_score": "0.50",
            }
        ],
        sample_size=36,
        seed=7,
    )
    assert optimized["applied"] is False
    assert optimized["accepted"] is True
    blocked_live = promote(
        current="APPROVED",
        target="LIVE",
        sample_size=40,
        walk_passed=True,
        oos_passed=True,
        live_authorized=True,
        risk_authorized=True,
    )
    assert blocked_live["allowed"] is False
    assert blocked_live["live_trading_enabled"] is False
    skip = promote(
        current="DRAFT",
        target="PAPER",
        sample_size=40,
        walk_passed=True,
        oos_passed=True,
        live_authorized=False,
        risk_authorized=False,
    )
    assert skip["reason"] == "promotion_must_be_sequential"
    diagnosis = diagnose_underperformance(
        regime_mismatch=False,
        data_quality_issue=False,
        execution_degraded=False,
        parameter_unstable=False,
        walk_failed=True,
    )
    assert diagnosis["recommended_action"] == "suspend"
    assert diagnosis["history_erased"] is False
    allocation = allocate(
        ranked=[
            {
                "strategy_id": "b",
                "validated": True,
                "status": "PAPER",
                "max_drawdown": "0.10",
            }
        ],
        available_capital=Decimal("1000"),
        existing_exposure=Decimal("0"),
    )
    assert allocation["authorizes_trade"] is False
    assert allocation["over_reserved"] is False
    denied = reservation_allows(
        available_capital=Decimal("100"),
        active_reserved=Decimal("80"),
        requested=Decimal("30"),
    )
    assert denied["allowed"] is False
    mae = mae_payloads(eligible=["b"], ranking=ranked_stub(), allocation=allocation)
    assert mae["executor"]["live_trading_enabled"] is False
    assert mae["risk"]["requires_risk_authorization"] is True


def ranked_stub() -> list[dict[str, str]]:
    return [{"strategy_id": "b"}]
