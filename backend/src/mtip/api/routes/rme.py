"""RME configuration, exposure, assessments, stops, signer status, and emergency controls."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import Principal, db_session, require_principal
from mtip.cache.redis import get_redis
from mtip.config import get_settings
from mtip.db.models.market import Token
from mtip.db.models.risk import (
    CapitalAllocation,
    ExitOptimizationEvent,
    RiskAssessment,
    RiskAuthorization,
    StopLossEvent,
    TrailingStopEvent,
)
from mtip.deployment.types import ACTIVATION_CONFIRMATION
from mtip.events.runtime import get_event_bus
from mtip.ingestion.publisher import IngestionPublisher
from mtip.rme.engine import RmeEngine
from mtip.rme.exposure import measure_exposure
from mtip.rme.persist import RmeStore
from mtip.security.audit import record_audit_event
from mtip.security.mfa import require_mfa_if_enrolled, verify_mfa_code
from mtip.security.rbac import Permission, RoleName, has_permission

router = APIRouter(prefix="/api/v1/rme", tags=["rme"])
HEARTBEAT_KEY = "mtip:rme:heartbeat"
SIGNER_HEARTBEAT_KEY = "mtip:signer:heartbeat"
SIGNER_READY_KEY = "mtip:signer:ready"


class RiskConfigUpdate(BaseModel):
    max_position_pct: str | None = None
    initial_stop_loss_pct: str | None = None
    trailing_activation_pct: str | None = None
    trailing_stop_pct: str | None = None
    max_daily_loss_pct: str | None = None
    max_drawdown_pct: str | None = None
    max_slippage_bps: int | None = Field(default=None, ge=1, le=5000)
    max_concurrent_positions: int | None = Field(default=None, ge=1, le=100)
    min_liquidity_usd: str | None = None
    max_chain_exposure_pct: str | None = None
    max_cluster_exposure_pct: str | None = None
    max_strategy_exposure_pct: str | None = None
    paper_capital_usd: str | None = None
    live_capital_usd: str | None = None
    emergency_policy: str | None = None
    order_failure_timeout_seconds: int | None = Field(default=None, ge=15, le=3600)
    mfa_code: str | None = Field(default=None, min_length=6, max_length=8)


class ModeRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1024)
    mfa_code: str | None = Field(default=None, min_length=6, max_length=8)
    confirmation: str | None = Field(default=None, max_length=64)
    scope: dict[str, object] | None = None


class SignProxyRequest(BaseModel):
    chain_slug: str
    key_id: str
    payload_hash: str
    unsigned_payload: str | None = None
    authorization_token: str
    idempotency_key: str
    nonce: str
    purpose: str = "trading"
    withdrawal: bool = False
    treasury: bool = False
    mfa_code: str | None = Field(default=None, min_length=6, max_length=8)
    proposal_id: str | None = None
    simulation_payload: str | None = None


def _engine(session: AsyncSession) -> RmeEngine:
    settings = get_settings()
    redis = get_redis()
    return RmeEngine(
        settings,
        session,
        IngestionPublisher(get_event_bus(), redis, producer="rme-api"),
        redis,
    )


def _require_owner(principal: Principal) -> None:
    if RoleName.OWNER.value not in principal.roles:
        raise HTTPException(status_code=403, detail="owner role required")


@router.get("/status")
async def rme_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    settings = get_settings()
    store = RmeStore(session)
    mode, config = await store.ensure_defaults(settings)
    await session.commit()
    limits = await store.load_limits(settings)
    snapshot = await measure_exposure(store, mode=mode.mode, limits=limits)
    counts = await store.counts()
    heartbeat_ok = await get_redis().get(HEARTBEAT_KEY) is not None
    signer_ready = await get_redis().get(SIGNER_READY_KEY)
    return {
        "phase": 8,
        "heartbeat_ok": heartbeat_ok,
        "mode": mode.mode,
        "previous_mode": mode.previous_mode,
        "live_activated_at": (
            mode.live_activated_at.isoformat() if mode.live_activated_at else None
        ),
        "emergency_triggered_at": (
            mode.emergency_triggered_at.isoformat() if mode.emergency_triggered_at else None
        ),
        "emergency_policy": mode.emergency_policy,
        "reason": mode.reason,
        "limits": limits.as_dict(),
        "exposure": snapshot.as_dict(),
        "counts": counts,
        "signer": {
            "enabled": settings.signer_enabled,
            "ready": signer_ready == "ready",
            "status": signer_ready or "not_ready",
            "heartbeat_ok": await get_redis().get(SIGNER_HEARTBEAT_KEY) is not None,
        },
        "new_entries_allowed": (
            mode.mode != "emergency_suspension" and snapshot.capital_usd is not None
        ),
        "note": (
            "Risk checks are deterministic and independent of AI agents. "
            "Missing capital, prices, or integrity never become fabricated exposure or PnL."
        ),
        "config_id": str(config.id),
    }


@router.get("/config")
async def rme_config(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    settings = get_settings()
    store = RmeStore(session)
    _mode, config = await store.ensure_defaults(settings)
    await session.commit()
    limits = await store.load_limits(settings)
    return {"profile": config.profile, "limits": limits.as_dict()}


@router.put("/config")
async def update_rme_config(
    body: RiskConfigUpdate,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    _require_owner(principal)
    settings = get_settings()
    await require_mfa_if_enrolled(
        session,
        settings=settings,
        redis=get_redis(),
        user=principal.user,
        code=body.mfa_code,
    )
    store = RmeStore(session)
    _mode, config = await store.ensure_defaults(settings)
    updates = body.model_dump(exclude_unset=True)
    updates.pop("mfa_code", None)
    for field, value in updates.items():
        if field == "emergency_policy":
            if value not in {"hold", "flatten"}:
                raise HTTPException(
                    status_code=400, detail="emergency_policy must be hold or flatten"
                )
            config.emergency_policy = value
            continue
        int_fields = {
            "max_slippage_bps",
            "max_concurrent_positions",
            "order_failure_timeout_seconds",
        }
        if field in int_fields:
            setattr(config, field, value)
            continue
        if field == "paper_capital_usd":
            config.paper_capital_usd = None if value in {None, ""} else _decimal(value)
            continue
        if field == "live_capital_usd":
            config.live_capital_usd = None if value in {None, ""} else _decimal(value)
            continue
        setattr(config, field, _decimal(value))
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="rme.config.updated",
        resource_type="risk_config",
        resource_id=str(config.id),
        payload=updates,
    )
    await session.commit()
    return {"profile": config.profile, "limits": (await store.load_limits(settings)).as_dict()}


@router.get("/exposure")
async def rme_exposure(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    settings = get_settings()
    store = RmeStore(session)
    mode, _config = await store.ensure_defaults(settings)
    await session.commit()
    limits = await store.load_limits(settings)
    snapshot = await measure_exposure(store, mode=mode.mode, limits=limits)
    return snapshot.as_dict()


@router.get("/assessments")
async def rme_assessments(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(RiskAssessment, Token)
            .outerjoin(Token, Token.id == RiskAssessment.token_id)
            .order_by(RiskAssessment.assessed_at.desc())
            .limit(limit)
        )
    ).all()
    assessments = [
        {
            "id": str(row.id),
            "proposal_id": str(row.proposal_id) if row.proposal_id else None,
            "token_id": str(row.token_id) if row.token_id else None,
            "symbol": token.symbol if token is not None else None,
            "address": token.address if token is not None else None,
            "phase": row.phase,
            "decision": row.decision,
            "reasons": row.reasons,
            "sized_usd": str(row.sized_usd) if row.sized_usd is not None else None,
            "deterministic": row.deterministic,
            "assessed_at": row.assessed_at.isoformat(),
        }
        for row, token in rows
    ]
    return {
        "assessments": assessments,
        "empty_reason": None
        if assessments
        else "No risk assessments are recorded yet. Placeholder decisions are never shown.",
    }


@router.get("/stops")
async def rme_stops(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    rows = (
        await session.scalars(
            select(StopLossEvent).order_by(StopLossEvent.triggered_at.desc()).limit(limit)
        )
    ).all()
    events = [
        {
            "id": str(row.id),
            "position_id": str(row.position_id),
            "triggered_at": row.triggered_at.isoformat(),
            "trigger_price_usd": (
                str(row.trigger_price_usd) if row.trigger_price_usd is not None else None
            ),
            "status": row.status,
            "details": row.details,
        }
        for row in rows
    ]
    return {
        "events": events,
        "empty_reason": None if events else "No stop-loss events are recorded.",
    }


@router.get("/exits")
async def rme_exits(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    rows = (
        await session.scalars(
            select(ExitOptimizationEvent)
            .order_by(ExitOptimizationEvent.observed_at.desc())
            .limit(limit)
        )
    ).all()
    allocations = (
        await session.scalars(
            select(CapitalAllocation).order_by(CapitalAllocation.observed_at.desc()).limit(limit)
        )
    ).all()
    return {
        "exits": [
            {
                "position_id": str(row.position_id),
                "action": row.action,
                "quantity": str(row.quantity) if row.quantity is not None else None,
                "reasons": row.reasons,
                "observed_at": row.observed_at.isoformat(),
            }
            for row in rows
        ],
        "allocations": [
            {
                "position_id": str(row.position_id),
                "allocated_usd": str(row.allocated_usd) if row.allocated_usd is not None else None,
                "recovered_usd": str(row.recovered_usd) if row.recovered_usd is not None else None,
                "status": row.status,
                "observed_at": row.observed_at.isoformat(),
            }
            for row in allocations
        ],
        "empty_reason": None
        if rows or allocations
        else "No exit optimizations or capital allocations are persisted yet.",
        "note": (
            "Partial exits use observed prices. Recovered capital is recorded only from fills. "
            "Live broadcast remains gated."
        ),
    }


@router.get("/trailing")
async def rme_trailing(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    rows = (
        await session.scalars(
            select(TrailingStopEvent).order_by(TrailingStopEvent.occurred_at.desc()).limit(limit)
        )
    ).all()
    events = [
        {
            "id": str(row.id),
            "position_id": str(row.position_id),
            "occurred_at": row.occurred_at.isoformat(),
            "event_type": row.event_type,
            "trail_pct": str(row.trail_pct) if row.trail_pct is not None else None,
            "high_water_mark_usd": (
                str(row.high_water_mark_usd) if row.high_water_mark_usd is not None else None
            ),
            "details": row.details,
        }
        for row in rows
    ]
    return {
        "events": events,
        "empty_reason": None if events else "No trailing-stop events are recorded.",
    }


@router.get("/mode")
async def rme_mode(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    settings = get_settings()
    store = RmeStore(session)
    mode, _config = await store.ensure_defaults(settings)
    await session.commit()
    return {
        "mode": mode.mode,
        "previous_mode": mode.previous_mode,
        "live_trading_enabled": settings.live_trading_enabled,
        "live_activated_at": (
            mode.live_activated_at.isoformat() if mode.live_activated_at else None
        ),
        "live_activated_by": mode.live_activated_by,
        "emergency_policy": mode.emergency_policy,
        "reason": mode.reason,
    }


@router.post("/mode/live")
async def activate_live(
    body: ModeRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.RISK_OVERRIDE)
    _require_owner(principal)
    if body.confirmation != ACTIVATION_CONFIRMATION:
        raise HTTPException(
            status_code=409,
            detail="live activation requires the deployment ceremony and confirmation phrase",
        )
    await verify_mfa_code(
        session,
        settings=get_settings(),
        redis=get_redis(),
        user=principal.user,
        code=body.mfa_code,
    )
    engine = _engine(session)
    try:
        mode = await engine.activate_live(actor=principal.user.email, reason=body.reason)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await session.commit()
    return {"mode": mode.mode, "live_activated_by": mode.live_activated_by}


@router.post("/mode/paper")
async def activate_paper(
    body: ModeRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.RISK_OVERRIDE)
    _require_owner(principal)
    engine = _engine(session)
    try:
        mode = await engine.activate_paper(actor=principal.user.email, reason=body.reason)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await session.commit()
    return {"mode": mode.mode}


@router.post("/emergency")
async def trigger_emergency(
    body: ModeRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.RISK_OVERRIDE)
    _require_owner(principal)
    from mtip.security.stepup import require_step_up

    await require_step_up(
        session,
        settings=get_settings(),
        redis=get_redis(),
        user=principal.user,
        auth_session=None,
        session_jti=principal.session_jti,
        mfa_code=body.mfa_code,
    )
    engine = _engine(session)
    mode = await engine.trigger_emergency(
        actor=principal.user.email,
        reason=body.reason,
        scope=body.scope,
    )
    await session.commit()
    return {
        "mode": mode.mode,
        "emergency_policy": mode.emergency_policy,
        "reason": mode.reason,
        "scope": mode.emergency_scope,
        "triggered_by": mode.emergency_triggered_by,
        "triggered_at": (
            mode.emergency_triggered_at.isoformat() if mode.emergency_triggered_at else None
        ),
    }


@router.post("/emergency/reset")
async def reset_emergency(
    body: ModeRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.RISK_OVERRIDE)
    _require_owner(principal)
    await require_mfa_if_enrolled(
        session,
        settings=get_settings(),
        redis=get_redis(),
        user=principal.user,
        code=body.mfa_code,
    )
    engine = _engine(session)
    try:
        mode = await engine.reset_emergency(actor=principal.user.email, reason=body.reason)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await session.commit()
    return {"mode": mode.mode}


@router.get("/signer")
async def signer_status() -> dict[str, Any]:
    settings = get_settings()
    redis = get_redis()
    ready = await redis.get(SIGNER_READY_KEY)
    heartbeat_ok = await redis.get(SIGNER_HEARTBEAT_KEY) is not None
    remote: dict[str, Any] | None = None
    if settings.signer_enabled:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(
                    f"{settings.signer_url.rstrip('/')}/status",
                    headers={
                        "X-MTIP-Signer-Token": settings.signer_internal_token.get_secret_value()
                    },
                )
                if response.status_code == 200:
                    remote = response.json()
        except httpx.HTTPError:
            remote = None
    return {
        "enabled": settings.signer_enabled,
        "heartbeat_ok": heartbeat_ok,
        "ready": ready == "ready",
        "status": ready or "not_ready",
        "remote": remote,
        "keys_exposed": False,
        "broadcasts_mainnet": False,
        "note": (
            "The API never loads private keys. Signing stays fail-closed until the "
            "isolated signer is enabled and a live key is configured."
        ),
    }


@router.post("/sign")
async def proxy_sign(
    body: SignProxyRequest,
    principal: Principal = Depends(require_principal),
    session: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    if RoleName.AGENT.value in principal.roles:
        raise HTTPException(status_code=403, detail="agents cannot sign transactions")
    principal.require(Permission.SIGNING)
    if RoleName.OWNER.value not in principal.roles:
        raise HTTPException(status_code=403, detail="owner role required")
    settings = get_settings()
    from mtip.security.stepup import require_step_up

    await require_step_up(
        session,
        settings=settings,
        redis=get_redis(),
        user=principal.user,
        auth_session=None,
        mfa_code=body.mfa_code,
        session_jti=principal.session_jti,
    )
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="rme.sign.requested",
        resource_type="signer",
        resource_id=body.key_id,
        payload={
            "chain_slug": body.chain_slug,
            "idempotency_key": body.idempotency_key,
            "purpose": body.purpose,
        },
    )
    await session.commit()
    if not settings.signer_enabled:
        raise HTTPException(status_code=409, detail="isolated signer is disabled")
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                f"{settings.signer_url.rstrip('/')}/sign",
                headers={"X-MTIP-Signer-Token": settings.signer_internal_token.get_secret_value()},
                json=body.model_dump(),
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail="isolated signer is unreachable") from exc
    if response.status_code >= 400:
        raise HTTPException(status_code=response.status_code, detail=response.text)
    payload = response.json()
    if not isinstance(payload, dict):
        raise HTTPException(status_code=502, detail="isolated signer returned an invalid payload")
    payload["broadcast"] = False
    return payload


@router.get("/authorizations")
async def rme_authorizations(
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    principal.require(Permission.TRADING_READ)
    rows = (
        await session.scalars(
            select(RiskAuthorization).order_by(RiskAuthorization.created_at.desc()).limit(limit)
        )
    ).all()
    return {
        "authorizations": [
            {
                "id": str(row.id),
                "proposal_id": str(row.proposal_id),
                "status": row.status,
                "expires_at": row.expires_at.isoformat(),
                "consumed_at": row.consumed_at.isoformat() if row.consumed_at else None,
            }
            for row in rows
        ]
    }


def _decimal(value: object) -> Decimal:
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise HTTPException(status_code=400, detail="invalid decimal value") from exc
    return parsed


def principal_has(principal: Principal, permission: Permission) -> bool:
    return has_permission(principal.roles, permission)
