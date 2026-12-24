"""Reconcile the canonical ledger against receipts and observed chain balances."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.db.models.trading import Order, TransactionReceipt


async def reconcile_ledger(session: AsyncSession) -> dict[str, Any]:
    orders = (
        await session.scalars(select(Order).where(Order.mode == "live").order_by(Order.created_at))
    ).all()
    receipts = (await session.scalars(select(TransactionReceipt))).all()
    by_hash = {(row.chain_id, row.tx_hash): row for row in receipts}
    mismatches: list[dict[str, str]] = []
    for order in orders:
        if order.status == "filled" and not order.tx_hash:
            mismatches.append(
                {"order_id": str(order.id), "reason": "filled_order_missing_transaction_hash"}
            )
            continue
        if order.tx_hash:
            receipt = by_hash.get((order.chain_id, order.tx_hash))
            if receipt is None:
                mismatches.append(
                    {"order_id": str(order.id), "reason": "submitted_order_missing_receipt"}
                )
            elif order.status == "filled" and receipt.confirmation_status != "confirmed":
                mismatches.append(
                    {
                        "order_id": str(order.id),
                        "reason": "filled_order_receipt_not_confirmed",
                    }
                )
            elif receipt.confirmation_status == "confirmed" and order.status not in {
                "filled",
                "partial",
            }:
                mismatches.append(
                    {
                        "order_id": str(order.id),
                        "reason": "confirmed_receipt_order_not_filled",
                    }
                )
    return {
        "live_orders": len(orders),
        "receipts": len(receipts),
        "mismatches": mismatches,
        "balanced": not mismatches,
        "chain_balances_available": False,
        "note": (
            "Reconciliation compares live orders to persisted receipts. "
            "On-chain balances stay unavailable until a trading wallet is configured. "
            "Paper balances are never treated as live chain state."
        ),
    }
