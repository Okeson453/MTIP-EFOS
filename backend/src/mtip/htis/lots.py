"""FIFO lot accounting. Missing prices stay unpriced; inventory is never invented."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any


@dataclass
class Lot:
    mint: str
    quantity: Decimal
    cost_usd: Decimal | None
    opened_at: datetime
    tx_hash: str
    slot: int | None = None


@dataclass
class ClosedTrade:
    mint: str
    quantity: Decimal
    cost_usd: Decimal | None
    proceeds_usd: Decimal | None
    pnl_usd: Decimal | None
    roi: Decimal | None
    opened_at: datetime
    closed_at: datetime
    hold_seconds: Decimal
    priced: bool
    entry_tx: str
    exit_tx: str
    early_entry: bool = False
    launch_at: datetime | None = None


@dataclass
class LedgerState:
    lots: dict[str, list[Lot]] = field(default_factory=dict)
    closed: list[ClosedTrade] = field(default_factory=list)
    inventory_gaps: int = 0
    unpriced_events: int = 0
    failed_transactions: int = 0
    fees_usd: Decimal = Decimal("0")


def apply_fee(state: LedgerState, fee_usd: Decimal | None) -> None:
    if fee_usd is None:
        state.unpriced_events += 1
        return
    state.fees_usd += fee_usd


def open_lot(
    state: LedgerState,
    *,
    mint: str,
    quantity: Decimal,
    cost_usd: Decimal | None,
    opened_at: datetime,
    tx_hash: str,
    slot: int | None = None,
) -> None:
    if quantity <= 0:
        return
    if cost_usd is None:
        state.unpriced_events += 1
    state.lots.setdefault(mint, []).append(
        Lot(
            mint=mint,
            quantity=quantity,
            cost_usd=cost_usd,
            opened_at=opened_at,
            tx_hash=tx_hash,
            slot=slot,
        )
    )


def close_lots(
    state: LedgerState,
    *,
    mint: str,
    quantity: Decimal,
    proceeds_usd: Decimal | None,
    closed_at: datetime,
    tx_hash: str,
    early_entry_window_seconds: int = 300,
    launch_at: datetime | None = None,
) -> None:
    remaining = quantity
    book = state.lots.setdefault(mint, [])
    if proceeds_usd is None:
        state.unpriced_events += 1
    while remaining > 0 and book:
        lot = book[0]
        take = lot.quantity if lot.quantity <= remaining else remaining
        cost = None
        proceeds = None
        if lot.cost_usd is not None and lot.quantity > 0:
            cost = (lot.cost_usd * take) / lot.quantity
        if proceeds_usd is not None and quantity > 0:
            proceeds = (proceeds_usd * take) / quantity
        pnl = None
        roi = None
        priced = cost is not None and proceeds is not None
        if priced and cost is not None and proceeds is not None:
            pnl = proceeds - cost
            if cost != 0:
                roi = pnl / cost
        hold = Decimal(str((closed_at - lot.opened_at).total_seconds()))
        early = False
        if launch_at is not None:
            early = (lot.opened_at - launch_at).total_seconds() <= early_entry_window_seconds
        state.closed.append(
            ClosedTrade(
                mint=mint,
                quantity=take,
                cost_usd=cost,
                proceeds_usd=proceeds,
                pnl_usd=pnl,
                roi=roi,
                opened_at=lot.opened_at,
                closed_at=closed_at,
                hold_seconds=hold,
                priced=priced,
                entry_tx=lot.tx_hash,
                exit_tx=tx_hash,
                early_entry=early,
                launch_at=launch_at,
            )
        )
        lot.quantity -= take
        if lot.cost_usd is not None and cost is not None:
            lot.cost_usd -= cost
        remaining -= take
        if lot.quantity <= 0:
            book.pop(0)
    if remaining > 0:
        # Sell exceeds reconstructed inventory: prior history is missing.
        state.inventory_gaps += 1
        state.unpriced_events += 1


def mark_unrealized(
    state: LedgerState,
    marks: dict[str, Decimal | None],
) -> tuple[Decimal | None, int]:
    total = Decimal("0")
    missing = 0
    observed = False
    for mint, lots in state.lots.items():
        mark = marks.get(mint)
        for lot in lots:
            if lot.quantity <= 0:
                continue
            if lot.cost_usd is None or mark is None:
                missing += 1
                continue
            total += (lot.quantity * mark) - lot.cost_usd
            observed = True
    if not observed:
        return None, missing
    return total, missing


def closed_trade_payload(trade: ClosedTrade) -> dict[str, Any]:
    return {
        "mint": trade.mint,
        "quantity": str(trade.quantity),
        "cost_usd": str(trade.cost_usd) if trade.cost_usd is not None else None,
        "proceeds_usd": str(trade.proceeds_usd) if trade.proceeds_usd is not None else None,
        "pnl_usd": str(trade.pnl_usd) if trade.pnl_usd is not None else None,
        "roi": str(trade.roi) if trade.roi is not None else None,
        "opened_at": trade.opened_at.isoformat(),
        "closed_at": trade.closed_at.isoformat(),
        "hold_seconds": str(trade.hold_seconds),
        "priced": trade.priced,
        "early_entry": trade.early_entry,
    }
