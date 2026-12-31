"""Portfolio accounting, daily return, compounding, and allocation rules."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

MODEL_VERSION = "phase9.capital.v1"
NON_TRADING_CASHFLOWS = frozenset({"deposit", "withdrawal", "transfer", "airdrop"})
DEFAULT_OBJECTIVE_PCT = Decimal("2.50")


def _dec(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def classify_cashflow(kind: str | None) -> dict[str, Any]:
    normalized = (kind or "").strip().lower()
    if normalized in NON_TRADING_CASHFLOWS:
        return {
            "kind": normalized,
            "trading_profit": False,
            "affects_capital": True,
        }
    if normalized in {"trade", "fee", "slippage"}:
        return {
            "kind": normalized,
            "trading_profit": normalized == "trade",
            "affects_capital": True,
        }
    return {
        "kind": normalized or "unverified",
        "trading_profit": False,
        "affects_capital": False,
        "reason": "cashflow_kind_unverified",
    }


def utc_day_start(now: datetime) -> datetime:
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def period_starts(now: datetime) -> dict[str, datetime]:
    day = utc_day_start(now)
    week = day - timedelta(days=day.weekday())
    month = day.replace(day=1)
    return {"daily": day, "weekly": week, "monthly": month}


def accounting_books(
    *,
    starting_capital_usd: Decimal | None,
    cash_usd: Decimal | None,
    equity_usd: Decimal | None,
    realized_pnl_usd: Decimal | None,
    unrealized_pnl_usd: Decimal | None,
    fees_usd: Decimal | None,
    reserved_usd: Decimal,
    deployed_usd: Decimal,
    protected_reserve_usd: Decimal,
    cashflow_net_usd: Decimal,
    failed_cost_usd: Decimal | None,
) -> dict[str, Any]:
    if starting_capital_usd is None or starting_capital_usd <= 0:
        return {
            "available": False,
            "reason": "starting_capital_unconfigured",
            "model_version": MODEL_VERSION,
        }
    current_equity = equity_usd
    if current_equity is None and cash_usd is not None and unrealized_pnl_usd is not None:
        current_equity = cash_usd + deployed_usd
    available = None
    if cash_usd is not None:
        available = cash_usd - reserved_usd - protected_reserve_usd
        if available < 0:
            available = Decimal("0")
    gross = None
    if realized_pnl_usd is not None and fees_usd is not None:
        gross = realized_pnl_usd + fees_usd
    return {
        "available": True,
        "starting_capital_usd": str(starting_capital_usd),
        "cash_usd": str(cash_usd) if cash_usd is not None else None,
        "current_equity_usd": str(current_equity) if current_equity is not None else None,
        "available_trading_capital_usd": str(available) if available is not None else None,
        "reserved_capital_usd": str(reserved_usd),
        "deployed_capital_usd": str(deployed_usd),
        "realized_net_pnl_usd": str(realized_pnl_usd) if realized_pnl_usd is not None else None,
        "unrealized_pnl_usd": str(unrealized_pnl_usd) if unrealized_pnl_usd is not None else None,
        "gross_trading_pnl_usd": str(gross) if gross is not None else None,
        "trading_fees_usd": str(fees_usd) if fees_usd is not None else None,
        "failed_transaction_costs_usd": (
            str(failed_cost_usd) if failed_cost_usd is not None else None
        ),
        "cashflow_net_usd": str(cashflow_net_usd),
        "protected_reserve_usd": str(protected_reserve_usd),
        "deposits_counted_as_profit": False,
        "unrealized_counted_as_realized": False,
        "model_version": MODEL_VERSION,
    }


def daily_return(
    *,
    starting_of_day_equity_usd: Decimal | None,
    current_equity_usd: Decimal | None,
    realized_pnl_usd: Decimal | None,
    unrealized_pnl_usd: Decimal | None,
) -> dict[str, Any]:
    if starting_of_day_equity_usd is None or starting_of_day_equity_usd <= 0:
        return {
            "daily_net_return_pct": None,
            "reason": "starting_of_day_equity_unavailable",
            "realized_and_unrealized_separated": True,
        }
    if current_equity_usd is None:
        return {
            "daily_net_return_pct": None,
            "reason": "current_equity_unavailable",
            "realized_and_unrealized_separated": True,
        }
    change = current_equity_usd - starting_of_day_equity_usd
    pct = (change / starting_of_day_equity_usd).quantize(Decimal("0.00000001"))
    if pct == 0:
        pct = Decimal("0")
    realized_pct = None
    if realized_pnl_usd is not None:
        realized_pct = (realized_pnl_usd / starting_of_day_equity_usd).quantize(
            Decimal("0.00000001")
        )
        if realized_pct == 0:
            realized_pct = Decimal("0")
    return {
        "starting_of_day_equity_usd": str(starting_of_day_equity_usd),
        "current_equity_usd": str(current_equity_usd),
        "daily_net_return_pct": str(pct),
        "daily_realized_return_pct": str(realized_pct) if realized_pct is not None else None,
        "daily_realized_pnl_usd": str(realized_pnl_usd) if realized_pnl_usd is not None else None,
        "daily_unrealized_pnl_usd": (
            str(unrealized_pnl_usd) if unrealized_pnl_usd is not None else None
        ),
        "timezone": "UTC",
        "cutoff": "utc_midnight",
        "realized_and_unrealized_separated": True,
        "unrealized_counted_as_realized": False,
    }


def objective_progress(
    *,
    realized_return_pct: Decimal | None,
    unrealized_return_pct: Decimal | None,
    objective_pct: Decimal = DEFAULT_OBJECTIVE_PCT,
) -> dict[str, Any]:
    reached = realized_return_pct is not None and realized_return_pct >= objective_pct
    return {
        "objective_pct": str(objective_pct),
        "objective_is_aspiration": True,
        "guaranteed": False,
        "force_trades": False,
        "increase_risk_if_unmet": False,
        "stop_evaluating_if_exceeded": False,
        "realized_return_pct": (
            str(realized_return_pct) if realized_return_pct is not None else None
        ),
        "unrealized_return_pct": (
            str(unrealized_return_pct) if unrealized_return_pct is not None else None
        ),
        "objective_reached_on_realized": reached,
        "progress_uses_unrealized_as_realized": False,
    }


def compound_realized(
    *,
    starting_capital_usd: Decimal | None,
    realized_net_pnl_usd: Decimal | None,
    cashflow_net_usd: Decimal,
    unrealized_pnl_usd: Decimal | None,
    reinvestment_fraction: Decimal,
    compounding_enabled: bool,
    unresolved_positions: int,
    unresolved_reservations: int,
    protected_reserve_usd: Decimal,
) -> dict[str, Any]:
    del unrealized_pnl_usd
    if starting_capital_usd is None:
        return {"compounded_capital_usd": None, "reason": "starting_capital_unconfigured"}
    if realized_net_pnl_usd is None:
        return {"compounded_capital_usd": None, "reason": "realized_pnl_unverified"}
    if unresolved_positions or unresolved_reservations:
        return {
            "compounded_capital_usd": str(starting_capital_usd + cashflow_net_usd),
            "reason": "unresolved_exposure_blocks_release",
            "compounded": False,
            "used_unrealized": False,
        }
    reinvested = Decimal("0")
    if compounding_enabled and realized_net_pnl_usd > 0:
        reinvested = (realized_net_pnl_usd * reinvestment_fraction).quantize(Decimal("0.00000001"))
    elif realized_net_pnl_usd < 0:
        reinvested = realized_net_pnl_usd
    compounded = (starting_capital_usd + cashflow_net_usd + reinvested).quantize(
        Decimal("0.00000001")
    )
    deployable = compounded - protected_reserve_usd
    return {
        "compounded_capital_usd": str(compounded),
        "reinvested_realized_usd": str(reinvested),
        "deployable_after_reserve_usd": str(deployable),
        "compounded": compounding_enabled and realized_net_pnl_usd > 0,
        "used_unrealized": False,
        "reason": None,
    }


def allocation_recommendation(
    *,
    available_usd: Decimal | None,
    reserved_usd: Decimal,
    requested_usd: Decimal | None,
    liquidity_usd: Decimal | None,
    open_positions: int,
    max_positions: int,
    token_exposure_usd: Decimal,
    max_token_exposure_usd: Decimal,
    portfolio_exposure_usd: Decimal,
    max_portfolio_exposure_usd: Decimal,
    protected_reserve_usd: Decimal,
    drawdown_pct: Decimal | None,
    max_drawdown_pct: Decimal,
    opportunity_score: Decimal | None,
    strategy_validated: bool,
    exit_capacity_usd: Decimal | None,
) -> dict[str, Any]:
    reasons: list[str] = []
    if available_usd is None:
        reasons.append("available_balance_unverified")
    if requested_usd is None:
        reasons.append("requested_size_unverified")
    if liquidity_usd is None or liquidity_usd <= 0:
        reasons.append("executable_liquidity_unverified")
    if exit_capacity_usd is None:
        reasons.append("executable_exit_capacity_unverified")
    if not strategy_validated:
        reasons.append("strategy_unvalidated")
    if open_positions >= max_positions:
        reasons.append("concurrent_position_limit")
    if drawdown_pct is not None and drawdown_pct >= max_drawdown_pct:
        reasons.append("drawdown_constraint")
    if reasons:
        return {
            "allocated_usd": None,
            "eligible": False,
            "reasons": reasons,
            "authorizes_trade": False,
            "evidence": {
                "opportunity_score": (
                    str(opportunity_score) if opportunity_score is not None else None
                ),
                "strategy_validated": strategy_validated,
            },
        }
    assert available_usd is not None and requested_usd is not None and liquidity_usd is not None
    free = available_usd - reserved_usd - protected_reserve_usd
    size = min(requested_usd, free, liquidity_usd * Decimal("0.02"))
    if exit_capacity_usd is not None:
        size = min(size, exit_capacity_usd)
    if token_exposure_usd + size > max_token_exposure_usd:
        size = max(max_token_exposure_usd - token_exposure_usd, Decimal("0"))
    if portfolio_exposure_usd + size > max_portfolio_exposure_usd:
        size = max(max_portfolio_exposure_usd - portfolio_exposure_usd, Decimal("0"))
    if size <= 0 or size > free:
        return {
            "allocated_usd": None,
            "eligible": False,
            "reasons": ["no_free_capital_or_exposure_limit"],
            "authorizes_trade": False,
        }
    return {
        "allocated_usd": str(size.quantize(Decimal("0.00000001"))),
        "eligible": True,
        "reasons": [],
        "authorizes_trade": False,
        "reserved_usd": str(reserved_usd),
        "free_usd": str(free),
        "evidence": {
            "opportunity_score": str(opportunity_score) if opportunity_score is not None else None,
            "strategy_validated": strategy_validated,
            "liquidity_usd": str(liquidity_usd),
            "exit_capacity_usd": str(exit_capacity_usd) if exit_capacity_usd is not None else None,
        },
    }


def reservation_fits(
    *,
    available_usd: Decimal | None,
    reserved_usd: Decimal,
    requested_usd: Decimal,
    protected_reserve_usd: Decimal,
) -> dict[str, Any]:
    if available_usd is None:
        return {"allowed": False, "reason": "available_balance_unverified"}
    remaining = available_usd - reserved_usd - protected_reserve_usd
    if requested_usd <= 0:
        return {"allowed": False, "reason": "requested_size_invalid"}
    if requested_usd > remaining:
        return {
            "allowed": False,
            "reason": "insufficient_unreserved_capital",
            "remaining_usd": str(remaining),
        }
    return {"allowed": True, "remaining_after_usd": str(remaining - requested_usd)}


def limit_deviation(
    *,
    name: str,
    observed: Decimal | None,
    limit: Decimal,
) -> dict[str, Any] | None:
    if observed is None:
        return None
    if observed > limit:
        return {
            "limit": name,
            "observed": str(observed),
            "configured": str(limit),
            "breached": True,
        }
    return None


def mae_payloads(snapshot: dict[str, Any], performance: dict[str, Any]) -> dict[str, Any]:
    return {
        "scout": {
            "available_capital_usd": snapshot.get("available_trading_capital_usd"),
            "eligible_for_new_opportunities": snapshot.get("available") is True,
        },
        "filter": {
            "reserved_capital_usd": snapshot.get("reserved_capital_usd"),
            "protected_reserve_usd": snapshot.get("protected_reserve_usd"),
        },
        "analyst": {
            "realized_net_pnl_usd": snapshot.get("realized_net_pnl_usd"),
            "unrealized_pnl_usd": snapshot.get("unrealized_pnl_usd"),
            "daily_net_return_pct": performance.get("daily_net_return_pct"),
        },
        "risk": {
            "independent_authorization": True,
            "authorizes_trade": False,
        },
        "executor": {
            "uses_confirmed_reservations": True,
            "authorizes_trade": False,
        },
        "logger": {
            "model_version": MODEL_VERSION,
            "records_compounding": True,
        },
        "authorizes_trade": False,
    }
