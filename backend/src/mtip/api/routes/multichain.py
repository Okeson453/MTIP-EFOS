"""Phase 8 multi-chain intelligence APIs."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import db_session
from mtip.config import get_settings
from mtip.multichain.engine import MultichainEngine
from mtip.multichain.engines import PHASE8_CHAINS
from mtip.providers.http import HttpProvider

router = APIRouter(prefix="/api/v1/multichain", tags=["multichain"])


async def _engine(session: AsyncSession) -> tuple[MultichainEngine, HttpProvider]:
    settings = get_settings()
    http = HttpProvider(settings)
    return MultichainEngine(session, settings, http), http


@router.get("/status")
async def multichain_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    engine, http = await _engine(session)
    try:
        return await engine.snapshot()
    finally:
        await http.aclose()


@router.get("/chains")
async def supported_chains(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    snapshot = await multichain_status(session)
    return {
        "chains": list(PHASE8_CHAINS),
        "primary": "solana",
        "readiness": snapshot.get("readiness") or [],
        "live_execution_authorized": False,
    }


@router.get("/health")
async def chain_health(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    snapshot = await multichain_status(session)
    return {
        "provider_health": snapshot.get("provider_health") or [],
        "empty_reason": snapshot.get("empty_reason"),
    }


@router.get("/tokens/{chain}/{address}")
async def token_lookup(
    chain: str,
    address: str,
    session: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    if chain not in PHASE8_CHAINS:
        raise HTTPException(status_code=404, detail="chain_not_in_phase8_scope")
    engine, http = await _engine(session)
    try:
        return await engine.token_lookup(chain, address)
    finally:
        await http.aclose()


@router.get("/wallets/{chain}/{address}")
async def wallet_activity(
    chain: str,
    address: str,
    session: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    if chain not in PHASE8_CHAINS:
        raise HTTPException(status_code=404, detail="chain_not_in_phase8_scope")
    engine, http = await _engine(session)
    try:
        return await engine.wallet_activity(chain, address)
    finally:
        await http.aclose()


@router.get("/opportunities")
async def opportunities(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    snapshot = await multichain_status(session)
    return {
        "opportunities": snapshot.get("opportunities") or [],
        "authorizes_trade": False,
        "empty_reason": snapshot.get("empty_reason"),
    }


@router.get("/relationships")
async def relationships(
    session: AsyncSession = Depends(db_session),
    chain: str | None = Query(default=None),
) -> dict[str, Any]:
    snapshot = await multichain_status(session)
    identities = snapshot.get("identities") or []
    if chain:
        identities = [
            row
            for row in identities
            if row.get("left_chain") == chain or row.get("right_chain") == chain
        ]
    return {
        "identities": identities,
        "wallets": snapshot.get("wallets") or [],
        "identity_claimed_requires_evidence": True,
    }


@router.get("/risk/{chain}/{address}")
async def chain_risk(
    chain: str,
    address: str,
    session: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    if chain not in PHASE8_CHAINS:
        raise HTTPException(status_code=404, detail="chain_not_in_phase8_scope")
    engine, http = await _engine(session)
    try:
        return await engine.risk_result(chain, address)
    finally:
        await http.aclose()


@router.get("/readiness")
async def execution_readiness(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    snapshot = await multichain_status(session)
    return {
        "readiness": snapshot.get("readiness") or [],
        "live_execution_authorized": False,
        "primary_execution_network": "solana",
    }
