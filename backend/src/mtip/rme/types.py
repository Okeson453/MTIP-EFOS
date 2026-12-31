"""Shared RME types and constants."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

Decision = Literal["approve", "reject", "suspend"]
Phase = Literal["pre", "during", "post"]
Mode = Literal["paper", "live", "emergency_suspension"]
EmergencyPolicy = Literal["hold", "flatten"]

MODES: tuple[Mode, ...] = ("paper", "live", "emergency_suspension")
DEFAULT_TRAILING_STOP_PCT = Decimal("0.08")
DEFAULT_MAX_DRAWDOWN_PCT = Decimal("0.15")
DEFAULT_MIN_LIQUIDITY_USD = Decimal("40000")
DEFAULT_MAX_CHAIN_EXPOSURE_PCT = Decimal("0.40")
DEFAULT_MAX_CLUSTER_EXPOSURE_PCT = Decimal("0.20")
DEFAULT_MAX_STRATEGY_EXPOSURE_PCT = Decimal("0.30")
AUTHORIZATION_TTL_SECONDS = 300


@dataclass(frozen=True, slots=True)
class RiskLimits:
    max_position_pct: Decimal
    initial_stop_loss_pct: Decimal
    trailing_activation_pct: Decimal
    trailing_stop_pct: Decimal
    max_daily_loss_pct: Decimal
    max_drawdown_pct: Decimal
    max_slippage_bps: int
    max_concurrent_positions: int
    min_liquidity_usd: Decimal
    max_chain_exposure_pct: Decimal
    max_cluster_exposure_pct: Decimal
    max_strategy_exposure_pct: Decimal
    paper_capital_usd: Decimal | None
    live_capital_usd: Decimal | None
    emergency_policy: EmergencyPolicy
    order_failure_timeout_seconds: int
    experiment_profile: str = ""
    protected_reserve_usd: Decimal | None = None
    max_deployable_usd: Decimal | None = None
    gas_reserve_usd: Decimal | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "max_position_pct": str(self.max_position_pct),
            "initial_stop_loss_pct": str(self.initial_stop_loss_pct),
            "trailing_activation_pct": str(self.trailing_activation_pct),
            "trailing_stop_pct": str(self.trailing_stop_pct),
            "max_daily_loss_pct": str(self.max_daily_loss_pct),
            "max_drawdown_pct": str(self.max_drawdown_pct),
            "max_slippage_bps": self.max_slippage_bps,
            "max_concurrent_positions": self.max_concurrent_positions,
            "min_liquidity_usd": str(self.min_liquidity_usd),
            "max_chain_exposure_pct": str(self.max_chain_exposure_pct),
            "max_cluster_exposure_pct": str(self.max_cluster_exposure_pct),
            "max_strategy_exposure_pct": str(self.max_strategy_exposure_pct),
            "paper_capital_usd": (
                str(self.paper_capital_usd) if self.paper_capital_usd is not None else None
            ),
            "live_capital_usd": (
                str(self.live_capital_usd) if self.live_capital_usd is not None else None
            ),
            "emergency_policy": self.emergency_policy,
            "order_failure_timeout_seconds": self.order_failure_timeout_seconds,
            "experiment_profile": self.experiment_profile or None,
            "protected_reserve_usd": (
                str(self.protected_reserve_usd) if self.protected_reserve_usd is not None else None
            ),
            "max_deployable_usd": (
                str(self.max_deployable_usd) if self.max_deployable_usd is not None else None
            ),
            "gas_reserve_usd": (
                str(self.gas_reserve_usd) if self.gas_reserve_usd is not None else None
            ),
        }


@dataclass(frozen=True, slots=True)
class CheckResult:
    decision: Decision
    reasons: list[str] = field(default_factory=list)
    sized_usd: Decimal | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "decision": self.decision,
            "reasons": list(self.reasons),
            "sized_usd": str(self.sized_usd) if self.sized_usd is not None else None,
            "details": self.details,
        }


@dataclass(frozen=True, slots=True)
class PreTradeContext:
    mode: Mode
    integrity_reliable: bool
    integrity_reasons: tuple[str, ...]
    capital_usd: Decimal | None
    capital_source: str
    open_position_count: int
    daily_loss_pct: Decimal | None
    daily_loss_source: str
    drawdown_pct: Decimal | None
    drawdown_source: str
    liquidity_usd: Decimal | None
    slippage_bps: int | None
    mcie_verdict: str | None
    strategy_enabled: bool | None
    chain_exposure_usd: Decimal
    strategy_exposure_usd: Decimal
    cluster_exposure_usd: Decimal
    correlation_status: str
    requested_size_usd: Decimal | None
    side: str
    token_id: UUID | None = None
    current_exposure_usd: Decimal = Decimal("0")
    volatility: Decimal | None = None
    available_balance_usd: Decimal | None = None
    strategy_live_authorized: bool | None = None
