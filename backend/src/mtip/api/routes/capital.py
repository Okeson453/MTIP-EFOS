"""Phase 9 portfolio accounting, performance, and reservation APIs."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import Principal, db_session, require_principal
from mtip.capital.engine import CapitalEngine
from mtip.config import get_settings
from mtip.security.audit import record_audit_event
from mtip.security.rbac import Permission

router = APIRouter(prefix="/api/v1/capital", tags=["capital"])


class CashflowRequest(BaseModel):
    idempotency_key: str
    kind: str
    amount_usd: Decimal
    book: str = "paper"
    chain: str | None = None
    wallet_address: str | None = None


class ReservationRequest(BaseModel):
    idempotency_key: str
    amount_usd: Decimal = Field(gt=0)
    strategy_id: str | None = None
    token: str | None = None


class ReleaseRequest(BaseModel):
    idempotency_key: str
    reason: str = "manual_release"


class CompoundingConfigRequest(BaseModel):
    confirmation: str
    enabled: bool | None = None
    reinvestment_fraction: Decimal | None = None
    daily_objective_pct: Decimal | None = None
    protected_reserve_usd: Decimal | None = None


@router.get("/status")
async def capital_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    return await CapitalEngine(session, get_settings()).snapshot()


@router.get("/portfolio")
async def portfolio_summary(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    snapshot = await capital_status(session)
    return {
        "accounting": snapshot.get("accounting") or {},
        "empty_reason": snapshot.get("empty_reason"),
        "authorizes_trade": False,
    }


@router.get("/daily")
async def daily_performance(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    snapshot = await capital_status(session)
    return {
        "daily": snapshot.get("daily") or {},
        "objective": (snapshot.get("daily") or {}).get("objective"),
        "empty_reason": snapshot.get("empty_reason"),
    }


@router.get("/pnl")
async def pnl_history(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    snapshot = await capital_status(session)
    accounting = snapshot.get("accounting") or {}
    daily = snapshot.get("daily") or {}
    return {
        "realized_net_pnl_usd": accounting.get("realized_net_pnl_usd"),
        "unrealized_pnl_usd": accounting.get("unrealized_pnl_usd"),
        "daily": daily,
        "unrealized_counted_as_realized": False,
    }


@router.get("/allocation")
async def allocation_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    snapshot = await capital_status(session)
    accounting = snapshot.get("accounting") or {}
    return {
        "available_trading_capital_usd": accounting.get("available_trading_capital_usd"),
        "reserved_capital_usd": accounting.get("reserved_capital_usd"),
        "compounded_capital_usd": accounting.get("compounded_capital_usd"),
        "protected_reserve_usd": accounting.get("protected_reserve_usd"),
        "authorizes_trade": False,
    }


@router.get("/exposure")
async def exposure_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    snapshot = await capital_status(session)
    accounting = snapshot.get("accounting") or {}
    return {
        "deployed_capital_usd": accounting.get("deployed_capital_usd"),
        "reserved_capital_usd": accounting.get("reserved_capital_usd"),
        "deviations": snapshot.get("deviations") or [],
        "reconciliation": accounting.get("reconciliation"),
    }


@router.get("/attribution")
async def attribution_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    snapshot = await capital_status(session)
    accounting = snapshot.get("accounting") or {}
    return {"attribution": accounting.get("attribution") or {}, "authorizes_trade": False}


@router.post("/cashflows")
async def create_cashflow(
    body: CashflowRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.RISK_OVERRIDE)
    result = await CapitalEngine(session, get_settings()).record_cashflow(
        idempotency_key=body.idempotency_key,
        kind=body.kind,
        amount_usd=body.amount_usd,
        book=body.book,
        chain=body.chain,
        wallet_address=body.wallet_address,
    )
    if not result.get("accepted"):
        raise HTTPException(status_code=400, detail=str(result.get("reason")))
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="capital.cashflow_recorded",
        resource_type="portfolio_cashflow",
        resource_id=body.idempotency_key,
        payload={"kind": body.kind, "trading_profit": False},
    )
    await session.commit()
    return result


@router.post("/reservations")
async def create_reservation(
    body: ReservationRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.RISK_OVERRIDE)
    result = await CapitalEngine(session, get_settings()).reserve(
        idempotency_key=body.idempotency_key,
        amount_usd=body.amount_usd,
        strategy_id=body.strategy_id,
        token=body.token,
    )
    if not result.get("allowed"):
        raise HTTPException(status_code=409, detail=str(result.get("reason")))
    await session.commit()
    return result


@router.post("/reservations/release")
async def release_reservation(
    body: ReleaseRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.RISK_OVERRIDE)
    result = await CapitalEngine(session, get_settings()).release(body.idempotency_key, body.reason)
    await session.commit()
    return result


@router.post("/compounding")
async def update_compounding(
    body: CompoundingConfigRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.RISK_OVERRIDE)
    if body.confirmation != "AUTHORIZE_COMPOUNDING_CONFIG":
        raise HTTPException(status_code=400, detail="compounding confirmation required")
    result = await CapitalEngine(session, get_settings()).update_config(
        enabled=body.enabled,
        reinvestment_fraction=body.reinvestment_fraction,
        daily_objective_pct=body.daily_objective_pct,
        protected_reserve_usd=body.protected_reserve_usd,
    )
    await session.commit()
    return result
