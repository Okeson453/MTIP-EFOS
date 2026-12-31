"""Authenticated adaptive profit-capture APIs."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import Principal, db_session, require_principal
from mtip.config import get_settings
from mtip.profit.engine import ProfitEngine
from mtip.security.rbac import Permission

router = APIRouter(prefix="/api/v1/profit", tags=["profit"])


class ProfitConfigUpdate(BaseModel):
    partial_fraction: Decimal | None = Field(default=None, gt=0, lt=1)
    max_quote_age_seconds: int | None = Field(default=None, ge=5, le=120)
    strategy_max_duration_seconds: int | None = Field(default=None, ge=1)


@router.get("/status")
async def profit_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    return await ProfitEngine(session, get_settings()).snapshot()


@router.post("/config")
async def update_profit_config(
    body: ProfitConfigUpdate,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    engine = ProfitEngine(session, get_settings())
    config = await engine._config()
    if body.partial_fraction is not None:
        config.partial_fraction = body.partial_fraction
    if body.max_quote_age_seconds is not None:
        config.max_quote_age_seconds = body.max_quote_age_seconds
    if body.strategy_max_duration_seconds is not None:
        config.strategy_max_duration_seconds = body.strategy_max_duration_seconds
    await session.commit()
    return {"config": (await engine.snapshot())["config"], "live_execution": False}
