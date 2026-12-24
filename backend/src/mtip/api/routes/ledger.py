"""Read-only ledger surfaces. Transaction rows appear after Phase 2 ingestion."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.aal.audit import verify_audit_chain
from mtip.aal.persist import AalStore
from mtip.api.deps import Principal, db_session, require_principal
from mtip.api.routes.aal import _alert_payload
from mtip.api.routes.mle import mle_orders, mle_portfolio, mle_positions
from mtip.db.models.audit import AuditEvent
from mtip.db.models.chains import Chain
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
    return await mle_positions(session)


@router.get("/orders")
async def list_orders(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    return await mle_orders(session, limit=50)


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
    return await mle_portfolio(session)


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


@router.get("/audit/verify")
async def audit_verify(
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.AUDIT_READ)
    return await verify_audit_chain(session)


@router.get("/notifications")
async def notifications(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    store = AalStore(session)
    rows = await store.list_alerts(limit=50)
    counts = await store.alert_counts()
    return {
        "notifications": [_alert_payload(row) for row in rows],
        "count": counts["total"],
        "empty_reason": None if rows else "No notifications have been recorded yet.",
    }
