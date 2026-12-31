"""Authenticated Phase 6 predictive intelligence APIs."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import db_session
from mtip.config import get_settings
from mtip.predict.engine import PredictiveEngine

router = APIRouter(prefix="/api/v1/predict", tags=["predict"])


@router.get("/status")
async def predict_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    return await PredictiveEngine(session, get_settings()).snapshot()


@router.get("/momentum/{address}")
async def token_momentum(
    address: str, session: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    payload = await PredictiveEngine(session, get_settings()).token_momentum(address)
    if payload is None:
        raise HTTPException(status_code=404, detail="token_not_found")
    return payload


@router.get("/lifecycle/{address}")
async def token_lifecycle(
    address: str, session: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    payload = await PredictiveEngine(session, get_settings()).token_lifecycle(address)
    if payload is None:
        raise HTTPException(status_code=404, detail="token_not_found")
    return payload


@router.get("/history")
async def prediction_history(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    snapshot = await PredictiveEngine(session, get_settings()).snapshot()
    return {
        "history": snapshot["history"],
        "signals": snapshot["signals"],
        "influence_live": False,
        "note": snapshot["note"],
    }


@router.get("/alerts")
async def momentum_alerts(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    snapshot = await PredictiveEngine(session, get_settings()).snapshot()
    return {"alerts": snapshot["alerts"], "note": snapshot["note"]}


@router.get("/performance")
async def prediction_performance(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    snapshot = await PredictiveEngine(session, get_settings()).snapshot()
    return {
        "performance": snapshot["performance"],
        "validation": snapshot["validation"],
        "influence_live": False,
        "note": snapshot["note"],
    }
