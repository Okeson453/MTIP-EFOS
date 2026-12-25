"""Live readiness, owner activation, controls, DLQ, RPC failover, and reconciliation."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import Principal, db_session, optional_principal, require_principal
from mtip.cache.redis import get_redis
from mtip.config import get_settings
from mtip.core.time import utcnow
from mtip.db.models.trading import TradingStrategy
from mtip.deployment.readiness import collect_readiness
from mtip.deployment.reliability import (
    inspect_dlq,
    replay_dlq,
    rpc_failover_status,
    run_reconciliation,
)
from mtip.deployment.store import DeploymentStore
from mtip.deployment.types import ACTIVATION_CONFIRMATION, DEPLOYMENT_NOTE
from mtip.events.runtime import get_event_bus
from mtip.ingestion.publisher import IngestionPublisher
from mtip.rme.engine import RmeEngine
from mtip.rme.persist import RmeStore
from mtip.security.audit import record_audit_event
from mtip.security.mfa import require_mfa_if_enrolled, verify_mfa_code
from mtip.security.rbac import Permission, RoleName

router = APIRouter(prefix="/api/v1/deployment", tags=["deployment"])


class ActivationRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1024)
    confirmation: str = Field(min_length=3, max_length=64)
    mfa_code: str = Field(min_length=6, max_length=8)


class ControlsUpdate(BaseModel):
    live_capital_usd: str | None = None
    paper_capital_usd: str | None = None
    emergency_policy: str | None = None
    supported_chains: list[str] | None = None
    strategy_enablement: dict[str, bool] | None = None
    mfa_code: str | None = Field(default=None, min_length=6, max_length=8)


class ReplayRequest(BaseModel):
    record_id: UUID
    mfa_code: str | None = Field(default=None, min_length=6, max_length=8)


def _require_owner(principal: Principal) -> None:
    if RoleName.OWNER.value not in principal.roles:
        raise HTTPException(status_code=403, detail="owner role required")


def _engine(session: AsyncSession) -> RmeEngine:
    settings = get_settings()
    redis = get_redis()
    return RmeEngine(
        settings,
        session,
        IngestionPublisher(get_event_bus(), redis, producer="deployment-api"),
        redis,
    )


def _decimal(value: str) -> Decimal:
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise HTTPException(status_code=400, detail="invalid decimal") from exc
    if parsed <= 0:
        raise HTTPException(status_code=400, detail="capital must be positive")
    return parsed


@router.get("/readiness")
async def deployment_readiness(
    session: AsyncSession = Depends(db_session),
    principal: Principal | None = Depends(optional_principal),
) -> dict[str, Any]:
    owner = principal.user if principal is not None else None
    payload = await collect_readiness(
        session,
        settings=get_settings(),
        redis=get_redis(),
        owner=owner,
    )
    await session.commit()
    return payload


@router.get("/status")
async def deployment_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    settings = get_settings()
    store = DeploymentStore(session)
    state = await store.ensure_defaults()
    rme = RmeStore(session)
    mode, config = await rme.ensure_defaults(settings)
    limits = await rme.load_limits(settings)
    latest = await store.latest_reconciliation()
    heartbeat_ok = await get_redis().get("mtip:deployment:heartbeat") is not None
    await session.commit()
    return {
        "phase": 15,
        "environment": settings.environment,
        "production": settings.is_production,
        "trading_mode": mode.mode,
        "paper_default": mode.mode == "paper" and not state.live_activation_confirmed,
        "live_trading_enabled": settings.live_trading_enabled,
        "live_activation_confirmed": state.live_activation_confirmed,
        "restart_policy": "unless-stopped",
        "graceful_shutdown": True,
        "automatic_resumption": True,
        "heartbeat_ok": heartbeat_ok,
        "rpc": rpc_failover_status(settings),
        "treasury": {
            "withdrawals_allowed": False,
            "treasury_signing_allowed": False,
            "treasury_separation_enforced": True,
        },
        "live_capital_usd": (
            str(limits.live_capital_usd) if limits.live_capital_usd is not None else None
        ),
        "paper_capital_usd": (
            str(limits.paper_capital_usd) if limits.paper_capital_usd is not None else None
        ),
        "emergency_policy": config.emergency_policy,
        "supported_chains": state.supported_chains,
        "last_reconciled_at": (
            state.last_reconciled_at.isoformat() if state.last_reconciled_at else None
        ),
        "last_reconciliation_balanced": latest.balanced if latest is not None else None,
        "note": DEPLOYMENT_NOTE,
    }


@router.post("/activate-live")
async def activate_live(
    body: ActivationRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.RISK_OVERRIDE)
    _require_owner(principal)
    if body.confirmation != ACTIVATION_CONFIRMATION:
        raise HTTPException(
            status_code=400,
            detail=f"confirmation must be {ACTIVATION_CONFIRMATION}",
        )
    settings = get_settings()
    redis = get_redis()
    await verify_mfa_code(
        session,
        settings=settings,
        redis=redis,
        user=principal.user,
        code=body.mfa_code,
    )
    readiness = await collect_readiness(
        session,
        settings=settings,
        redis=redis,
        owner=principal.user,
    )
    activation_blockers = [reason for reason in readiness["blocked_reasons"] if reason != "mfa"]
    if activation_blockers:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "live activation blocked by readiness gate",
                "blocked_reasons": activation_blockers,
            },
        )
    engine = _engine(session)
    try:
        mode = await engine.activate_live(actor=principal.user.email, reason=body.reason)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    store = DeploymentStore(session)
    state = await store.ensure_defaults()
    state.live_activation_confirmed = True
    state.live_activation_confirmed_at = utcnow()
    state.live_activation_confirmed_by = principal.user.email
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="deployment.live_activated",
        resource_type="deployment_state",
        resource_id="default",
        payload={"reason": body.reason, "mfa": True},
    )
    await session.commit()
    return {
        "mode": mode.mode,
        "live_activated_by": mode.live_activated_by,
        "autonomous": True,
        "per_trade_manual_approval": False,
    }


@router.put("/controls")
async def update_controls(
    body: ControlsUpdate,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    _require_owner(principal)
    settings = get_settings()
    from mtip.security.stepup import require_step_up

    await require_step_up(
        session,
        settings=settings,
        redis=get_redis(),
        user=principal.user,
        auth_session=None,
        session_jti=principal.session_jti,
        mfa_code=body.mfa_code,
    )
    rme = RmeStore(session)
    _mode, config = await rme.ensure_defaults(settings)
    store = DeploymentStore(session)
    state = await store.ensure_defaults()
    if body.live_capital_usd is not None:
        config.live_capital_usd = (
            None if body.live_capital_usd == "" else _decimal(body.live_capital_usd)
        )
    if body.paper_capital_usd is not None:
        config.paper_capital_usd = (
            None if body.paper_capital_usd == "" else _decimal(body.paper_capital_usd)
        )
    if body.emergency_policy is not None:
        if body.emergency_policy not in {"hold", "flatten"}:
            raise HTTPException(status_code=400, detail="emergency_policy must be hold or flatten")
        config.emergency_policy = body.emergency_policy
    if body.supported_chains is not None:
        chains = await store.enabled_chains()
        known = {chain.slug: chain for chain in chains}
        unknown = [slug for slug in body.supported_chains if slug not in known]
        if unknown:
            raise HTTPException(status_code=400, detail=f"unknown chains: {','.join(unknown)}")
        for chain in chains:
            chain.is_enabled = chain.slug in body.supported_chains
        state.supported_chains = list(body.supported_chains)
    if body.strategy_enablement:
        for strategy_id, enabled in body.strategy_enablement.items():
            row = await session.get(TradingStrategy, UUID(strategy_id))
            if row is None:
                raise HTTPException(status_code=404, detail="strategy not found")
            row.is_enabled = enabled
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="deployment.controls.updated",
        resource_type="deployment_state",
        resource_id="default",
        payload=body.model_dump(exclude_unset=True, exclude={"mfa_code"}),
    )
    await session.commit()
    return await deployment_status(session)


@router.get("/dlq")
async def deployment_dlq(
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.SYSTEM_READ)
    payload = await inspect_dlq(session, get_redis())
    await session.commit()
    return payload


@router.post("/dlq/replay")
async def deployment_dlq_replay(
    body: ReplayRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    _require_owner(principal)
    await require_mfa_if_enrolled(
        session,
        settings=get_settings(),
        redis=get_redis(),
        user=principal.user,
        code=body.mfa_code,
    )
    try:
        payload = await replay_dlq(session, bus=get_event_bus(), record_id=body.record_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="deployment.dlq.replayed",
        resource_type="dead_letter_record",
        resource_id=str(body.record_id),
        payload={"status": payload["status"]},
    )
    await session.commit()
    return payload


@router.get("/rpc")
async def deployment_rpc() -> dict[str, Any]:
    return rpc_failover_status(get_settings())


@router.post("/reconcile")
async def deployment_reconcile(
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.TRADING_READ)
    payload = await run_reconciliation(session)
    await session.commit()
    return payload


@router.get("/reconciliation")
async def deployment_reconciliation(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    store = DeploymentStore(session)
    latest = await store.latest_reconciliation()
    await session.commit()
    if latest is None:
        return {
            "run_id": None,
            "live_orders": 0,
            "receipts": 0,
            "balanced": None,
            "mismatches": [],
            "note": (
                "No reconciliation run has been recorded yet. "
                "POST /api/v1/deployment/reconcile records a ledger comparison."
            ),
            "ran_at": None,
            "chain_balances_available": False,
        }
    return {
        "run_id": str(latest.id),
        "live_orders": latest.live_orders,
        "receipts": latest.receipts,
        "balanced": latest.balanced,
        "mismatches": latest.mismatches,
        "note": latest.note,
        "ran_at": latest.ran_at.isoformat(),
        "chain_balances_available": False,
    }
