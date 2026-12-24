"""Read-only ledger surfaces. Transaction rows appear after Phase 2 ingestion."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import Principal, db_session, require_principal
from mtip.db.models.audit import AuditEvent, Notification
from mtip.db.models.chains import Chain
from mtip.db.models.trading import Order, Position
from mtip.db.models.wallets import Transaction, Wallet, WalletPerformance
from mtip.security.rbac import Permission

router = APIRouter(prefix="/api/v1", tags=["ledger"])


@router.get("/wallets")
async def list_wallets(
    session: AsyncSession = Depends(db_session),
    limit: int = 50,
) -> dict[str, Any]:
    limit = max(1, min(limit, 200))
    count = await session.scalar(select(func.count()).select_from(Wallet))
    rows = (
        await session.execute(
            select(Wallet, Chain.slug)
            .join(Chain, Chain.id == Wallet.chain_id)
            .order_by(Wallet.last_reconstructed_at.desc().nulls_last(), Wallet.last_seen_at.desc())
            .limit(limit)
        )
    ).all()
    latest: dict[UUID, WalletPerformance] = {}
    wallet_ids = [wallet.id for wallet, _slug in rows]
    if wallet_ids:
        performance_rows = (
            await session.scalars(
                select(WalletPerformance)
                .where(
                    WalletPerformance.wallet_id.in_(wallet_ids),
                    WalletPerformance.window == "90d",
                )
                .order_by(WalletPerformance.as_of.desc())
            )
        ).all()
        for performance_row in performance_rows:
            latest.setdefault(performance_row.wallet_id, performance_row)
    wallets = []
    for wallet, slug in rows:
        performance = latest.get(wallet.id)
        wallets.append(
            {
                "id": str(wallet.id),
                "chain": slug,
                "address": wallet.address,
                "label": wallet.label,
                "source": wallet.source,
                "tags": wallet.tags or [],
                "is_monitored": wallet.is_monitored,
                "reconstruction_status": wallet.reconstruction_status,
                "data_complete": wallet.data_complete,
                "classifications": wallet.classifications or [],
                "realized_pnl_usd": (
                    str(performance.realized_pnl_usd)
                    if performance is not None and performance.realized_pnl_usd is not None
                    else None
                ),
                "profitable": bool(
                    performance is not None
                    and performance.profitable
                    and not performance.includes_unrealized_only
                    and performance.data_complete
                ),
            }
        )
    return {
        "wallets": wallets,
        "count": int(count or 0),
        "empty_reason": None if wallets else "No wallets have been discovered or registered yet.",
    }


@router.get("/positions")
async def list_positions(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    count = await session.scalar(select(func.count()).select_from(Position))
    return {
        "positions": [],
        "count": int(count or 0),
        "empty_reason": "No positions are recorded. Execution begins in later phases.",
    }


@router.get("/orders")
async def list_orders(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    count = await session.scalar(select(func.count()).select_from(Order))
    return {
        "orders": [],
        "count": int(count or 0),
        "empty_reason": "No orders are recorded.",
    }


@router.get("/transactions")
async def list_transactions(
    session: AsyncSession = Depends(db_session),
    limit: int = 50,
) -> dict[str, Any]:
    limit = max(1, min(limit, 200))
    count = await session.scalar(select(func.count()).select_from(Transaction))
    rows = (
        await session.execute(
            select(Transaction, Chain.slug)
            .join(Chain, Chain.id == Transaction.chain_id)
            .order_by(Transaction.block_time.desc())
            .limit(limit)
        )
    ).all()
    transactions = [
        {
            "id": str(tx.id),
            "chain": slug,
            "tx_hash": tx.tx_hash,
            "block_number": tx.block_number,
            "block_time": tx.block_time.isoformat(),
            "status": tx.status,
            "fee_native": str(tx.fee_native) if tx.fee_native is not None else None,
        }
        for tx, slug in rows
    ]
    return {
        "transactions": transactions,
        "count": int(count or 0),
        "empty_reason": None
        if transactions
        else "No canonical transactions have been ingested yet.",
    }


@router.get("/portfolio")
async def portfolio(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    position_count = await session.scalar(select(func.count()).select_from(Position))
    return {
        "mode": "paper",
        "positions": int(position_count or 0),
        "balances": [],
        "pnl": None,
        "pnl_available": False,
        "empty_reason": (
            "Portfolio accounting is not available until deterministic PnL services "
            "are implemented. No placeholder PnL is reported."
        ),
    }


@router.get("/audit/events")
async def audit_events(
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
    limit: int = 50,
) -> dict[str, Any]:
    principal.require(Permission.AUDIT_READ)
    limit = max(1, min(limit, 200))
    rows = (
        await session.scalars(
            select(AuditEvent).order_by(AuditEvent.occurred_at.desc()).limit(limit)
        )
    ).all()
    return {
        "events": [
            {
                "id": str(event.id),
                "occurred_at": event.occurred_at.isoformat(),
                "actor": event.actor,
                "action": event.action,
                "resource_type": event.resource_type,
                "resource_id": event.resource_id,
                "event_hash": event.event_hash,
                "prev_hash": event.prev_hash,
            }
            for event in rows
        ]
    }


@router.get("/notifications")
async def notifications(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    count = await session.scalar(select(func.count()).select_from(Notification))
    return {
        "notifications": [],
        "count": int(count or 0),
        "empty_reason": "Alert channels are implemented in Phase 12.",
    }


@router.get("/agents/status")
async def agent_status() -> dict[str, Any]:
    return {
        "agents": [
            {"name": name, "status": "not_started", "phase": 7}
            for name in ("scout", "filter", "analyst", "risk", "executor", "logger")
        ],
        "handoff": ["scout", "filter", "analyst", "risk", "executor", "logger"],
        "empty_reason": (
            "Six-agent orchestration is implemented in Phase 7. No agent outputs are fabricated."
        ),
    }
