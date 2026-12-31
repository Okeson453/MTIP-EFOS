"""Authenticated momentum continuation APIs."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import db_session
from mtip.config import get_settings
from mtip.momentum.engine import MomentumEngine

router = APIRouter(prefix="/api/v1/momentum", tags=["momentum"])


@router.get("/status")
async def momentum_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    return await MomentumEngine(session, get_settings()).snapshot()
