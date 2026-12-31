"""Copy-trading rules. Missing evidence rejects the copy; it never invents a fill."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from mtip.intel.consensus import consensus_decision
from mtip.intel.engines import allocate_capital

COPY_MODES = ("direct", "intelligent", "consensus")
DEFAULT_MODE = "intelligent"
DEFAULT_MAX_SIGNAL_AGE_SECONDS = 120
DEFAULT_MAX_ENTRY_DEVIATION = Decimal("0.08")
ESTABLISHED_MIN_TRADES = 20
EMERGING_MIN_TRADES = 3


def _dec(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def classify_wallet_maturity(
    *,
    complete: bool,
    priced_trades: int,
    window_days: int | None,
) -> dict[str, Any]:
    if priced_trades <= 1:
        return {
            "maturity": "unclassified",
            "confidence": None,
            "reason": "one_successful_trade_is_not_profitability",
        }
    if complete and priced_trades >= ESTABLISHED_MIN_TRADES and (window_days or 0) >= 30:
        return {
            "maturity": "established",
            "confidence": "0.8000",
            "reason": "complete_history_and_sample",
        }
    if priced_trades >= EMERGING_MIN_TRADES:
        return {
            "maturity": "emerging",
            "confidence": "0.4000",
            "reason": "early_sample_lower_confidence",
        }
    return {
        "maturity": "unclassified",
        "confidence": None,
        "reason": "insufficient_sample",
    }


def trading_pnl_excludes_transfers(flows: list[dict[str, Any]]) -> dict[str, Any]:
    buys = [row for row in flows if row.get("side") == "buy"]
    sells = [row for row in flows if row.get("side") == "sell"]
    transfers = [row for row in flows if str(row.get("side") or "").startswith("transfer")]
    return {
        "buy_count": len(buys),
        "sell_count": len(sells),
        "transfer_count": len(transfers),
        "transfers_excluded_from_pnl": True,
    }


def qualify_wallet(
    *,
    maturity: str,
    complete: bool,
    realized_pnl_usd: Decimal | None,
    net_realized_pnl_usd: Decimal | None,
    win_rate: Decimal | None,
    profit_factor: Decimal | None,
    max_drawdown: Decimal | None,
    trade_count: int,
    consistency: Decimal | None,
    includes_unrealized_only: bool,
    manipulation: bool,
    insider: bool,
    follower_delay_penalty: Decimal | None,
) -> dict[str, Any]:
    reasons: list[str] = []
    if includes_unrealized_only:
        reasons.append("unrealized_only")
    if not complete and maturity != "emerging":
        reasons.append("incomplete_reconstruction")
    if realized_pnl_usd is None or net_realized_pnl_usd is None:
        reasons.append("realized_pnl_unverified")
    if win_rate is None or profit_factor is None or max_drawdown is None:
        reasons.append("performance_metrics_incomplete")
    if trade_count < EMERGING_MIN_TRADES:
        reasons.append("sample_too_small")
    if manipulation:
        reasons.append("manipulation_evidence")
    if insider:
        reasons.append("suspected_insider")
    metrics_used = [
        name
        for name, value in {
            "realized_pnl": realized_pnl_usd,
            "win_rate": win_rate,
            "profit_factor": profit_factor,
            "drawdown": max_drawdown,
            "consistency": consistency,
        }.items()
        if value is not None
    ]
    if len(metrics_used) < 3:
        reasons.append("single_metric_insufficient")
    score = None
    confidence = None
    status = "rejected"
    if (
        not reasons
        and win_rate is not None
        and profit_factor is not None
        and max_drawdown is not None
    ):
        score = win_rate
        if consistency is not None:
            score = (score + consistency) / Decimal("2")
        if profit_factor > 1:
            score = min(score + Decimal("0.05"), Decimal("1"))
        if max_drawdown > Decimal("0.40"):
            score = max(score - Decimal("0.15"), Decimal("0"))
        if follower_delay_penalty is not None:
            score = max(score - follower_delay_penalty, Decimal("0"))
        if net_realized_pnl_usd is not None and net_realized_pnl_usd <= 0:
            score = min(score, Decimal("0.4900"))
        score = score.quantize(Decimal("0.0001"))
        if maturity == "emerging":
            status = "emerging_watch"
            confidence = Decimal("0.4000")
            score = min(score, Decimal("0.5900"))
        elif maturity == "established" and score >= Decimal("0.60"):
            status = "qualified"
            confidence = Decimal("0.7500")
        else:
            status = "rejected"
            confidence = Decimal("0.5000")
    elif maturity == "emerging" and trade_count >= EMERGING_MIN_TRADES and not manipulation:
        status = "emerging_watch"
        confidence = Decimal("0.3500")
    return {
        "reliability_score": str(score) if score is not None else None,
        "confidence": str(confidence) if confidence is not None else None,
        "qualification_status": status,
        "reasons": reasons,
        "metrics_used": metrics_used,
        "maturity": maturity,
        "single_metric_qualification": False,
    }


def classify_source_event(
    *,
    side: str | None,
    quote_amount: Decimal | None,
    token_delta: Decimal | None,
    status: str | None,
) -> dict[str, Any]:
    if status == "failed":
        return {"event_type": "failed", "genuine_purchase": False, "copyable": False}
    if side == "buy" and quote_amount is not None and quote_amount > 0:
        return {"event_type": "buy", "genuine_purchase": True, "copyable": True}
    if side == "sell" and quote_amount is not None and quote_amount > 0:
        return {"event_type": "sell", "genuine_purchase": False, "copyable": True}
    if token_delta is not None and (quote_amount is None or quote_amount == 0):
        kind = "transfer_in" if token_delta > 0 else "transfer_out"
        return {"event_type": kind, "genuine_purchase": False, "copyable": False}
    return {"event_type": "non_purchase", "genuine_purchase": False, "copyable": False}


def detect_position_change(
    *,
    previous_qty: Decimal | None,
    current_qty: Decimal | None,
) -> str | None:
    if current_qty is None:
        return None
    if previous_qty is None or previous_qty == 0:
        return "new_purchase" if current_qty > 0 else None
    if current_qty > previous_qty:
        return "additional_purchase"
    if current_qty == 0:
        return "full_exit"
    if current_qty < previous_qty:
        return "partial_sell"
    return "unchanged"


def signal_freshness(
    *,
    observed_at: datetime | None,
    now: datetime,
    max_age_seconds: int,
) -> dict[str, Any]:
    if observed_at is None:
        return {"fresh": False, "age_seconds": None, "reason": "signal_time_unverified"}
    age = max(int((now - observed_at).total_seconds()), 0)
    if age > max_age_seconds:
        return {"fresh": False, "age_seconds": age, "reason": "stale_signal"}
    return {"fresh": True, "age_seconds": age, "reason": None}


def entry_price_deviation(
    *,
    source_price: Decimal | None,
    follower_price: Decimal | None,
    max_deviation: Decimal,
) -> dict[str, Any]:
    if source_price is None or follower_price is None or source_price <= 0:
        return {"allowed": False, "deviation": None, "reason": "entry_price_unverified"}
    deviation = (follower_price - source_price) / source_price
    if deviation > max_deviation:
        return {
            "allowed": False,
            "deviation": str(deviation.quantize(Decimal("0.000001"))),
            "reason": "entry_price_deviation_exceeded",
        }
    return {
        "allowed": True,
        "deviation": str(deviation.quantize(Decimal("0.000001"))),
        "reason": None,
    }


def validate_copy_entry(
    *,
    mint: str | None,
    chain: str | None,
    mcie_verdict: str | None,
    qualification_status: str | None,
    signal_fresh: bool,
    buy_quote: Decimal | None,
    sell_quote: Decimal | None,
    liquidity_usd: Decimal | None,
    slippage_bps: int | None,
    max_slippage_bps: int,
    price_deviation_allowed: bool,
    holder_concentration: Decimal | None,
    max_holder_concentration: Decimal,
    adversarial_high_risk: bool | None,
    available_capital: Decimal | None,
    risk_authorized: bool,
) -> dict[str, Any]:
    reasons: list[str] = []
    if not mint:
        reasons.append("mint_unverified")
    if chain != "solana":
        reasons.append("chain_unsupported_or_unverified")
    if mcie_verdict != "pass":
        reasons.append("token_security_not_pass")
    if qualification_status not in {"qualified", "emerging_watch"}:
        reasons.append("source_wallet_not_qualified")
    if not signal_fresh:
        reasons.append("stale_or_unverified_signal")
    if buy_quote is None:
        reasons.append("buy_quote_unverified")
    if sell_quote is None:
        reasons.append("sell_quote_unverified")
    if liquidity_usd is None or liquidity_usd <= 0:
        reasons.append("liquidity_unverified")
    if slippage_bps is None:
        reasons.append("slippage_unverified")
    elif slippage_bps > max_slippage_bps:
        reasons.append("slippage_exceeds_limit")
    if not price_deviation_allowed:
        reasons.append("entry_price_deviation")
    if holder_concentration is None:
        reasons.append("holder_concentration_unverified")
    elif holder_concentration > max_holder_concentration:
        reasons.append("holder_concentration_exceeded")
    if adversarial_high_risk is not False:
        reasons.append("adversarial_risk_unverified_or_high")
    if available_capital is None or available_capital <= 0:
        reasons.append("available_capital_unverified")
    if not risk_authorized:
        reasons.append("risk_authorization_required")
    return {
        "eligible": not reasons,
        "reasons": reasons,
        "copied_only_because_wallet_bought": False,
    }


def follower_size(
    *,
    mode: str,
    capital_usd: Decimal | None,
    reliability: Decimal | None,
    opportunity_score: Decimal | None,
    liquidity_usd: Decimal | None,
    reserved_usd: Decimal,
    requested_usd: Decimal | None,
    max_allocation_pct: Decimal,
    open_positions: int,
    max_positions: int,
) -> dict[str, Any]:
    if mode not in {"fixed", "percent", "confidence", "liquidity"}:
        mode = "confidence"
    if capital_usd is None:
        return {"size_usd": None, "reason": "capital_unavailable", "copies_source_size": False}
    base = requested_usd
    if mode == "fixed" and requested_usd is None:
        return {
            "size_usd": None,
            "reason": "fixed_allocation_unconfigured",
            "copies_source_size": False,
        }
    if base is None:
        base = (capital_usd * max_allocation_pct).quantize(Decimal("0.00000001"))
    if mode == "percent":
        base = (capital_usd * max_allocation_pct).quantize(Decimal("0.00000001"))
    if mode == "confidence":
        if reliability is None or opportunity_score is None:
            return {
                "size_usd": None,
                "reason": "confidence_inputs_unverified",
                "copies_source_size": False,
            }
        base = (base * reliability * opportunity_score).quantize(Decimal("0.00000001"))
    allocated = allocate_capital(
        available_usd=capital_usd,
        reserved_usd=reserved_usd,
        requested_usd=base,
        liquidity_usd=liquidity_usd,
        open_positions=open_positions,
        max_positions=max_positions,
        token_exposure_usd=Decimal("0"),
        max_token_exposure_usd=capital_usd * max_allocation_pct,
        portfolio_exposure_usd=reserved_usd,
        max_portfolio_exposure_usd=capital_usd,
        protected_reserve_usd=Decimal("25"),
        drawdown_pct=None,
        max_drawdown_pct=Decimal("0.20"),
    )
    return {
        "size_usd": allocated.get("allocated_usd"),
        "reason": allocated.get("reason"),
        "copies_source_size": False,
        "mode": mode,
    }


def intelligent_entry_quality(
    *,
    momentum_direction: str | None,
    opportunity_score: Decimal | None,
    reliability: Decimal | None,
    adversarial_high_risk: bool | None,
) -> dict[str, Any]:
    reasons: list[str] = []
    if momentum_direction not in {"up", "flat"}:
        reasons.append("momentum_not_supportive")
    if opportunity_score is None or opportunity_score < Decimal("0.55"):
        reasons.append("opportunity_score_insufficient")
    if reliability is None or reliability < Decimal("0.50"):
        reasons.append("wallet_reliability_insufficient")
    if adversarial_high_risk is not False:
        reasons.append("adversarial_not_cleared")
    return {"passed": not reasons, "reasons": reasons}


def consensus_copy(
    *,
    token_id: UUID,
    qualified_buyers: list[dict[str, Any]],
    relationships: list[dict[str, Any]],
    cluster_members: dict[UUID, set[UUID]],
    cluster_meta: dict[UUID, dict[str, Any]],
    timing_spread_seconds: int | None,
) -> dict[str, Any]:
    decision = consensus_decision(
        token_id=token_id,
        qualified_buyers=qualified_buyers,
        relationships=relationships,
        cluster_members=cluster_members,
        cluster_meta=cluster_meta,
    )
    independent = int(decision["independent_wallet_count"])
    clustered = int(decision["qualified_buyer_count"]) - independent
    confidence = None
    if independent >= 3:
        confidence = min(Decimal("0.40") + Decimal(independent) * Decimal("0.10"), Decimal("0.85"))
    false_consensus = clustered > 0 and independent < 3
    return {
        "independent_wallet_count": independent,
        "qualified_buyer_count": decision["qualified_buyer_count"],
        "false_consensus": false_consensus or independent < 3,
        "confidence": str(confidence) if confidence is not None else None,
        "timing_spread_seconds": timing_spread_seconds,
        "eligible": independent >= 3 and not false_consensus,
        "wallet_addresses": decision["wallet_addresses"],
        "note": "Several wallets buying the same token are not independent confirmations.",
    }


def copy_exit_decision(
    *,
    mode: str,
    source_exited: bool,
    source_partial: bool,
    mt_momentum: str | None,
    liquidity_change: Decimal | None,
    emergency: bool,
    trailing_triggered: bool,
) -> dict[str, Any]:
    if emergency:
        return {"action": "emergency_exit", "mirror_source": False, "reason": "emergency"}
    if mode == "direct":
        if source_exited:
            return {"action": "full_exit", "mirror_source": True, "reason": "direct_source_exit"}
        if source_partial:
            return {
                "action": "partial_exit",
                "mirror_source": True,
                "reason": "direct_source_partial",
            }
        return {"action": "hold", "mirror_source": False, "reason": "source_still_holding"}
    reasons = []
    if source_exited:
        reasons.append("source_exit_signal")
    if mt_momentum == "down":
        reasons.append("momentum_deterioration")
    if liquidity_change is not None and liquidity_change <= Decimal("-0.25"):
        reasons.append("liquidity_deterioration")
    if trailing_triggered:
        reasons.append("trailing_protection")
    if source_exited and mt_momentum == "up" and "liquidity_deterioration" not in reasons:
        return {
            "action": "hold",
            "mirror_source": False,
            "reason": "intelligent_hold_after_source_exit",
            "continue_monitoring": True,
        }
    if reasons:
        action = (
            "partial_exit"
            if source_partial and "liquidity_deterioration" not in reasons
            else "full_exit"
        )
        return {
            "action": action,
            "mirror_source": False,
            "reason": ",".join(reasons),
            "continue_monitoring": action == "partial_exit",
        }
    return {"action": "hold", "mirror_source": False, "reason": "no_exit_condition"}


def follower_attribution(
    *,
    source_entry: Decimal | None,
    source_exit: Decimal | None,
    follower_entry: Decimal | None,
    follower_exit: Decimal | None,
    fees_usd: Decimal | None,
    failed_cost_usd: Decimal | None,
    entry_delay_seconds: int | None,
    exit_delay_seconds: int | None,
) -> dict[str, Any]:
    source_pnl = None
    if source_entry is not None and source_exit is not None and source_entry > 0:
        source_pnl = (source_exit - source_entry) / source_entry
    follower_pnl = None
    if follower_entry is not None and follower_exit is not None and follower_entry > 0:
        follower_pnl = (follower_exit - follower_entry) / follower_entry
        if fees_usd is not None:
            follower_pnl = follower_pnl  # fees recorded separately; net needs notionals
    difference = None
    if source_pnl is not None and follower_pnl is not None:
        difference = follower_pnl - source_pnl
    slippage = None
    if source_entry is not None and follower_entry is not None and source_entry > 0:
        slippage = (follower_entry - source_entry) / source_entry
    return {
        "source_return": str(source_pnl) if source_pnl is not None else None,
        "follower_return": str(follower_pnl) if follower_pnl is not None else None,
        "copy_performance_difference": str(difference) if difference is not None else None,
        "slippage_difference": str(slippage) if slippage is not None else None,
        "fees_usd": str(fees_usd) if fees_usd is not None else None,
        "failed_execution_costs": str(failed_cost_usd) if failed_cost_usd is not None else None,
        "entry_delay_seconds": entry_delay_seconds,
        "exit_delay_seconds": exit_delay_seconds,
        "uses_source_returns_as_follower_pnl": False,
    }
