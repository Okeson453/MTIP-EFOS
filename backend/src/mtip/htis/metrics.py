"""Deterministic wallet performance metrics from reconstructed lots."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from statistics import median
from typing import Any

from mtip.htis.lots import LedgerState


def _mean(values: list[Decimal]) -> Decimal | None:
    if not values:
        return None
    return sum(values, Decimal("0")) / Decimal(len(values))


def _std(values: list[Decimal]) -> Decimal | None:
    if len(values) < 2:
        return None
    avg = _mean(values)
    if avg is None:
        return None
    variance = sum((item - avg) ** 2 for item in values) / Decimal(len(values) - 1)
    return variance.sqrt()


def max_drawdown(equity: list[Decimal]) -> Decimal | None:
    if not equity:
        return None
    peak = equity[0]
    worst = Decimal("0")
    for value in equity:
        if value > peak:
            peak = value
        drawdown = peak - value
        if peak > 0:
            ratio = drawdown / peak
        elif drawdown > 0:
            # Equity never recovered above the zero start; treat the path as fully drawn down.
            ratio = Decimal("1")
        else:
            ratio = Decimal("0")
        if ratio > worst:
            worst = ratio
    return worst


def compute_metrics(
    state: LedgerState,
    *,
    unrealized_pnl_usd: Decimal | None,
    window_start: datetime | None = None,
) -> dict[str, Any]:
    closed = [
        trade for trade in state.closed if window_start is None or trade.closed_at >= window_start
    ]
    priced = [trade for trade in closed if trade.priced and trade.pnl_usd is not None]
    rois = [trade.roi for trade in priced if trade.roi is not None]
    wins = [trade.pnl_usd for trade in priced if trade.pnl_usd is not None and trade.pnl_usd > 0]
    losses = [trade.pnl_usd for trade in priced if trade.pnl_usd is not None and trade.pnl_usd < 0]
    realized = sum((trade.pnl_usd or Decimal("0") for trade in priced), Decimal("0"))
    if state.fees_usd:
        realized -= state.fees_usd
    win_rate = None
    if priced:
        win_rate = Decimal(len(wins)) / Decimal(len(priced))
    gross_profit = sum(wins, Decimal("0"))
    gross_loss = abs(sum(losses, Decimal("0")))
    profit_factor = None
    if gross_loss > 0:
        profit_factor = gross_profit / gross_loss
    equity = [Decimal("0")]
    running = Decimal("0")
    for trade in priced:
        running += trade.pnl_usd or Decimal("0")
        equity.append(running)
    hold_values = [trade.hold_seconds for trade in closed]
    early = [trade for trade in priced if trade.early_entry]
    early_wins = [trade for trade in early if trade.pnl_usd is not None and trade.pnl_usd > 0]
    early_accuracy = None
    if early:
        early_accuracy = Decimal(len(early_wins)) / Decimal(len(early))
    exit_efficiency = None
    if priced:
        # Without a verified post-entry price path, efficiency is realized capture vs cost.
        captures = []
        for trade in priced:
            if trade.cost_usd and trade.cost_usd != 0 and trade.proceeds_usd is not None:
                captures.append(trade.proceeds_usd / trade.cost_usd)
        exit_efficiency = _mean(captures)
    weekly: dict[str, Decimal] = {}
    for trade in priced:
        key = trade.closed_at.strftime("%G-%V")
        weekly[key] = weekly.get(key, Decimal("0")) + (trade.pnl_usd or Decimal("0"))
    consistency = None
    if len(weekly) >= 2:
        positive = sum(1 for value in weekly.values() if value >= 0)
        consistency = Decimal(positive) / Decimal(len(weekly))
    sharpe = None
    sortino = None
    if len(rois) >= 2:
        avg = _mean(rois)
        std = _std(rois)
        if avg is not None and std is not None and std > 0:
            sharpe = avg / std
        downside = [item for item in rois if item < 0]
        down_std = _std(downside) if len(downside) >= 2 else None
        if avg is not None and down_std is not None and down_std > 0:
            sortino = avg / down_std
    includes_unrealized_only = (not priced) and unrealized_pnl_usd is not None
    profitable = bool(priced) and realized > 0 and not includes_unrealized_only
    return {
        "win_rate": win_rate,
        "average_roi": _mean(rois),
        "median_roi": Decimal(str(median(rois))) if rois else None,
        "realized_pnl_usd": realized if priced else None,
        "average_winning_trade_usd": _mean(wins),
        "average_losing_trade_usd": _mean(losses),
        "profit_factor": profit_factor,
        "max_drawdown": max_drawdown(equity) if priced else None,
        "sharpe_ratio": sharpe,
        "sortino_ratio": sortino,
        "median_hold_seconds": Decimal(str(median(hold_values))) if hold_values else None,
        "early_entry_accuracy": early_accuracy,
        "exit_efficiency": exit_efficiency,
        "consistency_score": consistency,
        "unrealized_pnl_usd": unrealized_pnl_usd,
        "trade_count": len(closed),
        "priced_trade_count": len(priced),
        "includes_unrealized_only": includes_unrealized_only,
        "profitable": profitable,
        "fees_usd": state.fees_usd,
        "failed_transactions": state.failed_transactions,
        "inventory_gaps": state.inventory_gaps,
        "unpriced_events": state.unpriced_events,
    }
