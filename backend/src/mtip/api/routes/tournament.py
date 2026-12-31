"""Authenticated Phase 7 strategy tournament APIs."""

from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import Principal, db_session, require_principal
from mtip.config import get_settings
from mtip.db.models.tournament import StrategyRegistryEntry
from mtip.security.audit import record_audit_event
from mtip.security.rbac import Permission
from mtip.tournament.engine import TournamentEngine
from mtip.tournament.engines import promote

router = APIRouter(prefix="/api/v1/tournament", tags=["tournament"])


class LifecycleRequest(BaseModel):
    confirmation: str
    target: str


class ReservationRequest(BaseModel):
    amount_usd: Decimal = Field(gt=0)


@router.get("/status")
async def tournament_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    return await TournamentEngine(session, get_settings()).snapshot()


@router.post("/strategies/{strategy_id}/lifecycle")
async def change_lifecycle(
    strategy_id: UUID,
    body: LifecycleRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    if body.confirmation != "AUTHORIZE_STRATEGY_LIFECYCLE":
        raise HTTPException(status_code=400, detail="lifecycle confirmation required")
    row = await session.scalar(
        select(StrategyRegistryEntry).where(StrategyRegistryEntry.strategy_id == strategy_id)
    )
    if row is None:
        raise HTTPException(status_code=404, detail="strategy registry entry not found")
    if body.target in {"SUSPENDED", "RETIRED"}:
        previous = row.status
        row.status = body.target
        await record_audit_event(
            session,
            actor=principal.user.email,
            action="tournament.strategy.lifecycle",
            resource_type="trading_strategy",
            resource_id=str(strategy_id),
            payload={"from": previous, "to": body.target, "history_erased": False},
        )
        await session.commit()
        return {
            "strategy_id": str(strategy_id),
            "status": row.status,
            "history_erased": False,
            "live_trading_enabled": False,
        }
    decision = promote(
        current=row.status,
        target=body.target,
        sample_size=0,
        walk_passed=False,
        oos_passed=False,
        live_authorized=False,
        risk_authorized=False,
    )
    if not decision["allowed"]:
        raise HTTPException(status_code=409, detail=str(decision["reason"]))
    previous = row.status
    row.status = str(decision["status"])
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="tournament.strategy.lifecycle",
        resource_type="trading_strategy",
        resource_id=str(strategy_id),
        payload={"from": previous, "to": row.status},
    )
    await session.commit()
    return {"strategy_id": str(strategy_id), "status": row.status, "live_trading_enabled": False}


@router.post("/strategies/{strategy_id}/reserve")
async def recommend_reservation(
    strategy_id: UUID,
    body: ReservationRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    result = await TournamentEngine(session, get_settings()).recommend_reservation(
        strategy_id, body.amount_usd
    )
    if not result.get("allowed"):
        raise HTTPException(status_code=409, detail=str(result.get("reason")))
    await session.commit()
    return result
