"""Shared HRE constants. Simulated results are never live realized PnL."""

from __future__ import annotations

from decimal import Decimal

RESULT_SIMULATED = "simulated"
RESULT_PAPER = "paper"
RESULT_SHADOW = "shadow"

BACKTEST_KINDS: tuple[str, ...] = (
    "strategy",
    "wallet_follow",
    "walk_forward",
    "monte_carlo",
    "regime",
)

REGIME_WINDOWS: tuple[str, ...] = (
    "bull",
    "bear",
    "sideways",
    "high_volatility",
    "low_liquidity",
    "crash_stress",
)

DEFAULT_FEE_BPS = Decimal("30")
DEFAULT_DELAY_SECONDS = 15
DEFAULT_RESEARCH_CAPITAL_USD = Decimal("10000")
LIQUIDITY_CAP_PCT = Decimal("0.02")
MIN_MONTE_CARLO_TRADES = 10
MONTE_CARLO_PATHS = 200
WALK_FORWARD_FOLDS = 4
MIN_REPLAY_EVENTS = 6

SIMULATED_NOTE = (
    "Figures labeled simulated, paper, or shadow are research or paper results. "
    "They are never actual realized live profit."
)
COVERAGE_NOTE = (
    "Historical prices and liquidity come only from persisted observations. "
    "Missing coverage is reported and never replaced with synthetic candles."
)
