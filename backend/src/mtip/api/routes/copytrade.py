"""Authenticated copy-trading discovery, configuration, and history APIs."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import Principal, db_session, require_principal
from mtip.config import get_settings
from mtip.copytrade.engine import CopyTradeEngine
from mtip.security.rbac import Permission

router = APIRouter(prefix="/api/v1/copytrade", tags=["copytrade"])


class CopyConfigUpdate(BaseModel):
    enabled: bool | None = None
    mode: str | None = Field(default=None, pattern="^(direct|intelligent|consensus)$")
    sizing_mode: str | None = Field(default=None, pattern="^(fixed|percent|confidence|liquidity)$")
    max_signal_age_seconds: int | None = Field(default=None, ge=15, le=3600)
    max_entry_deviation: Decimal | None = Field(default=None, gt=0, le=1)
    max_allocation_pct: Decimal | None = Field(default=None, gt=0, le=1)
    fixed_allocation_usd: Decimal | None = None


@router.get("/status")
async def copytrade_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    return await CopyTradeEngine(session, get_settings()).snapshot()


@router.get("/wallets")
async def copytrade_wallets(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    payload = await CopyTradeEngine(session, get_settings()).snapshot()
    established = [row for row in payload["wallets"] if row["maturity"] == "established"]
    emerging = [row for row in payload["wallets"] if row["maturity"] == "emerging"]
    return {
        "wallets": payload["wallets"],
        "established": established,
        "emerging": emerging,
        "empty_reason": None
        if payload["wallets"]
        else "No copy-trading wallets have been evaluated from persisted evidence yet.",
    }


@router.get("/signals")
async def copytrade_signals(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    payload = await CopyTradeEngine(session, get_settings()).snapshot()
    return {"signals": payload["signals"], "orders": payload["orders"]}


@router.get("/positions")
async def copytrade_positions(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    payload = await CopyTradeEngine(session, get_settings()).snapshot()
    return {
        "positions": payload["positions"],
        "attributions": payload["attributions"],
        "live_execution": False,
        "note": payload["note"],
    }


@router.post("/config")
async def update_copy_config(
    body: CopyConfigUpdate,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    engine = CopyTradeEngine(session, get_settings())
    config = await engine._config()
    if body.enabled is not None:
        config.enabled = body.enabled
    if body.mode is not None:
        config.mode = body.mode
    if body.sizing_mode is not None:
        config.sizing_mode = body.sizing_mode
    if body.max_signal_age_seconds is not None:
        config.max_signal_age_seconds = body.max_signal_age_seconds
    if body.max_entry_deviation is not None:
        config.max_entry_deviation = body.max_entry_deviation
    if body.max_allocation_pct is not None:
        config.max_allocation_pct = body.max_allocation_pct
    if body.fixed_allocation_usd is not None:
        config.fixed_allocation_usd = body.fixed_allocation_usd
    await session.commit()
    return {"config": (await engine.snapshot())["config"], "live_execution": False}
