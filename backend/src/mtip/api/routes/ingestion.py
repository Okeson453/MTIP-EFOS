"""Ingestion, adapter health, and data-integrity endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import db_session
from mtip.cache.redis import get_redis
from mtip.chains.registry import CHAIN_ADAPTER_FAMILIES
from mtip.config import get_settings
from mtip.db.models.chains import Chain
from mtip.db.models.ingestion import AdapterHealthSnapshot, IngestionCheckpoint
from mtip.db.models.market import LiquidityPool, Token, TokenLaunch, TradingPair
from mtip.db.models.wallets import Transaction, Wallet
from mtip.providers.integrity import IntegrityStore, evaluate_integrity

router = APIRouter(prefix="/api/v1", tags=["ingestion"])


@router.get("/ingestion/status")
async def ingestion_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    settings = get_settings()
    redis = get_redis()
    store = IntegrityStore(redis)
    heartbeat_ok = await store.heartbeat_fresh()
    integrity = await store.load()
    if integrity is None:
        integrity = evaluate_integrity(
            solana_rpc_ok=False,
            market_feed_ok=False,
            worker_heartbeat_ok=heartbeat_ok,
            extra_reasons=["No ingestion cycle has published integrity state yet."],
        )
    elif not heartbeat_ok:
        integrity = evaluate_integrity(
            solana_rpc_ok=integrity.feeds.get("solana_rpc") == "up",
            market_feed_ok=integrity.feeds.get("market_feed") == "up",
            worker_heartbeat_ok=False,
        )
    token_count = await session.scalar(select(func.count()).select_from(Token))
    pair_count = await session.scalar(select(func.count()).select_from(TradingPair))
    pool_count = await session.scalar(select(func.count()).select_from(LiquidityPool))
    launch_count = await session.scalar(select(func.count()).select_from(TokenLaunch))
    tx_count = await session.scalar(select(func.count()).select_from(Transaction))
    wallet_count = await session.scalar(select(func.count()).select_from(Wallet))
    return {
        "phase": 12,
        "ingestion_enabled": settings.ingestion_enabled,
        "heartbeat_ok": heartbeat_ok,
        "integrity": integrity.as_dict(),
        "counts": {
            "tokens": int(token_count or 0),
            "pairs": int(pair_count or 0),
            "pools": int(pool_count or 0),
            "launches": int(launch_count or 0),
            "transactions": int(tx_count or 0),
            "wallets": int(wallet_count or 0),
        },
        "keyed_providers": settings.keyed_providers(),
    }


@router.get("/ingestion/checkpoints")
async def ingestion_checkpoints(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    rows = (
        await session.scalars(select(IngestionCheckpoint).order_by(IngestionCheckpoint.chain_slug))
    ).all()
    return {
        "checkpoints": [
            {
                "worker_name": row.worker_name,
                "chain_slug": row.chain_slug,
                "cursor": row.cursor,
                "heartbeat_at": row.heartbeat_at.isoformat() if row.heartbeat_at else None,
                "updated_at": row.updated_at.isoformat(),
                "detail": row.detail,
            }
            for row in rows
        ]
    }


@router.get("/adapters/health")
async def adapters_health(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    snapshots = {
        row.chain_slug: row for row in (await session.scalars(select(AdapterHealthSnapshot))).all()
    }
    chains = (await session.scalars(select(Chain).order_by(Chain.slug))).all()
    adapters = []
    for chain in chains:
        snap = snapshots.get(chain.slug)
        adapters.append(
            {
                "slug": chain.slug,
                "name": chain.name,
                "family": CHAIN_ADAPTER_FAMILIES.get(chain.slug),
                "is_enabled": chain.is_enabled,
                "is_production_priority": chain.is_production_priority,
                "status": snap.status if snap else "unknown",
                "latest_ref": snap.latest_ref if snap else None,
                "checked_at": snap.checked_at.isoformat() if snap else None,
                "detail": snap.detail if snap else None,
            }
        )
    return {"adapters": adapters}


@router.get("/integrity")
async def integrity_status() -> dict[str, Any]:
    store = IntegrityStore(get_redis())
    heartbeat_ok = await store.heartbeat_fresh()
    state = await store.load()
    if state is None:
        state = evaluate_integrity(
            solana_rpc_ok=False,
            market_feed_ok=False,
            worker_heartbeat_ok=heartbeat_ok,
            extra_reasons=["Integrity state has not been written yet."],
        )
    elif not heartbeat_ok:
        state = evaluate_integrity(
            solana_rpc_ok=state.feeds.get("solana_rpc") == "up",
            market_feed_ok=state.feeds.get("market_feed") == "up",
            worker_heartbeat_ok=False,
        )
    payload = state.as_dict()
    payload["heartbeat_ok"] = heartbeat_ok
    return payload
