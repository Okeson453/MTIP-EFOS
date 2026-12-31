"""Shared MSE constants. Missing evidence never becomes a numeric score."""

from __future__ import annotations

from decimal import Decimal

REGIMES: tuple[str, ...] = (
    "bull",
    "bear",
    "sideways",
    "high_volatility",
    "low_liquidity",
    "crash_stress",
    "unknown",
)

EVALUATION_STATES: tuple[str, ...] = ("insufficient_sample", "validated")

OPPORTUNITY_STATUSES: tuple[str, ...] = ("unscored", "scored", "blocked")

STRATEGY_FAMILIES: tuple[str, ...] = (
    "smart_money",
    "independent",
    "hybrid",
    "chase_high",
    "falling_knife",
    "short_hype",
    "short_breakdown",
)

QUALIFIED_CLASSIFICATIONS: frozenset[str] = frozenset({"smart_money", "consistently_profitable"})

PURCHASE_ROLES: frozenset[str] = frozenset(
    {"holder", "early_buyer", "trader", "buyer", "purchaser"}
)

MIN_BARS = 6
MIN_SAMPLE_SIZE = 30
MIN_OOS_SAMPLE = 10
OOS_FRACTION = Decimal("0.30")
MIN_REGIME_TOKENS = 3
MIN_REGIME_BARS = 4

FOLLOW_THROUGH_NOTE = (
    "Follow-through is the observed price change after a persisted signal. "
    "It is not realized trading PnL and is never used as a fabricated backtest."
)
