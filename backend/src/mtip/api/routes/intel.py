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
from mtip.db.models.specialists import SpecialistOutput, TokenLifecycleTransition
from mtip.intel.adversarial import AdversarialDetector
from mtip.intel.contract import CONTRACT_VERSION, MAE_ROUTING, SPECIALISTS
from mtip.intel.cross_chain import CrossChainIntel
from mtip.intel.narrative import NarrativeHunter, SocialAuthenticity
from mtip.intel.persist import SpecialistStore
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


@router.get("/specialists")
async def specialist_health(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    health = await SpecialistStore(session).health_snapshot()
    return {
        "contract_version": CONTRACT_VERSION,
        "specialists": health,
        "mae_routing": {agent: list(names) for agent, names in MAE_ROUTING.items()},
        "authorizes_trade": False,
        "note": (
            "Specialists emit versioned intelligence only. "
            "A suspended specialist does not disable unrelated services."
        ),
    }


@router.get("/specialists/outputs")
async def specialist_outputs(
    session: AsyncSession = Depends(db_session),
    component: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    stmt = select(SpecialistOutput).order_by(SpecialistOutput.processed_at.desc()).limit(limit)
    if component:
        if component not in SPECIALISTS:
            return {
                "outputs": [],
                "empty_reason": "unknown specialist",
                "contract_version": CONTRACT_VERSION,
            }
        stmt = (
            select(SpecialistOutput)
            .where(SpecialistOutput.component == component)
            .order_by(SpecialistOutput.processed_at.desc())
            .limit(limit)
        )
    rows = (await session.scalars(stmt)).all()
    return {
        "contract_version": CONTRACT_VERSION,
        "outputs": [
            {
                "component": row.component,
                "token_id": str(row.token_id) if row.token_id else None,
                "chain": row.chain_slug,
                "result": row.result,
                "confidence": str(row.confidence) if row.confidence is not None else None,
                "data_freshness": row.data_freshness,
                "evidence": row.evidence,
                "warnings": row.warnings,
                "recommended_next_action": row.recommended_next_action,
                "authorizes_trade": False,
                "event_timestamp": (
                    row.event_timestamp.isoformat() if row.event_timestamp is not None else None
                ),
                "processed_at": row.processed_at.isoformat(),
                "contract_version": row.contract_version,
            }
            for row in rows
        ],
        "count": len(rows),
        "empty_reason": None if rows else "No specialist outputs have been persisted yet.",
    }


@router.post("/specialists/{component}/suspend")
async def suspend_specialist(
    component: str,
    session: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    row = await SpecialistStore(session).set_suspended(component, True)
    await session.commit()
    return {"component": row.component, "suspended": True, "unrelated_services": "unchanged"}


@router.post("/specialists/{component}/resume")
async def resume_specialist(
    component: str,
    session: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    row = await SpecialistStore(session).set_suspended(component, False)
    await session.commit()
    return {"component": row.component, "suspended": False}


@router.get("/lifecycle/transitions")
async def lifecycle_transitions(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    rows = (
        await session.scalars(
            select(TokenLifecycleTransition)
            .order_by(TokenLifecycleTransition.observed_at.desc())
            .limit(limit)
        )
    ).all()
    return {
        "transitions": [
            {
                "token_id": str(row.token_id),
                "from_stage": row.from_stage,
                "to_stage": row.to_stage,
                "evidence": row.evidence,
                "observed_at": row.observed_at.isoformat(),
            }
            for row in rows
        ],
        "count": len(rows),
    }
