"""Load persisted or default deterministic risk limits."""

from __future__ import annotations

from decimal import Decimal

from mtip.config import Settings
from mtip.db.models.risk import RiskConfig
from mtip.rme.types import (
    DEFAULT_MAX_CHAIN_EXPOSURE_PCT,
    DEFAULT_MAX_CLUSTER_EXPOSURE_PCT,
    DEFAULT_MAX_DRAWDOWN_PCT,
    DEFAULT_MAX_STRATEGY_EXPOSURE_PCT,
    DEFAULT_MIN_LIQUIDITY_USD,
    DEFAULT_TRAILING_STOP_PCT,
    RiskLimits,
)


def limits_from_settings(settings: Settings) -> RiskLimits:
    return RiskLimits(
        max_position_pct=settings.max_position_pct,
        initial_stop_loss_pct=settings.initial_stop_loss_pct,
        trailing_activation_pct=settings.trailing_activation_pct,
        trailing_stop_pct=DEFAULT_TRAILING_STOP_PCT,
        take_profit_pct=settings.take_profit_pct,
        max_daily_loss_pct=settings.max_daily_loss_pct,
        max_drawdown_pct=DEFAULT_MAX_DRAWDOWN_PCT,
        max_slippage_bps=settings.max_slippage_bps,
        max_concurrent_positions=settings.max_concurrent_positions,
        min_liquidity_usd=DEFAULT_MIN_LIQUIDITY_USD,
        max_chain_exposure_pct=DEFAULT_MAX_CHAIN_EXPOSURE_PCT,
        max_cluster_exposure_pct=DEFAULT_MAX_CLUSTER_EXPOSURE_PCT,
        max_strategy_exposure_pct=DEFAULT_MAX_STRATEGY_EXPOSURE_PCT,
        paper_capital_usd=settings.paper_capital_usd,
        live_capital_usd=None,
        emergency_policy="hold",
        order_failure_timeout_seconds=settings.rme_order_failure_timeout_seconds,
    )


def limits_from_row(row: RiskConfig) -> RiskLimits:
    policy = row.emergency_policy if row.emergency_policy in {"hold", "flatten"} else "hold"
    return RiskLimits(
        max_position_pct=Decimal(row.max_position_pct),
        initial_stop_loss_pct=Decimal(row.initial_stop_loss_pct),
        trailing_activation_pct=Decimal(row.trailing_activation_pct),
        trailing_stop_pct=Decimal(row.trailing_stop_pct),
        take_profit_pct=Decimal(row.take_profit_pct),
        max_daily_loss_pct=Decimal(row.max_daily_loss_pct),
        max_drawdown_pct=Decimal(row.max_drawdown_pct),
        max_slippage_bps=int(row.max_slippage_bps),
        max_concurrent_positions=int(row.max_concurrent_positions),
        min_liquidity_usd=Decimal(row.min_liquidity_usd),
        max_chain_exposure_pct=Decimal(row.max_chain_exposure_pct),
        max_cluster_exposure_pct=Decimal(row.max_cluster_exposure_pct),
        max_strategy_exposure_pct=Decimal(row.max_strategy_exposure_pct),
        paper_capital_usd=(
            Decimal(row.paper_capital_usd) if row.paper_capital_usd is not None else None
        ),
        live_capital_usd=(
            Decimal(row.live_capital_usd) if row.live_capital_usd is not None else None
        ),
        emergency_policy=policy,  # type: ignore[arg-type]
        order_failure_timeout_seconds=int(row.order_failure_timeout_seconds),
    )
