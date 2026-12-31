"""Adaptive profit rules. Displayed marks are never treated as executable proceeds."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

STATES = (
    "OPENING",
    "OPEN",
    "PROFIT_EVALUATION",
    "PROFIT_PROTECTION",
    "PARTIAL_EXIT_PENDING",
    "PARTIALLY_CLOSED",
    "EXIT_PENDING",
    "CLOSED",
    "EXIT_FAILED",
    "RECOVERY_REQUIRED",
)
ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "OPENING": frozenset({"OPEN", "EXIT_FAILED", "RECOVERY_REQUIRED"}),
    "OPEN": frozenset(
        {
            "PROFIT_EVALUATION",
            "PROFIT_PROTECTION",
            "PARTIAL_EXIT_PENDING",
            "EXIT_PENDING",
            "RECOVERY_REQUIRED",
        }
    ),
    "PROFIT_EVALUATION": frozenset(
        {
            "OPEN",
            "PROFIT_PROTECTION",
            "PARTIAL_EXIT_PENDING",
            "EXIT_PENDING",
            "RECOVERY_REQUIRED",
        }
    ),
    "PROFIT_PROTECTION": frozenset(
        {
            "PARTIAL_EXIT_PENDING",
            "EXIT_PENDING",
            "PROFIT_EVALUATION",
            "RECOVERY_REQUIRED",
        }
    ),
    "PARTIAL_EXIT_PENDING": frozenset({"PARTIALLY_CLOSED", "EXIT_FAILED", "RECOVERY_REQUIRED"}),
    "PARTIALLY_CLOSED": frozenset(
        {
            "PROFIT_PROTECTION",
            "PARTIAL_EXIT_PENDING",
            "EXIT_PENDING",
            "RECOVERY_REQUIRED",
        }
    ),
    "EXIT_PENDING": frozenset({"CLOSED", "EXIT_FAILED", "RECOVERY_REQUIRED"}),
    "EXIT_FAILED": frozenset({"RECOVERY_REQUIRED", "EXIT_PENDING", "OPEN", "PARTIALLY_CLOSED"}),
    "RECOVERY_REQUIRED": frozenset({"EXIT_PENDING", "OPEN", "PARTIALLY_CLOSED", "CLOSED"}),
    "CLOSED": frozenset(),
}
THRESHOLDS = (
    Decimal("0.05"),
    Decimal("0.10"),
    Decimal("0.15"),
    Decimal("0.20"),
    Decimal("0.30"),
    Decimal("0.50"),
)
DEFAULT_PARTIAL_FRACTION = Decimal("0.40")


def _dec(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def transition_state(current: str, target: str) -> dict[str, Any]:
    if current not in ALLOWED_TRANSITIONS:
        return {"allowed": False, "state": current, "reason": "unknown_state"}
    if target not in ALLOWED_TRANSITIONS[current]:
        return {"allowed": False, "state": current, "reason": "illegal_transition"}
    return {"allowed": True, "state": target, "reason": None}


def executable_exit_quote(
    *,
    quantity: Decimal | None,
    quote_proceeds_usd: Decimal | None,
    quote_age_seconds: int | None,
    max_age_seconds: int,
    mark_price_usd: Decimal | None,
    source: str | None,
) -> dict[str, Any]:
    if quantity is None or quantity <= 0:
        return {
            "executable": False,
            "proceeds_usd": None,
            "reason": "sellable_quantity_unverified",
            "mark_price_used": False,
        }
    if quote_proceeds_usd is None or quote_age_seconds is None:
        return {
            "executable": False,
            "proceeds_usd": None,
            "reason": "executable_sell_quote_unavailable",
            "mark_price_usd": str(mark_price_usd) if mark_price_usd is not None else None,
            "mark_price_used": False,
        }
    if quote_age_seconds > max_age_seconds:
        return {
            "executable": False,
            "proceeds_usd": None,
            "reason": "executable_sell_quote_stale",
            "mark_price_used": False,
        }
    return {
        "executable": True,
        "proceeds_usd": str(quote_proceeds_usd),
        "unit_price_usd": str(
            (quote_proceeds_usd / quantity).quantize(Decimal("0.000000000000000001"))
        ),
        "source": source,
        "reason": None,
        "mark_price_used": False,
    }


def net_pnl(
    *,
    exit_proceeds_usd: Decimal | None,
    entry_cost_usd: Decimal | None,
    entry_fees_usd: Decimal | None,
    exit_fees_usd: Decimal | None,
    priority_fees_usd: Decimal | None,
    network_costs_usd: Decimal | None,
    other_costs_usd: Decimal | None,
    realized: bool,
) -> dict[str, Any]:
    missing = [
        name
        for name, value in {
            "exit_proceeds": exit_proceeds_usd,
            "entry_cost": entry_cost_usd,
        }.items()
        if value is None
    ]
    if missing:
        return {
            "net_pnl_usd": None,
            "kind": "realized" if realized else "unrealized",
            "reason": "pnl_inputs_unverified",
            "missing": missing,
        }
    costs = [
        entry_fees_usd,
        exit_fees_usd,
        priority_fees_usd,
        network_costs_usd,
        other_costs_usd,
    ]
    if any(item is None for item in costs):
        return {
            "net_pnl_usd": None,
            "kind": "realized" if realized else "unrealized",
            "reason": "execution_costs_unverified",
        }
    assert exit_proceeds_usd is not None and entry_cost_usd is not None
    total_cost = entry_cost_usd + sum((item or Decimal("0") for item in costs), Decimal("0"))
    net = (exit_proceeds_usd - total_cost).quantize(Decimal("0.00000001"))
    return {
        "net_pnl_usd": str(net),
        "kind": "realized" if realized else "unrealized",
        "entry_cost_usd": str(entry_cost_usd),
        "exit_proceeds_usd": str(exit_proceeds_usd),
        "reason": None,
    }


def profit_band(net_return: Decimal | None) -> str | None:
    if net_return is None:
        return None
    if net_return < Decimal("0.05"):
        return "below_5"
    if net_return < Decimal("0.10"):
        return "eval_5"
    if net_return < Decimal("0.15"):
        return "eval_10"
    if net_return < Decimal("0.20"):
        return "eval_15"
    if net_return < Decimal("0.30"):
        return "eval_20_30"
    if net_return < Decimal("0.50"):
        return "trail_30_50"
    return "trail_50_plus"


def adaptive_trail_pct(
    *,
    volatility: Decimal | None,
    liquidity_usd: Decimal | None,
    momentum_direction: str | None,
) -> Decimal | None:
    if volatility is None:
        return None
    trail = max(volatility * Decimal("1.8"), Decimal("0.04"))
    if momentum_direction == "up":
        trail += Decimal("0.02")
    if liquidity_usd is not None and liquidity_usd < Decimal("20000"):
        trail = min(trail, Decimal("0.06"))
    return min(trail, Decimal("0.25")).quantize(Decimal("0.0001"))


def remaining_after_partial(
    *,
    quantity: Decimal,
    sold_quantity: Decimal,
    entry_cost_usd: Decimal,
) -> dict[str, Any]:
    if sold_quantity <= 0 or sold_quantity >= quantity:
        return {
            "remaining_quantity": None,
            "remaining_cost_usd": None,
            "reason": "partial_quantity_invalid",
        }
    remaining = quantity - sold_quantity
    remaining_cost = (entry_cost_usd * remaining / quantity).quantize(Decimal("0.00000001"))
    return {
        "remaining_quantity": str(remaining),
        "remaining_cost_usd": str(remaining_cost),
        "sold_quantity": str(sold_quantity),
        "reason": None,
    }


def decide_profit_action(
    *,
    net_return: Decimal | None,
    quote_executable: bool,
    momentum_direction: str | None,
    higher_high: bool | None,
    higher_low: bool | None,
    volume_acceleration: Decimal | None,
    liquidity_change: Decimal | None,
    whale_distribution: bool,
    whale_accumulation: bool,
    adversarial_high_risk: bool | None,
    security_failed: bool,
    emergency: bool,
    hard_risk_limit: bool,
    thesis_invalid: bool,
    trail_triggered: bool,
    already_partial: bool,
    hold_seconds: int | None,
    max_duration_seconds: int | None,
    partial_fraction: Decimal = DEFAULT_PARTIAL_FRACTION,
) -> dict[str, Any]:
    evidence = {
        "net_return": str(net_return) if net_return is not None else None,
        "band": profit_band(net_return),
        "momentum_direction": momentum_direction,
        "higher_high": higher_high,
        "higher_low": higher_low,
        "hold_seconds": hold_seconds,
        "mandatory_hold": False,
        "unconditional_15_exit": False,
        "quote_executable": quote_executable,
    }
    if security_failed:
        return _decision("FULL_EXIT", "critical_security_failure", evidence, "0.9500")
    if emergency or not quote_executable and (security_failed or emergency):
        return _decision("EMERGENCY_REVIEW", "emergency_or_unexecutable_exit", evidence, "0.9000")
    if not quote_executable:
        return _decision(
            "EMERGENCY_REVIEW", "executable_sell_quote_unavailable", evidence, "0.8000"
        )
    if hard_risk_limit:
        return _decision("FULL_EXIT", "hard_portfolio_risk_limit", evidence, "0.9000")
    if thesis_invalid:
        return _decision("FULL_EXIT", "trade_thesis_invalidated", evidence, "0.8500")
    if adversarial_high_risk is True or whale_distribution:
        return _decision("FULL_EXIT", "distribution_or_manipulation", evidence, "0.8000")
    if trail_triggered:
        return _decision("FULL_EXIT", "trailing_protection_triggered", evidence, "0.8000")
    if max_duration_seconds is not None and hold_seconds is not None:
        if hold_seconds >= max_duration_seconds:
            return _decision("FULL_EXIT", "strategy_max_duration", evidence, "0.7000")
    band = profit_band(net_return)
    strong = (
        momentum_direction == "up"
        and higher_high is True
        and (higher_low is True or higher_low is None)
        and whale_accumulation
        and not whale_distribution
    )
    weak = momentum_direction == "down" or (
        volume_acceleration is not None and volume_acceleration < 0
    )
    if band in {"eval_5", "eval_10"} and weak:
        return _decision("FULL_EXIT", "early_profit_with_weak_momentum", evidence, "0.7000")
    if band == "eval_15" and weak and not already_partial:
        return _decision(
            "PARTIAL_EXIT",
            "fifteen_percent_partial_with_weak_momentum",
            evidence,
            "0.7200",
            fraction=partial_fraction,
        )
    if band in {"eval_15", "eval_20_30", "trail_30_50", "trail_50_plus"} and strong:
        return _decision("HOLD", "momentum_supports_continuation", evidence, "0.7400")
    if band in {"trail_30_50", "trail_50_plus"}:
        return _decision(
            "TIGHTEN_TRAILING_PROTECTION", "protect_accumulated_profit", evidence, "0.7600"
        )
    if band in {"eval_5", "eval_10", "eval_15"}:
        return _decision("HOLD", "profit_evaluation_not_an_exit", evidence, "0.6500")
    if liquidity_change is not None and liquidity_change <= Decimal("-0.25"):
        return _decision("FULL_EXIT", "liquidity_deterioration", evidence, "0.8200")
    return _decision("HOLD", "no_exit_condition", evidence, "0.5500")


def _decision(
    action: str,
    reason: str,
    evidence: dict[str, Any],
    confidence: str,
    *,
    fraction: Decimal | None = None,
) -> dict[str, Any]:
    return {
        "action": action,
        "reason": reason,
        "evidence": evidence,
        "confidence": confidence,
        "partial_fraction": str(fraction) if fraction is not None else None,
        "executable_order": False,
        "evaluated_at_required": True,
    }


def copy_divergence(
    *,
    mode: str,
    source_exited: bool,
    mt_action: str,
    reliability: Decimal | None,
) -> dict[str, Any]:
    if mode != "intelligent":
        return {
            "mirror": source_exited and mode == "direct",
            "diverged": False,
            "reason": "direct_or_non_intelligent_mode",
        }
    if source_exited and mt_action == "HOLD":
        return {
            "mirror": False,
            "diverged": True,
            "reason": "intelligent_hold_after_source_exit",
            "reliability": str(reliability) if reliability is not None else None,
        }
    if source_exited and mt_action in {"PARTIAL_EXIT", "FULL_EXIT"}:
        return {
            "mirror": mt_action == "FULL_EXIT",
            "diverged": mt_action != "FULL_EXIT",
            "reason": mt_action,
        }
    return {"mirror": False, "diverged": False, "reason": "no_source_exit"}


def capital_release(
    *,
    confirmed_exit: bool,
    already_released: bool,
    recovered_usd: Decimal | None,
    partial: bool,
) -> dict[str, Any]:
    if not confirmed_exit:
        return {"released_usd": None, "reason": "exit_not_confirmed"}
    if already_released and not partial:
        return {"released_usd": None, "reason": "duplicate_release_prevented"}
    if recovered_usd is None:
        return {"released_usd": None, "reason": "recovered_capital_unverified"}
    return {
        "released_usd": str(recovered_usd),
        "partial": partial,
        "reason": None,
        "duplicate": False,
    }


def quote_is_fresh(observed_at: datetime | None, now: datetime, max_age_seconds: int) -> int | None:
    if observed_at is None:
        return None
    return max(int((now - observed_at).total_seconds()), 0)
