"""Pump.fun intelligence APIs. These routes never submit trades."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import db_session
from mtip.cache.redis import get_redis
from mtip.db.models.ingestion import IngestionCheckpoint
from mtip.db.models.pumpfun import (
    PumpfunBondingCurve,
    PumpfunCreator,
    PumpfunEvent,
    PumpfunGraduation,
    PumpfunPool,
    PumpfunToken,
    PumpfunTrade,
)
from mtip.pumpfun.constants import HEARTBEAT_KEY, WORKER_NAME
from mtip.pumpfun.engine import reject_direct_execution

router = APIRouter(prefix="/api/v1/pumpfun", tags=["pumpfun"])


@router.get("/status")
async def pumpfun_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    redis = get_redis()
    heartbeat_ok = await redis.get(HEARTBEAT_KEY) is not None
    checkpoint = await session.scalar(
        select(IngestionCheckpoint).where(
            IngestionCheckpoint.worker_name == WORKER_NAME,
            IngestionCheckpoint.chain_slug == "solana",
        )
    )
    tokens = int(await session.scalar(select(func.count()).select_from(PumpfunToken)) or 0)
    trades = int(await session.scalar(select(func.count()).select_from(PumpfunTrade)) or 0)
    failed = int(
        await session.scalar(
            select(func.count()).select_from(PumpfunEvent).where(PumpfunEvent.status == "failed")
        )
        or 0
    )
    return {
        "heartbeat_ok": heartbeat_ok,
        "provider_status": "fresh" if heartbeat_ok else "disconnected",
        "tokens": tokens,
        "trades": trades,
        "failed_events": failed,
        "checkpoint": None
        if checkpoint is None
        else {
            "cursor": checkpoint.cursor,
            "detail": checkpoint.detail,
            "heartbeat_at": checkpoint.heartbeat_at.isoformat()
            if checkpoint.heartbeat_at
            else None,
        },
        "direct_execution": reject_direct_execution(),
        "empty_reason": None
        if tokens
        else "No Pump.fun tokens have been persisted from HTTP or on-chain evidence yet.",
    }


@router.get("/launches")
async def pumpfun_launches(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    rows = (
        await session.scalars(
            select(PumpfunToken).order_by(PumpfunToken.last_observed_at.desc()).limit(limit)
        )
    ).all()
    launches = [_token_payload(row) for row in rows]
    return {
        "launches": launches,
        "count": len(launches),
        "empty_reason": None
        if launches
        else "No Pump.fun launches are persisted. Missing live data is not invented.",
    }


@router.get("/tokens/{mint}")
async def pumpfun_token(mint: str, session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    token = await session.scalar(select(PumpfunToken).where(PumpfunToken.mint == mint))
    if token is None:
        raise HTTPException(status_code=404, detail="pumpfun_token_not_persisted")
    curve = None
    if token.bonding_curve:
        curve = await session.scalar(
            select(PumpfunBondingCurve).where(
                PumpfunBondingCurve.bonding_curve == token.bonding_curve
            )
        )
    trades = (
        await session.scalars(
            select(PumpfunTrade)
            .where(PumpfunTrade.mint == mint)
            .order_by(PumpfunTrade.created_at.desc())
            .limit(50)
        )
    ).all()
    creator = None
    if token.creator_wallet:
        creator = await session.scalar(
            select(PumpfunCreator).where(PumpfunCreator.wallet == token.creator_wallet)
        )
    graduation = await session.scalar(
        select(PumpfunGraduation).where(PumpfunGraduation.mint == mint)
    )
    pool = None
    if token.pumpswap_pool:
        pool = await session.scalar(
            select(PumpfunPool).where(PumpfunPool.pool_address == token.pumpswap_pool)
        )
    return {
        "token": _token_payload(token),
        "curve": None
        if curve is None
        else {
            "bonding_curve": curve.bonding_curve,
            "virtual_token_reserves": _num(curve.virtual_token_reserves),
            "virtual_sol_reserves": _num(curve.virtual_sol_reserves),
            "real_token_reserves": _num(curve.real_token_reserves),
            "real_sol_reserves": _num(curve.real_sol_reserves),
            "progress": _num(curve.progress),
            "price_sol": _num(curve.price_sol),
            "complete": curve.complete,
            "stale": curve.stale,
            "observed_at": curve.observed_at.isoformat(),
            "provenance": curve.provenance,
        },
        "trades": [
            {
                "signature": trade.signature,
                "wallet": trade.wallet,
                "side": trade.side,
                "token_amount": _num(trade.token_amount),
                "sol_amount_lamports": _num(trade.sol_amount_lamports),
                "status": trade.status,
                "slot": trade.slot,
                "block_time": trade.block_time.isoformat() if trade.block_time else None,
                "creator_trade": trade.creator_trade,
                "large_trade": trade.large_trade,
            }
            for trade in trades
        ],
        "creator": None
        if creator is None
        else {
            "wallet": creator.wallet,
            "launch_count": creator.launch_count,
            "graduated_count": creator.graduated_count,
            "related_wallet_count": creator.related_wallet_count,
            "confidence": _num(creator.confidence),
            "assessment": creator.assessment,
            "evidence": creator.evidence,
        },
        "graduation": None
        if graduation is None
        else {
            "status": graduation.status,
            "signature": graduation.signature,
            "destination_pool": graduation.destination_pool,
            "pumpswap_available": graduation.pumpswap_available,
            "evidence": graduation.evidence,
        },
        "pool": None
        if pool is None
        else {
            "pool_address": pool.pool_address,
            "quote_mint": pool.quote_mint,
            "owner_program": pool.owner_program,
            "verified": pool.verified,
            "liquidity_note": pool.liquidity_note,
        },
        "direct_execution": reject_direct_execution(),
    }


@router.get("/events")
async def pumpfun_events(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    rows = (
        await session.scalars(
            select(PumpfunEvent).order_by(PumpfunEvent.observed_at.desc()).limit(limit)
        )
    ).all()
    return {
        "events": [
            {
                "event_type": row.event_type,
                "signature": row.signature,
                "mint": row.mint,
                "status": row.status,
                "error": row.error,
                "observed_at": row.observed_at.isoformat(),
            }
            for row in rows
        ],
        "empty_reason": None if rows else "No Pump.fun processing events are persisted yet.",
    }


def _token_payload(row: PumpfunToken) -> dict[str, Any]:
    stale = False
    return {
        "mint": row.mint,
        "token_id": str(row.token_id) if row.token_id else None,
        "creator_wallet": row.creator_wallet,
        "name": row.name,
        "symbol": row.symbol,
        "metadata_uri": row.metadata_uri,
        "create_signature": row.create_signature,
        "create_slot": row.create_slot,
        "created_at_chain": row.created_at_chain.isoformat() if row.created_at_chain else None,
        "bonding_curve": row.bonding_curve,
        "complete": row.complete,
        "lifecycle": row.lifecycle,
        "pumpswap_pool": row.pumpswap_pool,
        "processing_status": row.processing_status,
        "last_observed_at": row.last_observed_at.isoformat() if row.last_observed_at else None,
        "stale": stale,
        "provenance": row.provenance,
    }


def _num(value: object) -> str | None:
    if value is None:
        return None
    return str(value)
