"""EOIU intelligence APIs for launches, rankings, cross-chain links, and protection."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import db_session
from mtip.db.models.chains import Chain
from mtip.db.models.intel import LaunchHuntCandidate
from mtip.db.models.market import Token
from mtip.intel.adversarial import AdversarialDetector
from mtip.intel.cross_chain import CrossChainIntel
from mtip.intel.narrative import NarrativeHunter, SocialAuthenticity
from mtip.intel.predictive import PredictiveIntelligence
from mtip.intel.smart_money import SmartMoneyMapper
from mtip.intel.whale_tracker import WhaleTracker

router = APIRouter(prefix="/api/v1/intelligence", tags=["intelligence"])


@router.get("/launches")
async def launch_hunt(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(LaunchHuntCandidate, Token, Chain.slug)
            .join(Token, Token.id == LaunchHuntCandidate.token_id)
            .join(Chain, Chain.id == LaunchHuntCandidate.chain_id)
            .order_by(LaunchHuntCandidate.hunt_rank.asc())
            .limit(limit)
        )
    ).all()
    candidates = [
        {
            "token_id": str(candidate.token_id),
            "chain": slug,
            "address": token.address,
            "symbol": token.symbol,
            "name": token.name,
            "launchpad": candidate.launchpad,
            "token_age_seconds": candidate.token_age_seconds,
            "liquidity_usd": (
                str(candidate.liquidity_usd) if candidate.liquidity_usd is not None else None
            ),
            "hunt_rank": candidate.hunt_rank,
            "status": candidate.status,
            "evidence": candidate.evidence,
            "observed_at": candidate.observed_at.isoformat(),
        }
        for candidate, token, slug in rows
    ]
    return {
        "candidates": candidates,
        "count": len(candidates),
        "empty_reason": None
        if candidates
        else "No launch-hunt candidates have been persisted from observed launches yet.",
        "note": "LaunchHunter ranks persisted launches by observed age. Missing age stays null.",
    }


@router.get("/smart-money")
async def smart_money_map(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    return await SmartMoneyMapper(session).snapshot()


@router.get("/consensus")
async def wallet_consensus(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    payload = await SmartMoneyMapper(session).snapshot()
    investigations = [row for row in payload["consensus"] if row["action"] == "investigate"]
    return {
        "investigations": investigations,
        "signals": payload["consensus"],
        "auto_trade": False,
        "empty_reason": None
        if investigations
        else "No token currently has three or more independent profitable wallets.",
        "note": payload["note"],
    }


@router.get("/whales")
async def whale_events(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    return await WhaleTracker(session).snapshot(limit=limit)


@router.get("/narratives")
async def narratives(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    return await NarrativeHunter(session).snapshot()


@router.get("/social")
async def social_authenticity(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    return await SocialAuthenticity(session).snapshot()


@router.get("/predictive")
async def predictive(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    return await PredictiveIntelligence(session).snapshot()


@router.get("/rankings")
async def rankings(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    payload = await CrossChainIntel(session).snapshot()
    return {
        "rankings": payload["rankings"],
        "note": payload["note"],
        "empty_reason": None
        if payload["rankings"]
        else "No opportunity rankings have been persisted yet.",
    }


@router.get("/cross-chain")
async def cross_chain(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    payload = await CrossChainIntel(session).snapshot()
    return {
        "links": payload["links"],
        "note": (
            "Cross-chain links use shared ticker symbols only. They are correlation, not identity."
        ),
        "empty_reason": None
        if payload["links"]
        else "No cross-chain correlations have been persisted yet.",
    }


@router.get("/adversarial")
async def adversarial(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    return await AdversarialDetector(session).snapshot()
