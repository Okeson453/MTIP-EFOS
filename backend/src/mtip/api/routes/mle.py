"""MLE readiness, quote preview, orders, positions, receipts, and reconciliation."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import Principal, db_session, require_principal
from mtip.cache.redis import get_redis
from mtip.chains.capabilities import capabilities_for
from mtip.config import get_settings
from mtip.db.models.chains import Chain
from mtip.db.models.execution import ExecutionAttempt
from mtip.db.models.market import Token
from mtip.db.models.trading import Order, Position, TransactionReceipt
from mtip.events.runtime import get_event_bus
from mtip.ingestion.publisher import IngestionPublisher
from mtip.mle.engine import RECONCILE_KEY, VENUES_KEY, MleEngine
from mtip.mle.gates import evaluate_live_gate
from mtip.mle.persist import MleStore
from mtip.mle.reconcile import reconcile_ledger
from mtip.mle.types import LIVE_NOTE, SOLANA_USDC, SOLANA_WSOL
from mtip.providers.cache import RedisCache
from mtip.providers.http import HttpProvider
from mtip.rme.persist import RmeStore
from mtip.security.audit import record_audit_event
from mtip.security.rbac import Permission, RoleName
from mtip.tae.engine import TaeEngine
from mtip.tae.types import TAE_NOTE

router = APIRouter(prefix="/api/v1/mle", tags=["mle"])
HEARTBEAT_KEY = "mtip:mle:heartbeat"
SIGNER_READY_KEY = "mtip:signer:ready"


class ExecuteRequest(BaseModel):
    proposal_id: str = Field(min_length=8, max_length=64)
    mfa_code: str | None = Field(default=None, min_length=6, max_length=8)


def _fmt(value: object) -> str | None:
    if value is None:
        return None
    return format(value, "f")


@router.get("/status")
async def mle_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    settings = get_settings()
    store = MleStore(session)
    rme = RmeStore(session)
    mode, _config = await rme.ensure_defaults(settings)
    await session.commit()
    signer_ready = await get_redis().get(SIGNER_READY_KEY) == "ready"
    gate = evaluate_live_gate(
        mode=mode.mode,
        live_trading_enabled=settings.live_trading_enabled,
        signer_enabled=settings.signer_enabled,
        signer_ready=signer_ready,
    )
    chains = await store.chain_statuses()
    venues_raw = await get_redis().get(VENUES_KEY)
    return {
        "phase": 10,
        "heartbeat_ok": await get_redis().get(HEARTBEAT_KEY) is not None,
        "mode": mode.mode,
        "broadcast_allowed": gate.allowed,
        "gate_reasons": list(gate.reasons),
        "live_trading_enabled": settings.live_trading_enabled,
        "signer_ready": signer_ready,
        "counts": await store.counts(),
        "chains": [
            {
                "chain": row.chain_slug,
                "family": row.family,
                "rpc_ok": row.rpc_ok,
                "quote_ready": row.quote_ready,
                "simulation_ready": row.simulation_ready,
                "signing_ready": row.signing_ready,
                "broadcast_allowed": row.broadcast_allowed,
                "execution_supported": row.execution_supported,
                "capabilities": capabilities_for(row.chain_slug).as_dict(),
                "reason": row.reason,
                "checked_at": row.checked_at.isoformat(),
            }
            for row in chains
        ],
        "venues_recorded": venues_raw is not None,
        "note": LIVE_NOTE,
    }


@router.get("/readiness")
async def mle_readiness(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    status = await mle_status(session)
    return {
        "broadcast_allowed": status["broadcast_allowed"],
        "gate_reasons": status["gate_reasons"],
        "chains": status["chains"],
        "note": LIVE_NOTE,
    }


@router.get("/venues")
async def mle_venues() -> dict[str, Any]:
    raw = await get_redis().get(VENUES_KEY)
    if raw is None:
        return {
            "venues": [],
            "empty_reason": "Venue probes appear after the MLE worker completes a cycle.",
        }
    import meteorjson

    venues = meteorjson.loads(raw)
    return {"venues": venues, "empty_reason": None}


@router.get("/quote")
async def mle_quote(
    session: AsyncSession = Depends(db_session),
    chain: str = Query(default="solana"),
    input_mint: str = Query(default=SOLANA_WSOL),
    output_mint: str = Query(default=SOLANA_USDC),
    amount: int = Query(default=1_000_000, ge=1),
    slippage_bps: int = Query(default=50, ge=1, le=5000),
    token_in: str | None = None,
    token_out: str | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    http = HttpProvider(settings, cache=RedisCache(get_redis()))
    try:
        engine = MleEngine(
            settings,
            session,
            IngestionPublisher(get_event_bus(), get_redis(), producer="mle-api"),
            get_redis(),
            http,
        )
        request: dict[str, Any]
        if chain == "solana":
            request = {
                "input_mint": input_mint,
                "output_mint": output_mint,
                "amount": amount,
                "slippage_bps": slippage_bps,
            }
        else:
            request = {
                "token_in": token_in or "",
                "token_out": token_out or "",
                "amount": amount,
            }
        quote = await engine.preview_quote(chain, request)
    finally:
        await http.aclose()
    quote["live_fill"] = False
    quote["note"] = "Quote preview is not a fill and is never recorded as a live execution."
    return quote


@router.get("/orders")
async def mle_orders(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(Order, Token, Chain)
            .join(Token, Token.id == Order.token_id)
            .join(Chain, Chain.id == Order.chain_id)
            .order_by(Order.created_at.desc())
            .limit(limit)
        )
    ).all()
    orders = [
        {
            "id": str(order.id),
            "chain": chain.slug,
            "symbol": token.symbol,
            "address": token.address,
            "side": order.side,
            "status": order.status,
            "mode": order.mode,
            "result_label": order.result_label,
            "requested_qty": _fmt(order.requested_qty),
            "filled_qty": _fmt(order.filled_qty),
            "tx_hash": order.tx_hash,
            "venue": order.venue,
            "failure_reason": order.failure_reason,
            "created_at": order.created_at.isoformat() if order.created_at else None,
        }
        for order, token, chain in rows
    ]
    return {
        "orders": orders,
        "empty_reason": None
        if orders
        else "No live orders are recorded. Paper fills stay on the paper ledger.",
    }


@router.get("/positions")
async def mle_positions(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(Position, Token)
            .join(Token, Token.id == Position.token_id)
            .where(Position.status.in_(("open", "closing")))
            .order_by(Position.opened_at.desc())
        )
    ).all()
    live = []
    paper = []
    for position, token in rows:
        payload = {
            "id": str(position.id),
            "symbol": token.symbol,
            "address": token.address,
            "mode": position.mode,
            "status": position.status,
            "quantity": _fmt(position.quantity),
            "avg_entry_price_usd": _fmt(position.avg_entry_price_usd),
            "result_label": "live" if position.mode == "live" else "paper",
            "opened_at": position.opened_at.isoformat(),
        }
        if position.mode == "live":
            live.append(payload)
        else:
            paper.append(payload)
    return {
        "live": live,
        "paper": paper,
        "empty_reason": None
        if live
        else (
            "No live positions are open. Paper positions are labeled paper and are not live fills."
        ),
    }


@router.get("/receipts")
async def mle_receipts(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    rows = (
        await session.scalars(
            select(TransactionReceipt).order_by(TransactionReceipt.created_at.desc()).limit(limit)
        )
    ).all()
    receipts = [
        {
            "id": str(row.id),
            "order_id": str(row.order_id) if row.order_id else None,
            "tx_hash": row.tx_hash,
            "confirmation_status": row.confirmation_status,
            "result_label": row.result_label,
            "fee_native": _fmt(row.fee_native),
            "slot_or_block": row.slot_or_block,
            "confirmed_at": row.confirmed_at.isoformat() if row.confirmed_at else None,
        }
        for row in rows
    ]
    return {
        "receipts": receipts,
        "empty_reason": None if receipts else "No transaction receipts are recorded.",
    }


@router.get("/attempts")
async def mle_attempts(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    rows = (
        await session.scalars(
            select(ExecutionAttempt).order_by(ExecutionAttempt.created_at.desc()).limit(limit)
        )
    ).all()
    attempts = [
        {
            "id": str(row.id),
            "stage": row.stage,
            "status": row.status,
            "reason": row.reason,
            "result_label": row.result_label,
            "broadcast": row.broadcast,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]
    return {
        "attempts": attempts,
        "empty_reason": None if attempts else "No execution attempts are recorded.",
    }


@router.get("/reconciliation")
async def mle_reconciliation(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    raw = await get_redis().get(RECONCILE_KEY)
    if raw is not None:
        import meteorjson

        payload = meteorjson.loads(raw)
        if isinstance(payload, dict):
            return payload
    return await reconcile_ledger(session)


@router.get("/portfolio")
async def mle_portfolio(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    store = MleStore(session)
    rme = RmeStore(session)
    mode, _config = await rme.ensure_defaults(get_settings())
    await session.commit()
    live_balances = await store.latest_balances("live")
    paper_balances = await store.latest_balances("paper")
    positions = await store.counts()
    reconciliation = await reconcile_ledger(session)
    tae = TaeEngine(
        get_settings(),
        session,
        IngestionPublisher(get_event_bus(), get_redis(), producer="tae-api"),
        get_redis(),
    )
    live_book = await tae.compute_book("live")
    paper_book = await tae.compute_book("paper")
    realized = live_book["pnl"]["realized"]
    return {
        "mode": mode.mode,
        "pnl": realized["value"] if realized["available"] else None,
        "pnl_available": realized["available"],
        "live_realized_pnl": bool(live_book["live_realized_pnl"]),
        "positions": positions["positions"],
        "live_positions": positions["live_positions"],
        "live": live_book,
        "paper": paper_book,
        "live_balances": [
            {
                "asset_symbol": row.asset_symbol,
                "balance": _fmt(row.balance),
                "source": row.source,
                "result_label": "live",
            }
            for row in live_balances
        ],
        "paper_balances": [
            {
                "asset_symbol": row.asset_symbol,
                "balance": _fmt(row.balance),
                "source": row.source,
                "result_label": "paper",
            }
            for row in paper_balances
        ],
        "reconciliation": reconciliation,
        "empty_reason": live_book["empty_reason"] or TAE_NOTE,
    }


@router.post("/execute")
async def mle_execute(
    body: ExecuteRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    if RoleName.AGENT.value in principal.roles:
        raise HTTPException(status_code=403, detail="agents cannot broadcast transactions")
    principal.require(Permission.TRADING_EXECUTE)
    if RoleName.OWNER.value not in principal.roles:
        raise HTTPException(status_code=403, detail="owner role required")
    settings = get_settings()
    from mtip.security.stepup import require_step_up

    await require_step_up(
        session,
        settings=settings,
        redis=get_redis(),
        user=principal.user,
        auth_session=None,
        mfa_code=body.mfa_code,
        session_jti=principal.session_jti,
    )
    rme = RmeStore(session)
    mode, _config = await rme.ensure_defaults(settings)
    signer_ready = await get_redis().get(SIGNER_READY_KEY) == "ready"
    gate = evaluate_live_gate(
        mode=mode.mode,
        live_trading_enabled=settings.live_trading_enabled,
        signer_enabled=settings.signer_enabled,
        signer_ready=signer_ready,
    )
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="mle.execute.requested",
        resource_type="trade_proposal",
        resource_id=body.proposal_id,
        payload={"broadcast_allowed": gate.allowed, "reasons": list(gate.reasons)},
    )
    await session.commit()
    if not gate.allowed:
        raise HTTPException(
            status_code=409,
            detail={
                "broadcast": False,
                "result_label": "blocked",
                "reasons": list(gate.reasons),
            },
        )
    try:
        UUID(body.proposal_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid proposal id") from exc
    return {
        "accepted": False,
        "broadcast": False,
        "result_label": "blocked",
        "reason": "live execution is processed by the MLE worker after RME authorization",
    }
