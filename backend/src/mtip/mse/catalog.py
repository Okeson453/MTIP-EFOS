"""Canonical Phase 6 strategy definitions. Rules are persisted, never invented at read time."""

from __future__ import annotations

from typing import Any

from mtip.config import Settings


def strategy_definitions(settings: Settings) -> list[dict[str, Any]]:
    risk = {
        "max_position_pct": str(settings.max_position_pct),
        "initial_stop_loss_pct": str(settings.initial_stop_loss_pct),
        "trailing_activation_pct": str(settings.trailing_activation_pct),
        "max_daily_loss_pct": str(settings.max_daily_loss_pct),
        "max_slippage_bps": settings.max_slippage_bps,
        "max_concurrent_positions": settings.max_concurrent_positions,
        "execution": "research_only",
        "paper_trading_default": True,
    }
    sizing = {
        "method": "risk_adjusted_fraction",
        "max_position_pct": str(settings.max_position_pct),
        "liquidity_cap_pct": "0.02",
        "confidence_scale": True,
        "never_copy_full_wallet_size": True,
    }
    return [
        {
            "name": "smart-money-following",
            "family": "smart_money",
            "version": 1,
            "entry_rules": {
                "require_complete_realized_history": True,
                "require_profitable_realized": True,
                "reject_unrealized_only": True,
                "require_classifications": ["smart_money", "consistently_profitable"],
                "detect_token_purchases": True,
                "evaluate_entry_timing": True,
                "require_opportunity_still_viable": True,
                "require_verified_liquidity": True,
                "require_mcie_pass_for_trade_candidate": True,
                "blind_copy": False,
            },
            "exit_rules": {
                "exit_if_security_fails": True,
                "exit_if_liquidity_collapses": True,
                "exit_if_qualified_wallet_sells": True,
                "stop_loss_pct": str(settings.initial_stop_loss_pct),
            },
            "sizing_rules": sizing,
            "risk_params": risk,
        },
        {
            "name": "independent-quantitative",
            "family": "independent",
            "version": 1,
            "entry_rules": {
                "momentum_breakout": True,
                "volume_expansion": True,
                "liquidity_not_collapsing": True,
                "unusual_buying_pressure": True,
                "min_bars": 6,
                "require_verified_price_series": True,
            },
            "exit_rules": {
                "momentum_fade": True,
                "distribution": True,
                "liquidity_drop": True,
                "volatility_spike": True,
                "stop_loss_pct": str(settings.initial_stop_loss_pct),
            },
            "sizing_rules": sizing,
            "risk_params": risk,
        },
        {
            "name": "hybrid-intelligence",
            "family": "hybrid",
            "version": 1,
            "entry_rules": {
                "require_mcie_pass": True,
                "require_market_data_integrity": True,
                "combine_qualified_wallet_signals": True,
                "combine_independent_quantitative": True,
                "require_verified_liquidity_and_volume": True,
                "use_wie_holder_cluster_evidence": True,
                "use_htis_trader_performance": True,
                "fail_closed_on_unverified_security": True,
            },
            "exit_rules": {
                "exit_if_mcie_not_pass": True,
                "exit_if_independent_exit": True,
                "exit_if_holder_concentration_fails": True,
                "stop_loss_pct": str(settings.initial_stop_loss_pct),
            },
            "sizing_rules": sizing,
            "risk_params": risk,
        },
        *_adaptive_definitions(risk, sizing),
    ]


def _adaptive_definitions(risk: dict[str, Any], sizing: dict[str, Any]) -> list[dict[str, Any]]:
    specs = (
        (
            "chase-the-high",
            "chase_high",
            {"momentum_breakout": True, "volume_expansion": True, "regimes": ["bull"]},
            {"momentum_fade": True, "stop_loss_pct": risk["initial_stop_loss_pct"]},
        ),
        (
            "catch-the-falling-knife",
            "falling_knife",
            {
                "observed_drop_pct": "-0.12",
                "require_liquidity_intact": True,
                "regimes": ["bear", "sideways", "high_volatility"],
            },
            {"bounce_exit": True, "stop_loss_pct": risk["initial_stop_loss_pct"]},
        ),
        (
            "short-the-hype",
            "short_hype",
            {
                "extended_runup": True,
                "requires_short_exposure": True,
                "spot_execution": False,
            },
            {"distribution_exit": True, "requires_short_exposure": True},
        ),
        (
            "short-the-breakdown",
            "short_breakdown",
            {
                "lower_lows": True,
                "requires_short_exposure": True,
                "spot_execution": False,
            },
            {"structure_repair_exit": True, "requires_short_exposure": True},
        ),
    )
    rows: list[dict[str, Any]] = []
    for name, family, entry, exit_rules in specs:
        rows.append(
            {
                "name": name,
                "family": family,
                "version": 1,
                "entry_rules": entry,
                "exit_rules": exit_rules,
                "sizing_rules": {**sizing, "max_position_pct": "0.05"},
                "risk_params": {
                    **risk,
                    "strategy_max_position_pct": "0.05",
                    "live_execution": "authorization_required",
                    "short_requires_supported_venue": family.startswith("short_"),
                },
            }
        )
    return rows
