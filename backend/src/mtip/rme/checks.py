"""Deterministic pre-, during-, and post-execution risk checks."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from mtip.rme.sizing import size_position
from mtip.rme.types import CheckResult, PreTradeContext, RiskLimits


def evaluate_pre_trade(context: PreTradeContext, limits: RiskLimits) -> CheckResult:
    reasons: list[str] = []
    details: dict[str, object] = {
        "mode": context.mode,
        "capital_source": context.capital_source,
        "daily_loss_source": context.daily_loss_source,
        "drawdown_source": context.drawdown_source,
        "correlation_status": context.correlation_status,
        "mcie_verdict": context.mcie_verdict,
    }

    if context.mode == "emergency_suspension" and context.side != "sell":
        return CheckResult(
            decision="suspend",
            reasons=["emergency_suspension_blocks_new_entries"],
            details=details,
        )
    if context.mode == "emergency_suspension" and context.side == "sell":
        sized = context.requested_size_usd
        exit_reasons = ["emergency_risk_reducing_exit_authorized"]
        if not context.integrity_reliable:
            exit_reasons.append("market_data_integrity_failed")
            exit_reasons.extend(context.integrity_reasons)
            return CheckResult(
                decision="reject",
                reasons=exit_reasons,
                sized_usd=None,
                details=details,
            )
        if sized is None or sized <= 0:
            return CheckResult(
                decision="reject",
                reasons=["emergency_exit_size_unavailable"],
                sized_usd=None,
                details=details,
            )
        return CheckResult(
            decision="approve",
            reasons=exit_reasons,
            sized_usd=sized,
            details=details,
        )
    if context.mode == "live" and context.capital_source != "ledger":
        reasons.append("live_capital_unavailable")
    if not context.integrity_reliable:
        reasons.append("market_data_integrity_failed")
        reasons.extend(context.integrity_reasons)
    if context.mcie_verdict != "pass":
        reasons.append("mcie_screening_not_passed")
    if context.strategy_enabled is False:
        reasons.append("strategy_disabled")
    if context.mode == "live" and context.strategy_live_authorized is not True:
        reasons.append("strategy_live_promotion_required")
    if context.open_position_count >= limits.max_concurrent_positions:
        reasons.append("max_concurrent_positions_reached")
    if context.liquidity_usd is None:
        reasons.append("liquidity_unavailable")
    elif context.liquidity_usd < limits.min_liquidity_usd:
        reasons.append("liquidity_below_minimum")
    if context.slippage_bps is not None and context.slippage_bps > limits.max_slippage_bps:
        reasons.append("slippage_exceeds_limit")
    if context.daily_loss_pct is None:
        reasons.append("daily_loss_unavailable")
    elif context.daily_loss_pct >= limits.max_daily_loss_pct:
        reasons.append("daily_loss_limit_breached")
    if context.drawdown_pct is None:
        reasons.append("drawdown_unavailable")
    elif context.drawdown_pct >= limits.max_drawdown_pct:
        reasons.append("drawdown_limit_breached")

    from mtip.rme.capital import efficient_size, reserve_allows

    efficient = efficient_size(
        capital_usd=context.capital_usd,
        requested_size_usd=context.requested_size_usd,
        liquidity_usd=context.liquidity_usd,
        volatility=context.volatility,
        limits=limits,
    )
    details["capital_efficiency"] = {
        key: (str(value) if isinstance(value, Decimal) else value)
        for key, value in efficient.items()
    }
    requested = efficient["size_usd"] if efficient["reason"] is None else context.requested_size_usd
    if efficient["reason"] is not None and context.side == "buy":
        reasons.append(str(efficient["reason"]))
    sized, size_reason = size_position(
        capital_usd=context.capital_usd,
        requested_size_usd=(
            requested if isinstance(requested, Decimal) else context.requested_size_usd
        ),
        limits=limits,
    )
    if size_reason is not None:
        reasons.append(size_reason)
    elif sized is not None and context.capital_usd is not None:
        projected_chain = context.chain_exposure_usd + sized
        projected_strategy = context.strategy_exposure_usd + sized
        projected_cluster = context.cluster_exposure_usd + sized
        if projected_chain > context.capital_usd * limits.max_chain_exposure_pct:
            reasons.append("chain_exposure_limit_breached")
        if (
            context.strategy_enabled is not None
            and projected_strategy > context.capital_usd * limits.max_strategy_exposure_pct
        ):
            reasons.append("strategy_exposure_limit_breached")
        if (
            context.correlation_status == "verified"
            and projected_cluster > context.capital_usd * limits.max_cluster_exposure_pct
        ):
            reasons.append("correlated_cluster_exposure_limit_breached")
        details["projected_chain_exposure_usd"] = str(projected_chain)
        details["projected_strategy_exposure_usd"] = str(projected_strategy)
        details["projected_cluster_exposure_usd"] = str(projected_cluster)
        remaining = context.capital_usd - context.current_exposure_usd
        details["remaining_capital_usd"] = str(remaining)
        if sized > remaining:
            reasons.append("remaining_capital_insufficient")
        gas_reserve = limits.gas_reserve_usd or Decimal("25")
        if limits.experiment_profile == "usd20":
            # The $8 protected experiment reserve already keeps operating capital aside.
            gas_reserve = Decimal("0")
        if context.side == "buy" and not reserve_allows(
            capital_usd=context.capital_usd,
            exposure_usd=context.current_exposure_usd,
            size_usd=sized,
            gas_reserve_usd=gas_reserve,
        ):
            reasons.append("gas_reserve_insufficient")
        if (
            context.available_balance_usd is not None
            and context.side == "buy"
            and sized > context.available_balance_usd
        ):
            reasons.append("available_balance_insufficient")
        if (
            context.side == "buy"
            and context.open_position_count > 0
            and context.correlation_status != "verified"
        ):
            reasons.append("correlated_exposure_unverified")
        if limits.experiment_profile == "usd20":
            if context.capital_usd != Decimal("20"):
                reasons.append("experiment_capital_must_be_20")
            deployable = limits.max_deployable_usd or Decimal("12")
            reserve = limits.protected_reserve_usd or Decimal("8")
            if context.current_exposure_usd + sized > deployable:
                reasons.append("experiment_deployable_limit_breached")
            if context.capital_usd - (context.current_exposure_usd + sized) < reserve:
                reasons.append("protected_reserve_breached")

    if reasons:
        decision: Literal["approve", "reject", "suspend"] = (
            "suspend" if "emergency_suspension_blocks_new_entries" in reasons else "reject"
        )
        return CheckResult(decision=decision, reasons=reasons, sized_usd=None, details=details)
    return CheckResult(decision="approve", reasons=["deterministic_checks_passed"], sized_usd=sized)


def evaluate_during_execution(
    *,
    mode: str,
    order_status: str,
    observed_slippage_bps: int | None,
    limits: RiskLimits,
    integrity_reliable: bool,
    side: str = "buy",
) -> CheckResult:
    reasons: list[str] = []
    if (
        mode == "emergency_suspension"
        and side != "sell"
        and order_status in {"pending", "submitted", "partial"}
    ):
        reasons.append("emergency_suspension_cancels_pending_order")
    if not integrity_reliable:
        reasons.append("market_data_integrity_failed")
    if order_status == "failed":
        reasons.append("execution_failure_detected")
    if observed_slippage_bps is not None and observed_slippage_bps > limits.max_slippage_bps:
        reasons.append("slippage_exceeds_limit")
    if reasons:
        return CheckResult(decision="reject", reasons=reasons)
    return CheckResult(decision="approve", reasons=["during_execution_checks_passed"])


def evaluate_post_execution(
    *,
    filled: bool,
    expected_price_usd: Decimal | None,
    fill_price_usd: Decimal | None,
    limits: RiskLimits,
) -> CheckResult:
    reasons: list[str] = []
    if not filled:
        reasons.append("execution_not_filled")
    if fill_price_usd is None:
        reasons.append("fill_price_unavailable")
    elif expected_price_usd is not None and expected_price_usd > 0:
        slip = abs(fill_price_usd - expected_price_usd) / expected_price_usd * Decimal(10000)
        if slip > Decimal(limits.max_slippage_bps):
            reasons.append("post_trade_slippage_exceeds_limit")
    if reasons:
        return CheckResult(decision="reject", reasons=reasons)
    return CheckResult(decision="approve", reasons=["post_execution_checks_passed"])


def stop_price(entry_price_usd: Decimal, stop_loss_pct: Decimal) -> Decimal:
    return (entry_price_usd * (Decimal("1") + stop_loss_pct)).quantize(
        Decimal("0.000000000000000001")
    )


def should_trigger_stop(*, current_price_usd: Decimal, stop_price_usd: Decimal) -> bool:
    return current_price_usd <= stop_price_usd


def trailing_activated(
    *,
    entry_price_usd: Decimal,
    current_price_usd: Decimal,
    activation_pct: Decimal,
) -> bool:
    return current_price_usd >= entry_price_usd * (Decimal("1") + activation_pct)


def trailing_stop_price(*, high_water_mark_usd: Decimal, trail_pct: Decimal) -> Decimal:
    return (high_water_mark_usd * (Decimal("1") - trail_pct)).quantize(
        Decimal("0.000000000000000001")
    )
