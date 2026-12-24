"""Simulated performance metrics. Missing samples stay unlabeled as profit."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from mtip.hre.types import RESULT_SIMULATED, SIMULATED_NOTE
from mtip.mse.types import MIN_OOS_SAMPLE, MIN_SAMPLE_SIZE


def summarize_trades(trades: list[dict[str, Any]], *, capital: Decimal) -> dict[str, Any]:
    closed = [item for item in trades if item.get("status") == "closed"]
    failed = [item for item in trades if item.get("status") == "failed"]
    pnls = [Decimal(str(item["pnl_usd"])) for item in closed if item.get("pnl_usd") is not None]
    wins = [item for item in pnls if item > 0]
    losses = [item for item in pnls if item < 0]
    total = sum(pnls, Decimal("0")) if pnls else None
    win_rate = None
    if pnls:
        win_rate = (Decimal(len(wins)) / Decimal(len(pnls))).quantize(Decimal("0.000001"))
    profit_factor = None
    gross_win = sum(wins, Decimal("0"))
    gross_loss = abs(sum(losses, Decimal("0")))
    if gross_loss > 0:
        profit_factor = (gross_win / gross_loss).quantize(Decimal("0.000001"))
    equity = capital
    peak = capital
    max_dd = Decimal("0")
    for pnl in pnls:
        equity += pnl
        if equity > peak:
            peak = equity
        if peak > 0:
            drawdown = (peak - equity) / peak
            if drawdown > max_dd:
                max_dd = drawdown
    sample_state = "insufficient_sample"
    if len(closed) >= MIN_SAMPLE_SIZE:
        sample_state = "sampled"
    return {
        "result_label": RESULT_SIMULATED,
        "live_realized_pnl": False,
        "closed_trades": len(closed),
        "failed_trades": len(failed),
        "simulated_pnl_usd": str(total) if total is not None else None,
        "win_rate": str(win_rate) if win_rate is not None else None,
        "profit_factor": str(profit_factor) if profit_factor is not None else None,
        "max_drawdown": str(max_dd) if pnls else None,
        "sample_state": sample_state,
        "min_sample_size": MIN_SAMPLE_SIZE,
        "min_oos_sample": MIN_OOS_SAMPLE,
        "note": SIMULATED_NOTE,
        "pnl_available": total is not None,
    }
