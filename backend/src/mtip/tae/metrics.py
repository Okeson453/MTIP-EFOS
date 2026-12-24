"""Deterministic TAE metrics. Empty or incomplete samples stay unlabeled."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from mtip.tae.types import MIN_CLOSED_TRADES, TAE_NOTE


@dataclass(frozen=True, slots=True)
class ClosedLot:
    token_id: UUID
    quantity: Decimal
    entry_price_usd: Decimal
    exit_price_usd: Decimal
    fees_usd: Decimal
    opened_at: datetime
    closed_at: datetime
    strategy_id: UUID | None = None
    wallet_id: UUID | None = None
    chain_id: UUID | None = None
    expected_slippage_bps: Decimal | None = None
    realized_slippage_bps: Decimal | None = None

    @property
    def pnl_usd(self) -> Decimal:
        gross = (self.exit_price_usd - self.entry_price_usd) * self.quantity
        return (gross - self.fees_usd).quantize(Decimal("0.00000001"))

    @property
    def duration_seconds(self) -> Decimal:
        delta = self.closed_at - self.opened_at
        return Decimal(str(max(delta.total_seconds(), 0)))


def unavailable(state: str, *, reason: str) -> dict[str, Any]:
    return {
        "value": None,
        "available": False,
        "state": state,
        "reason": reason,
    }


def available(value: Decimal | int | str, *, state: str = "available") -> dict[str, Any]:
    rendered = str(value) if not isinstance(value, str) else value
    return {
        "value": rendered,
        "available": True,
        "state": state,
        "reason": None,
    }


def metric_value(metric: dict[str, Any]) -> Decimal | None:
    if not metric.get("available") or metric.get("value") is None:
        return None
    return Decimal(str(metric["value"]))


def window_pnl(lots: list[ClosedLot], *, since: datetime | None) -> dict[str, Any]:
    selected = [lot for lot in lots if since is None or lot.closed_at >= since]
    if not selected:
        return unavailable("insufficient_sample", reason="no closed trades in this window")
    total = sum((lot.pnl_usd for lot in selected), Decimal("0"))
    return available(total)


def performance_from_lots(
    lots: list[ClosedLot],
    *,
    capital: Decimal | None,
    book: str,
) -> dict[str, Any]:
    if not lots:
        empty = unavailable("insufficient_sample", reason="no closed trades with verified fills")
        return {
            "closed_trades": 0,
            "win_rate": empty,
            "profit_factor": empty,
            "max_drawdown": empty,
            "average_trade_duration_seconds": empty,
            "sample_state": "insufficient_sample",
            "min_closed_trades": MIN_CLOSED_TRADES,
        }
    pnls = [lot.pnl_usd for lot in lots]
    wins = [item for item in pnls if item > 0]
    losses = [item for item in pnls if item < 0]
    win_rate = (Decimal(len(wins)) / Decimal(len(pnls))).quantize(Decimal("0.000001"))
    gross_win = sum(wins, Decimal("0"))
    gross_loss = abs(sum(losses, Decimal("0")))
    profit_factor = (
        available((gross_win / gross_loss).quantize(Decimal("0.000001")))
        if gross_loss > 0
        else unavailable(
            "insufficient_sample",
            reason="profit factor needs at least one losing trade",
        )
    )
    duration = (
        sum((lot.duration_seconds for lot in lots), Decimal("0")) / Decimal(len(lots))
    ).quantize(Decimal("0.001"))
    drawdown = _max_drawdown(pnls, capital)
    sample_state = "sampled" if len(lots) >= MIN_CLOSED_TRADES else "insufficient_sample"
    return {
        "closed_trades": len(lots),
        "win_rate": available(win_rate),
        "profit_factor": profit_factor,
        "max_drawdown": drawdown,
        "average_trade_duration_seconds": available(duration),
        "sample_state": sample_state,
        "min_closed_trades": MIN_CLOSED_TRADES,
        "book": book,
        "note": TAE_NOTE,
    }


def costs_from_lots(lots: list[ClosedLot], extra_fees: list[Decimal]) -> dict[str, Any]:
    fees = [lot.fees_usd for lot in lots] + extra_fees
    if not fees:
        return {
            "transaction_costs_usd": unavailable(
                "unavailable", reason="no verified fee observations"
            ),
            "expected_slippage_bps": unavailable(
                "unavailable", reason="no verified expected slippage"
            ),
            "realized_slippage_bps": unavailable(
                "unavailable", reason="no verified realized slippage"
            ),
        }
    expected = [lot.expected_slippage_bps for lot in lots if lot.expected_slippage_bps is not None]
    realized = [lot.realized_slippage_bps for lot in lots if lot.realized_slippage_bps is not None]
    return {
        "transaction_costs_usd": available(sum(fees, Decimal("0"))),
        "expected_slippage_bps": (
            available(
                (sum(expected, Decimal("0")) / Decimal(len(expected))).quantize(Decimal("0.0001"))
            )
            if expected
            else unavailable("unavailable", reason="no verified expected slippage")
        ),
        "realized_slippage_bps": (
            available(
                (sum(realized, Decimal("0")) / Decimal(len(realized))).quantize(Decimal("0.0001"))
            )
            if realized
            else unavailable("unavailable", reason="no verified realized slippage")
        ),
    }


def match_fifo(fills: list[dict[str, Any]]) -> tuple[list[ClosedLot], int]:
    """Match buys and sells FIFO. Incomplete lots are skipped, never invented."""
    inventory: dict[UUID, list[dict[str, Any]]] = {}
    closed: list[ClosedLot] = []
    skipped = 0
    ordered = sorted(
        fills,
        key=lambda item: (
            item["executed_at"],
            0 if item.get("side") == "buy" else 1,
            str(item.get("id") or ""),
        ),
    )
    for fill in ordered:
        token_id = fill["token_id"]
        quantity = fill.get("quantity")
        price = fill.get("price_usd")
        executed_at = fill.get("executed_at")
        fees = fill.get("fees_usd")
        if quantity is None or price is None or executed_at is None or fees is None:
            skipped += 1
            continue
        qty = Decimal(quantity)
        px = Decimal(price)
        fee = Decimal(fees)
        if qty <= 0 or px <= 0 or fee < 0:
            skipped += 1
            continue
        if fill["side"] == "buy":
            inventory.setdefault(token_id, []).append(
                {
                    "quantity": qty,
                    "price_usd": px,
                    "fees_usd": fee,
                    "opened_at": executed_at,
                    "strategy_id": fill.get("strategy_id"),
                    "wallet_id": fill.get("wallet_id"),
                    "chain_id": fill.get("chain_id"),
                    "expected_slippage_bps": fill.get("expected_slippage_bps"),
                    "realized_slippage_bps": fill.get("realized_slippage_bps"),
                }
            )
            continue
        remaining = qty
        sell_fees = fee
        lots = inventory.setdefault(token_id, [])
        while remaining > 0 and lots:
            lot = lots[0]
            take = min(remaining, lot["quantity"])
            buy_fee_share = Decimal("0")
            if lot["quantity"] > 0:
                buy_fee_share = lot["fees_usd"] * take / lot["quantity"]
            sell_fee_share = sell_fees * take / qty if qty > 0 else Decimal("0")
            fee_share = buy_fee_share + sell_fee_share
            closed.append(
                ClosedLot(
                    token_id=token_id,
                    quantity=take,
                    entry_price_usd=lot["price_usd"],
                    exit_price_usd=px,
                    fees_usd=fee_share.quantize(Decimal("0.00000001")),
                    opened_at=lot["opened_at"],
                    closed_at=executed_at,
                    strategy_id=lot.get("strategy_id") or fill.get("strategy_id"),
                    wallet_id=lot.get("wallet_id") or fill.get("wallet_id"),
                    chain_id=lot.get("chain_id") or fill.get("chain_id"),
                    expected_slippage_bps=fill.get("expected_slippage_bps")
                    or lot.get("expected_slippage_bps"),
                    realized_slippage_bps=fill.get("realized_slippage_bps")
                    or lot.get("realized_slippage_bps"),
                )
            )
            lot["quantity"] -= take
            lot["fees_usd"] -= buy_fee_share
            remaining -= take
            if lot["quantity"] <= 0:
                lots.pop(0)
        if remaining > 0:
            skipped += 1
    return closed, skipped


def period_starts(now: datetime) -> dict[str, datetime]:
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week = day - timedelta(days=day.weekday())
    month = day.replace(day=1)
    return {"daily": day, "weekly": week, "monthly": month}


def _max_drawdown(pnls: list[Decimal], capital: Decimal | None) -> dict[str, Any]:
    if capital is None or capital <= 0:
        return unavailable("unconfigured", reason="drawdown needs configured capital")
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
    return available(max_dd.quantize(Decimal("0.000001")))
