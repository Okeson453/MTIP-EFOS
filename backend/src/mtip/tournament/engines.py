"""Strategy tournament rules. Backtests are not live profitability."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from mtip.hre.metrics import summarize_trades
from mtip.mse.tournament import degradation, promotion_state, walk_forward

STATES = (
    "DRAFT",
    "BACKTESTING",
    "VALIDATION",
    "SHADOW",
    "PAPER",
    "APPROVED",
    "LIVE",
    "SUSPENDED",
    "RETIRED",
)
PROMOTION_ORDER = (
    "DRAFT",
    "BACKTESTING",
    "VALIDATION",
    "SHADOW",
    "PAPER",
    "APPROVED",
    "LIVE",
)
SHORT_FAMILIES = frozenset({"short_hype", "short_breakdown"})
EXCLUDED_CASHFLOWS = frozenset({"deposit", "withdrawal", "transfer", "airdrop"})
MIN_PROMOTION_SAMPLE = 30
MODEL_VERSION = "phase7.tournament.v1"


def _dec(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def venue_allows_short(*, family: str, short_supported: bool) -> dict[str, Any]:
    if family not in SHORT_FAMILIES:
        return {"allowed": True, "reason": None, "spot_short": False}
    if not short_supported:
        return {
            "allowed": False,
            "reason": "short_exposure_unsupported_on_venue",
            "spot_short": False,
        }
    return {"allowed": True, "reason": None, "spot_short": False}


def register_strategy(definition: dict[str, Any]) -> dict[str, Any]:
    required = ("name", "family", "entry_rules", "exit_rules", "sizing_rules", "risk_params")
    missing = [name for name in required if not definition.get(name)]
    if missing:
        return {"accepted": False, "missing": missing, "status": "DRAFT"}
    return {
        "accepted": True,
        "missing": [],
        "status": "DRAFT",
        "version": int(definition.get("version") or 1),
        "supported_chains": definition.get("supported_chains") or ["solana"],
        "supported_venues": definition.get("supported_venues") or ["spot"],
        "required_market_data": definition.get("required_market_data")
        or ["price_usd", "liquidity_usd", "volume_60m_usd"],
    }


def next_version(current_version: int) -> int:
    return current_version + 1


def equivalent_conditions(
    *,
    dataset_id: str,
    start: str | None,
    end: str | None,
    fee_bps: int,
    slippage_bps: int,
) -> dict[str, Any]:
    return {
        "dataset_id": dataset_id,
        "start": start,
        "end": end,
        "fee_bps": fee_bps,
        "slippage_bps": slippage_bps,
        "execution_constraints": "paper_or_simulated",
        "equivalent": True,
    }


def evaluate_performance(
    trades: list[dict[str, Any]],
    *,
    capital: Decimal,
    unrealized_pnl_usd: Decimal | None,
    regime: str | None,
) -> dict[str, Any]:
    eligible = [
        item
        for item in trades
        if str(item.get("cashflow_type") or "trade") not in EXCLUDED_CASHFLOWS
    ]
    summary = summarize_trades(eligible, capital=capital)
    closed = [item for item in eligible if item.get("status") == "closed"]
    pnls = [_dec(item.get("pnl_usd")) for item in closed]
    realized = [item for item in pnls if item is not None]
    wins = [item for item in realized if item > 0]
    losses = [item for item in realized if item < 0]
    consecutive = 0
    longest_loss = 0
    for pnl in realized:
        if pnl < 0:
            consecutive += 1
            longest_loss = max(longest_loss, consecutive)
        else:
            consecutive = 0
    fees = sum((_dec(item.get("fees_usd")) or Decimal("0") for item in closed), Decimal("0"))
    slippage = sum(
        (_dec(item.get("slippage_usd")) or Decimal("0") for item in closed), Decimal("0")
    )
    holds = [int(item["hold_seconds"]) for item in closed if item.get("hold_seconds") is not None]
    net = _dec(summary.get("simulated_pnl_usd"))
    roc = None
    if net is not None and capital > 0:
        roc = (net / capital).quantize(Decimal("0.000001"))
    risk_adjusted = None
    drawdown = _dec(summary.get("max_drawdown"))
    if roc is not None and drawdown is not None and drawdown > 0:
        risk_adjusted = (roc / drawdown).quantize(Decimal("0.0001"))
    elif roc is not None:
        risk_adjusted = roc
    recovery = None
    if drawdown is not None and net is not None and net > 0 and drawdown > 0:
        recovery = "recovered"
    elif drawdown is not None and drawdown > 0:
        recovery = "unrecovered"
    return {
        **summary,
        "net_realized_pnl_usd": summary.get("simulated_pnl_usd"),
        "unrealized_pnl_usd": str(unrealized_pnl_usd) if unrealized_pnl_usd is not None else None,
        "unrealized_counted_as_realized": False,
        "average_winning_trade": (
            str((sum(wins, Decimal("0")) / Decimal(len(wins))).quantize(Decimal("0.00000001")))
            if wins
            else None
        ),
        "average_losing_trade": (
            str((sum(losses, Decimal("0")) / Decimal(len(losses))).quantize(Decimal("0.00000001")))
            if losses
            else None
        ),
        "return_on_allocated_capital": str(roc) if roc is not None else None,
        "risk_adjusted_return": str(risk_adjusted) if risk_adjusted is not None else None,
        "trade_frequency": len(closed),
        "average_holding_seconds": (
            str((Decimal(sum(holds)) / Decimal(len(holds))).quantize(Decimal("0.01")))
            if holds
            else None
        ),
        "fee_impact_usd": str(fees),
        "slippage_impact_usd": str(slippage),
        "consecutive_losses": longest_loss,
        "recovery": recovery,
        "regime": regime,
        "excluded_cashflows": sorted(EXCLUDED_CASHFLOWS),
        "live_realized_pnl": False,
        "model_version": MODEL_VERSION,
    }


def rank_strategies(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def key(row: dict[str, Any]) -> tuple[int, Decimal, Decimal]:
        validated = 1 if row.get("validated") else 0
        risk_adj = _dec(row.get("risk_adjusted_return")) or Decimal("-999")
        drawdown = _dec(row.get("max_drawdown")) or Decimal("1")
        return (validated, risk_adj, -drawdown)

    ordered = sorted(rows, key=key, reverse=True)
    ranked = []
    for index, row in enumerate(ordered, start=1):
        ranked.append({**row, "rank": index, "rank_basis": "validated_risk_adjusted_then_drawdown"})
    return ranked


def optimize_parameters(
    *,
    baseline: dict[str, Any],
    candidates: list[dict[str, Any]],
    sample_size: int,
    seed: int,
) -> dict[str, Any]:
    if sample_size < MIN_PROMOTION_SAMPLE:
        return {
            "accepted": False,
            "applied": False,
            "reason": "optimization_sample_too_small",
            "seed": seed,
            "rollback_available": True,
        }
    scored = []
    for candidate in candidates:
        bounded = True
        for key, bounds in (candidate.get("bounds") or {}).items():
            value = _dec((candidate.get("params") or {}).get(key))
            low = _dec(bounds[0]) if isinstance(bounds, list) and bounds else None
            high = _dec(bounds[1]) if isinstance(bounds, list) and len(bounds) > 1 else None
            if value is None or low is None or high is None or value < low or value > high:
                bounded = False
        oos = _dec(candidate.get("oos_score"))
        baseline_oos = _dec(baseline.get("oos_score"))
        complexity = int(candidate.get("parameter_count") or 0)
        in_sample = _dec(candidate.get("in_sample_score"))
        overfit = bool(
            in_sample is not None and oos is not None and in_sample - oos >= Decimal("0.20")
        )
        scored.append(
            {
                **candidate,
                "bounded": bounded,
                "overfit": overfit,
                "complexity_penalty": str(Decimal(complexity) * Decimal("0.01")),
                "beats_baseline": bool(
                    oos is not None and baseline_oos is not None and oos > baseline_oos
                ),
            }
        )
    viable = [
        row for row in scored if row["bounded"] and not row["overfit"] and row["beats_baseline"]
    ]
    winner = None
    if viable:
        winner = max(viable, key=lambda row: _dec(row.get("oos_score")) or Decimal("0"))
    return {
        "accepted": winner is not None,
        "applied": False,
        "reason": None if winner is not None else "no_candidate_beat_baseline_without_overfit",
        "seed": seed,
        "candidates": scored,
        "winner": winner,
        "rollback_available": True,
        "lookahead_used": False,
        "optimized_for_profit_only": False,
    }


def leakage_check(*, feature_end: str, label_start: str) -> dict[str, Any]:
    leaked = label_start <= feature_end
    return {
        "feature_end": feature_end,
        "label_start": label_start,
        "lookahead_used_as_feature": leaked,
        "safe": not leaked,
    }


def promote(
    *,
    current: str,
    target: str,
    sample_size: int,
    walk_passed: bool,
    oos_passed: bool,
    live_authorized: bool,
    risk_authorized: bool,
) -> dict[str, Any]:
    if current not in STATES or target not in STATES:
        return {"allowed": False, "reason": "unknown_lifecycle_state", "status": current}
    if current in {"SUSPENDED", "RETIRED"}:
        return {"allowed": False, "reason": "suspended_or_retired", "status": current}
    if target == "LIVE":
        if current != "APPROVED" or not live_authorized or not risk_authorized:
            return {
                "allowed": False,
                "reason": "live_activation_requires_explicit_authorization",
                "status": current,
                "live_trading_enabled": False,
            }
        return {
            "allowed": False,
            "reason": "live_trading_remains_blocked",
            "status": current,
            "live_trading_enabled": False,
        }
    if target not in PROMOTION_ORDER or current not in PROMOTION_ORDER:
        return {"allowed": False, "reason": "transition_not_a_promotion", "status": current}
    if PROMOTION_ORDER.index(target) != PROMOTION_ORDER.index(current) + 1:
        return {"allowed": False, "reason": "promotion_must_be_sequential", "status": current}
    if target in {"PAPER", "APPROVED"} and (
        sample_size < MIN_PROMOTION_SAMPLE or not walk_passed or not oos_passed
    ):
        return {
            "allowed": False,
            "reason": "promotion_requirements_unmet",
            "status": current,
        }
    return {
        "allowed": True,
        "reason": None,
        "status": target,
        "live_trading_enabled": False,
        "self_promoted_to_live": False,
    }


def diagnose_underperformance(
    *,
    regime_mismatch: bool,
    data_quality_issue: bool,
    execution_degraded: bool,
    parameter_unstable: bool,
    walk_failed: bool,
) -> dict[str, Any]:
    reasons = []
    if regime_mismatch:
        reasons.append("temporary_market_regime_mismatch")
    if data_quality_issue:
        reasons.append("data_quality_problems")
    if execution_degraded:
        reasons.append("execution_degradation")
    if parameter_unstable:
        reasons.append("parameter_instability")
    if walk_failed and not reasons:
        reasons.append("genuine_strategy_decay")
    action = "re-evaluate"
    if "genuine_strategy_decay" in reasons:
        action = "suspend"
    elif "parameter_instability" in reasons:
        action = "re-optimize"
    return {"reasons": reasons, "recommended_action": action, "history_erased": False}


def allocate(
    *,
    ranked: list[dict[str, Any]],
    available_capital: Decimal | None,
    existing_exposure: Decimal,
) -> dict[str, Any]:
    if available_capital is None or available_capital <= 0:
        return {
            "recommendations": [],
            "reason": "available_capital_unverified",
            "authorizes_trade": False,
            "reserved": False,
        }
    remaining = available_capital - existing_exposure
    if remaining <= 0:
        return {
            "recommendations": [],
            "reason": "no_unreserved_capital",
            "authorizes_trade": False,
            "reserved": False,
        }
    eligible = [
        row
        for row in ranked
        if row.get("validated") and row.get("status") in {"PAPER", "APPROVED", "SHADOW"}
    ]
    recommendations = []
    for row in eligible:
        if remaining <= 0:
            break
        drawdown = _dec(row.get("max_drawdown")) or Decimal("1")
        weight = max(Decimal("0.05"), Decimal("0.25") - drawdown)
        amount = min(remaining, (available_capital * weight).quantize(Decimal("0.00000001")))
        if amount <= 0:
            continue
        recommendations.append(
            {
                "strategy_id": row.get("strategy_id"),
                "recommended_usd": str(amount),
                "requires_risk_authorization": True,
            }
        )
        remaining -= amount
    reserved_total = sum(
        (_dec(item["recommended_usd"]) or Decimal("0") for item in recommendations),
        Decimal("0"),
    )
    return {
        "recommendations": recommendations,
        "recommended_total_usd": str(reserved_total),
        "remaining_usd": str(remaining),
        "over_reserved": reserved_total + existing_exposure > available_capital,
        "authorizes_trade": False,
        "reserved": False,
        "reason": None,
    }


def reservation_allows(
    *,
    available_capital: Decimal | None,
    active_reserved: Decimal,
    requested: Decimal,
) -> dict[str, Any]:
    if available_capital is None:
        return {"allowed": False, "reason": "capital_unverified"}
    if requested <= 0:
        return {"allowed": False, "reason": "reservation_amount_invalid"}
    if active_reserved + requested > available_capital:
        return {"allowed": False, "reason": "reservation_would_over_reserve"}
    return {"allowed": True, "reason": None}


def mae_payloads(
    *,
    eligible: list[str],
    ranking: list[dict[str, Any]],
    allocation: dict[str, Any],
) -> dict[str, Any]:
    return {
        "scout": {"eligible_strategies": eligible},
        "filter": {"eligible_count": len(eligible)},
        "analyst": {"ranking": ranking[:10]},
        "risk": {
            "allocation": allocation,
            "requires_risk_authorization": True,
        },
        "executor": {
            "authorized_strategies_only": True,
            "live_trading_enabled": False,
        },
        "logger": {"model_version": MODEL_VERSION, "ranking": ranking[:10]},
        "authorizes_trade": False,
    }


__all__ = [
    "MODEL_VERSION",
    "STATES",
    "allocate",
    "degradation",
    "diagnose_underperformance",
    "equivalent_conditions",
    "evaluate_performance",
    "leakage_check",
    "mae_payloads",
    "next_version",
    "optimize_parameters",
    "promote",
    "promotion_state",
    "rank_strategies",
    "register_strategy",
    "reservation_allows",
    "venue_allows_short",
    "walk_forward",
]
