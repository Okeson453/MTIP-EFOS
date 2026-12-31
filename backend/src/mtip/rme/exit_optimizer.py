"""ExitOptimizer decisions from observed prices, liquidity, and whale events."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

PARTIAL_TAKE_PCT = Decimal("0.20")
PARTIAL_FRACTION = Decimal("0.50")
LIQUIDITY_EXIT_PCT = Decimal("-0.25")


def optimize_exit(
    *,
    entry_price_usd: Decimal | None,
    current_price_usd: Decimal | None,
    quantity: Decimal | None,
    liquidity_change: Decimal | None,
    whale_distribution: bool | None,
    already_partial: bool,
    trailing_triggered: bool,
    stop_triggered: bool,
) -> dict[str, Any]:
    reasons: list[str] = []
    if entry_price_usd is None or current_price_usd is None or quantity is None:
        return {
            "action": "hold",
            "quantity": None,
            "reasons": ["exit_inputs_unverified"],
            "partial": False,
        }
    if stop_triggered:
        reasons.append("stop_loss_triggered")
    if trailing_triggered:
        reasons.append("trailing_exit_triggered")
    if liquidity_change is not None and liquidity_change <= LIQUIDITY_EXIT_PCT:
        reasons.append("liquidity_deterioration")
    if whale_distribution is True:
        reasons.append("whale_distribution")
    gain = (current_price_usd - entry_price_usd) / entry_price_usd if entry_price_usd > 0 else None
    partial = bool(
        not already_partial and gain is not None and gain >= PARTIAL_TAKE_PCT and not reasons
    )
    if partial:
        reasons.append("partial_profit_take")
        exit_qty = (quantity * PARTIAL_FRACTION).quantize(Decimal("0.000000000000000001"))
        return {
            "action": "partial_exit",
            "quantity": exit_qty,
            "reasons": reasons,
            "partial": True,
            "gain": str(gain) if gain is not None else None,
        }
    if reasons:
        return {
            "action": "full_exit",
            "quantity": quantity,
            "reasons": reasons,
            "partial": False,
            "gain": str(gain) if gain is not None else None,
        }
    return {
        "action": "hold",
        "quantity": None,
        "reasons": ["no_exit_condition"],
        "partial": False,
        "gain": str(gain) if gain is not None else None,
        "whale_distribution": whale_distribution,
    }
