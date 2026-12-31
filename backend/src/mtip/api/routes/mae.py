"""MAE agent status, heartbeats, executions, provenance, costs, and proposals."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import Principal, db_session, require_principal
from mtip.cache.redis import get_redis
from mtip.config import get_settings
from mtip.core.subsystems import AGENT_HANDOFF
from mtip.db.models.agents import AgentDecision, AgentExecution, AgentHeartbeat
from mtip.db.models.market import Token
from mtip.db.models.trading import TradeProposal
from mtip.events.runtime import get_event_bus
from mtip.ingestion.publisher import IngestionPublisher
from mtip.mae.orchestrator import MaeOrchestrator
from mtip.mae.persist import MaeStore
from mtip.mae.types import AGENT_PERMISSIONS
from mtip.security.audit import record_audit_event
from mtip.security.rbac import Permission, has_permission

router = APIRouter(prefix="/api/v1", tags=["mae"])
HEARTBEAT_KEY = "mtip:mae:heartbeat"


async def agent_status_payload(session: AsyncSession) -> dict[str, Any]:
    settings = get_settings()
    store = MaeStore(session)
    heartbeats = await store.heartbeat_map()
    counts = await store.counts()
    costs = await store.cost_summary()
    heartbeat_ok = await get_redis().get(HEARTBEAT_KEY) is not None
    grok_configured = settings.grok_configured
    agents = []
    for name in AGENT_HANDOFF:
        row = heartbeats.get(name)
        if row is None:
            status = "idle"
            last_seen = None
            detail: dict[str, Any] = {}
        else:
            status = row.status
            last_seen = row.last_seen_at.isoformat()
            detail = row.detail or {}
        agents.append(
            {
                "name": name,
                "status": status,
                "phase": 7,
                "permissions": sorted(AGENT_PERMISSIONS[name]),
                "last_seen_at": last_seen,
                "detail": detail,
            }
        )
    runtime = "idle"
    if heartbeats:
        runtime = next(iter(heartbeats.values())).status
    if not grok_configured and runtime in {"idle", "running"}:
        runtime = "degraded_no_xai_key" if heartbeats else "idle"
    empty_reason = None
    if counts["decisions"] == 0:
        empty_reason = (
            "No agent decisions are persisted yet. Placeholder or fabricated "
            "agent outputs are never shown."
        )
    return {
        "phase": 7,
        "runtime_status": runtime,
        "heartbeat_ok": heartbeat_ok,
        "grok_configured": grok_configured,
        "agents": agents,
        "handoff": list(AGENT_HANDOFF),
        "counts": counts,
        "costs": costs,
        "empty_reason": empty_reason,
        "note": (
            "When the xAI key is unset or Grok is unavailable, monitoring continues "
            "with deterministic fallback and new trade proposals stay suspended."
        ),
    }


@router.get("/agents/status")
async def agent_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    return await agent_status_payload(session)


@router.get("/mae/status")
async def mae_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    return await agent_status_payload(session)


@router.get("/mae/heartbeats")
async def mae_heartbeats(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    rows = (await session.scalars(select(AgentHeartbeat).order_by(AgentHeartbeat.agent_name))).all()
    return {
        "heartbeats": [
            {
                "agent_name": row.agent_name,
                "status": row.status,
                "last_seen_at": row.last_seen_at.isoformat(),
                "detail": row.detail,
            }
            for row in rows
        ],
        "empty_reason": None
        if rows
        else "MAE heartbeats appear after the worker completes a cycle.",
    }


@router.get("/mae/executions")
async def mae_executions(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
    agent: str | None = None,
) -> dict[str, Any]:
    stmt = (
        select(AgentExecution, Token)
        .outerjoin(Token, Token.id == AgentExecution.token_id)
        .order_by(AgentExecution.created_at.desc())
        .limit(limit)
    )
    if agent:
        stmt = stmt.where(AgentExecution.agent_name == agent)
    rows = (await session.execute(stmt)).all()
    return {
        "executions": [_execution_payload(row, token) for row, token in rows],
        "count": len(rows),
        "empty_reason": None if rows else "No agent executions have been persisted yet.",
    }


@router.get("/mae/decisions")
async def mae_decisions(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
    agent: str | None = None,
    token_id: UUID | None = None,
) -> dict[str, Any]:
    stmt = (
        select(AgentDecision, Token)
        .outerjoin(Token, Token.id == AgentDecision.token_id)
        .order_by(AgentDecision.created_at.desc())
        .limit(limit)
    )
    if agent:
        stmt = stmt.where(AgentDecision.agent_name == agent)
    if token_id:
        stmt = stmt.where(AgentDecision.token_id == token_id)
    rows = (await session.execute(stmt)).all()
    return {
        "decisions": [_decision_payload(row, token) for row, token in rows],
        "count": len(rows),
        "empty_reason": None if rows else "No agent decisions have been persisted yet.",
    }


@router.get("/mae/decisions/{decision_id}")
async def mae_decision_detail(
    decision_id: UUID, session: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    loaded = (
        await session.execute(
            select(AgentDecision, Token)
            .outerjoin(Token, Token.id == AgentDecision.token_id)
            .where(AgentDecision.id == decision_id)
        )
    ).first()
    if loaded is None:
        raise HTTPException(status_code=404, detail="decision not found")
    row, token = loaded
    return _decision_payload(row, token)


@router.get("/mae/challenges")
async def mae_challenges(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    from mtip.db.models.agents import DecisionCheckerReview

    rows = (
        await session.scalars(
            select(DecisionCheckerReview)
            .order_by(DecisionCheckerReview.observed_at.desc())
            .limit(limit)
        )
    ).all()
    return {
        "challenges": [
            {
                "token_id": str(row.token_id),
                "allow": row.allow,
                "reasons": row.reasons,
                "observed_at": row.observed_at.isoformat(),
            }
            for row in rows
        ],
        "empty_reason": None if rows else "No Decision Checker reviews have been persisted yet.",
        "note": (
            "The Decision Checker challenges the six-agent handoff. It cannot sign, "
            "authorize risk, or create a proposal by itself."
        ),
    }


@router.get("/mae/proposals")
async def mae_proposals(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(TradeProposal, Token)
            .join(Token, Token.id == TradeProposal.token_id)
            .order_by(TradeProposal.created_at.desc())
            .limit(limit)
        )
    ).all()
    items = []
    for proposal, token in rows:
        items.append(
            {
                "id": str(proposal.id),
                "correlation_id": str(proposal.correlation_id),
                "token_id": str(proposal.token_id),
                "symbol": token.symbol,
                "address": token.address,
                "side": proposal.side,
                "size_usd": str(proposal.size_usd) if proposal.size_usd is not None else None,
                "analyst_score": (
                    str(proposal.analyst_score) if proposal.analyst_score is not None else None
                ),
                "status": proposal.status,
                "mode": proposal.mode,
                "created_at": proposal.created_at.isoformat(),
            }
        )
    return {
        "proposals": items,
        "count": len(items),
        "empty_reason": None
        if items
        else (
            "No trade proposals are recorded. New proposals stay suspended when "
            "Grok intelligence or risk authorization is unavailable. "
            "Suspended proposals are not fabricated. Live broadcast stays blocked in paper mode."
        ),
    }


@router.get("/mae/costs")
async def mae_costs(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    store = MaeStore(session)
    summary = await store.cost_summary()
    by_agent = (
        await session.execute(
            select(
                AgentExecution.agent_name,
                func.count(),
                func.sum(AgentExecution.prompt_tokens),
                func.sum(AgentExecution.completion_tokens),
                func.sum(AgentExecution.cost_usd),
            ).group_by(AgentExecution.agent_name)
        )
    ).all()
    summary["by_agent"] = [
        {
            "agent": name,
            "executions": int(count or 0),
            "prompt_tokens": int(prompt or 0),
            "completion_tokens": int(completion or 0),
            "cost_usd": str(cost) if cost is not None else None,
        }
        for name, count, prompt, completion, cost in by_agent
    ]
    return summary


@router.post("/mae/runs")
async def trigger_mae_run(
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    if not (
        principal_has(principal, Permission.AGENT_INVOKE)
        or principal_has(principal, Permission.CONFIG_WRITE)
    ):
        principal.require(Permission.AGENT_INVOKE)
    settings = get_settings()
    redis = get_redis()
    engine = MaeOrchestrator(
        settings,
        session,
        IngestionPublisher(get_event_bus(), redis, producer="mae-api"),
        redis,
    )
    summary = await engine.run_cycle()
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="mae.run.triggered",
        resource_type="mae",
        resource_id=summary.get("correlation_id"),
        payload=summary,
    )
    await session.commit()
    return summary


def principal_has(principal: Principal, permission: Permission) -> bool:
    return has_permission(principal.roles, permission)


def _execution_payload(row: AgentExecution, token: Token | None = None) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "agent_name": row.agent_name,
        "correlation_id": str(row.correlation_id),
        "status": row.status,
        "token_id": str(row.token_id) if row.token_id else None,
        "symbol": token.symbol if token is not None else None,
        "address": token.address if token is not None else None,
        "model_name": row.model_name,
        "prompt_tokens": row.prompt_tokens,
        "completion_tokens": row.completion_tokens,
        "cost_usd": str(row.cost_usd) if row.cost_usd is not None else None,
        "cache_hit": row.cache_hit,
        "used_fallback": row.used_fallback,
        "provenance": row.provenance,
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "finished_at": row.finished_at.isoformat() if row.finished_at else None,
        "error": row.error,
    }


def _decision_payload(row: AgentDecision, token: Token | None = None) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "execution_id": str(row.execution_id),
        "agent_name": row.agent_name,
        "decision": row.decision,
        "score": str(row.score) if row.score is not None else None,
        "evidence": row.evidence,
        "token_id": str(row.token_id) if row.token_id else None,
        "symbol": token.symbol if token is not None else None,
        "address": token.address if token is not None else None,
        "correlation_id": str(row.correlation_id) if row.correlation_id else None,
        "provenance": row.provenance,
        "model_name": row.model_name,
        "prompt_tokens": row.prompt_tokens,
        "completion_tokens": row.completion_tokens,
        "cost_usd": str(row.cost_usd) if row.cost_usd is not None else None,
        "created_at": row.created_at.isoformat(),
    }
