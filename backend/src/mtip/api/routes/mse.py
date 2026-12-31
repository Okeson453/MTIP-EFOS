"""MSE strategy management, regime, signals, comparison, and opportunity scores."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import Principal, db_session, require_principal
from mtip.cache.redis import get_redis
from mtip.config import get_settings
from mtip.db.models.chains import Chain
from mtip.db.models.market import Token
from mtip.db.models.mcie import TokenIntelligenceReport
from mtip.db.models.mse import MarketRegimeSnapshot, OpportunityScoreHistory
from mtip.db.models.trading import StrategySignal, TradingStrategy
from mtip.mse.persist import MseStore
from mtip.mse.types import FOLLOW_THROUGH_NOTE
from mtip.security.audit import record_audit_event
from mtip.security.rbac import Permission, RoleName

router = APIRouter(prefix="/api/v1/mse", tags=["mse"])


class StrategyUpdate(BaseModel):
    is_enabled: bool


class LivePromotionRequest(BaseModel):
    confirmation: str


def _strategy_payload(row: TradingStrategy) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "name": row.name,
        "family": row.family,
        "version": row.version,
        "is_enabled": row.is_enabled,
        "entry_rules": row.entry_rules,
        "exit_rules": row.exit_rules,
        "sizing_rules": row.sizing_rules,
        "risk_params": row.risk_params,
        "confidence_score": str(row.confidence_score) if row.confidence_score is not None else None,
        "market_regime": row.market_regime,
        "performance_history": row.performance_history,
        "evaluation_state": row.evaluation_state,
        "comparison_rank": row.comparison_rank,
        "last_evaluated_at": (
            row.last_evaluated_at.isoformat() if row.last_evaluated_at is not None else None
        ),
        "realized_pnl": None,
    }


@router.get("/status")
async def mse_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    settings = get_settings()
    redis = get_redis()
    heartbeat_ok = await redis.get("mtip:mse:heartbeat") is not None
    store = MseStore(session)
    await store.ensure_strategies(settings)
    await session.commit()
    strategy_count = await session.scalar(select(func.count()).select_from(TradingStrategy))
    signal_count = await session.scalar(select(func.count()).select_from(StrategySignal))
    scored = await session.scalar(
        select(func.count())
        .select_from(TokenIntelligenceReport)
        .where(TokenIntelligenceReport.opportunity_status == "scored")
    )
    blocked = await session.scalar(
        select(func.count())
        .select_from(TokenIntelligenceReport)
        .where(TokenIntelligenceReport.opportunity_status == "blocked")
    )
    latest_regime = await session.scalar(
        select(MarketRegimeSnapshot).order_by(MarketRegimeSnapshot.observed_at.desc()).limit(1)
    )
    return {
        "phase": 6,
        "enabled": settings.mse_enabled,
        "heartbeat_ok": heartbeat_ok,
        "strategies": int(strategy_count or 0),
        "signals": int(signal_count or 0),
        "opportunity_scored": int(scored or 0),
        "opportunity_blocked": int(blocked or 0),
        "regime": latest_regime.regime if latest_regime is not None else "unknown",
        "regime_observed_at": (
            latest_regime.observed_at.isoformat() if latest_regime is not None else None
        ),
        "note": FOLLOW_THROUGH_NOTE,
    }


@router.get("/strategies")
async def list_strategies(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    store = MseStore(session)
    await store.ensure_strategies(get_settings())
    await session.commit()
    rows = (
        await session.scalars(
            select(TradingStrategy).order_by(TradingStrategy.family, TradingStrategy.name)
        )
    ).all()
    return {
        "strategies": [_strategy_payload(row) for row in rows],
        "count": len(rows),
        "empty_reason": None if rows else "No strategies have been registered yet.",
    }


@router.get("/strategies/{strategy_id}")
async def get_strategy(
    strategy_id: UUID,
    session: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    row = await session.get(TradingStrategy, strategy_id)
    if row is None:
        raise HTTPException(status_code=404, detail="strategy not found")
    return _strategy_payload(row)


@router.patch("/strategies/{strategy_id}")
async def update_strategy(
    strategy_id: UUID,
    body: StrategyUpdate,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    row = await session.get(TradingStrategy, strategy_id)
    if row is None:
        raise HTTPException(status_code=404, detail="strategy not found")
    row.is_enabled = body.is_enabled
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="mse.strategy.updated",
        resource_type="trading_strategy",
        resource_id=str(row.id),
        payload={"is_enabled": body.is_enabled, "name": row.name},
    )
    await session.commit()
    return _strategy_payload(row)


@router.get("/signals")
async def list_signals(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
    family: str | None = Query(default=None),
) -> dict[str, Any]:
    stmt = (
        select(StrategySignal, TradingStrategy, Token, Chain.slug)
        .join(TradingStrategy, TradingStrategy.id == StrategySignal.strategy_id)
        .outerjoin(Token, Token.id == StrategySignal.token_id)
        .outerjoin(Chain, Chain.id == Token.chain_id)
        .order_by(StrategySignal.emitted_at.desc())
        .limit(limit)
    )
    if family:
        stmt = stmt.where(TradingStrategy.family == family)
    rows = (await session.execute(stmt)).all()
    items = []
    for signal, strategy, token, slug in rows:
        items.append(
            {
                "id": str(signal.id),
                "emitted_at": signal.emitted_at.isoformat(),
                "strategy_id": str(strategy.id),
                "strategy": strategy.name,
                "family": strategy.family,
                "token_id": str(token.id) if token is not None else None,
                "chain": slug,
                "address": token.address if token is not None else None,
                "symbol": token.symbol if token is not None else None,
                "direction": signal.direction,
                "confidence": str(signal.confidence) if signal.confidence is not None else None,
                "payload": signal.payload,
            }
        )
    return {
        "signals": items,
        "count": len(items),
        "empty_reason": None
        if items
        else (
            "No strategy signals have been persisted yet. Smart-money signals require "
            "complete realized-profitable wallets. Opportunity scores stay blocked when "
            "MCIE security or market-data integrity fails."
        ),
    }


@router.get("/selection")
async def strategy_selection(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    from mtip.db.models.trading import StrategySelection

    rows = (
        await session.scalars(
            select(StrategySelection).order_by(StrategySelection.observed_at.desc()).limit(50)
        )
    ).all()
    return {
        "selections": [
            {
                "token_id": str(row.token_id),
                "regime": row.regime,
                "selected_families": row.selected_families,
                "blocked_families": row.blocked_families,
                "short_supported": row.short_supported,
                "reasons": row.reasons,
                "observed_at": row.observed_at.isoformat(),
            }
            for row in rows
        ],
        "empty_reason": None
        if rows
        else "No regime-based strategy selections have been persisted yet.",
        "note": (
            "Strategies are selected from the current regime. Short families stay blocked "
            "on spot venues that do not support short exposure."
        ),
    }


@router.get("/regime")
async def current_regime(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    latest = await session.scalar(
        select(MarketRegimeSnapshot).order_by(MarketRegimeSnapshot.observed_at.desc()).limit(1)
    )
    history = (
        await session.scalars(
            select(MarketRegimeSnapshot).order_by(MarketRegimeSnapshot.observed_at.desc()).limit(24)
        )
    ).all()
    if latest is None:
        return {
            "regime": "unknown",
            "confidence": None,
            "observed_at": None,
            "detail": {"reason": "no regime snapshot has been persisted yet"},
            "history": [],
        }
    return {
        "regime": latest.regime,
        "confidence": str(latest.confidence) if latest.confidence is not None else None,
        "observed_at": latest.observed_at.isoformat(),
        "detail": latest.detail,
        "history": [
            {
                "regime": row.regime,
                "confidence": str(row.confidence) if row.confidence is not None else None,
                "observed_at": row.observed_at.isoformat(),
            }
            for row in history
        ],
    }


@router.get("/opportunities")
async def list_opportunities(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(TokenIntelligenceReport, Token, Chain.slug)
            .join(Token, Token.id == TokenIntelligenceReport.token_id)
            .join(Chain, Chain.id == TokenIntelligenceReport.chain_id)
            .order_by(TokenIntelligenceReport.opportunity_scored_at.desc().nulls_last())
            .limit(limit)
        )
    ).all()
    items = []
    for report, token, slug in rows:
        items.append(
            {
                "token_id": str(token.id),
                "chain": slug,
                "address": token.address,
                "symbol": token.symbol,
                "name": token.name,
                "verdict": report.verdict,
                "opportunity_score": (
                    str(report.opportunity_score) if report.opportunity_score is not None else None
                ),
                "opportunity_status": report.opportunity_status,
                "opportunity_detail": report.opportunity_detail,
                "opportunity_scored_at": (
                    report.opportunity_scored_at.isoformat()
                    if report.opportunity_scored_at is not None
                    else None
                ),
            }
        )
    scored = [item for item in items if item["opportunity_status"] == "scored"]
    return {
        "opportunities": items,
        "count": len(items),
        "scored": len(scored),
        "empty_reason": None
        if items
        else "No MCIE reports are available for opportunity scoring yet.",
        "note": (
            "Opportunity scores are null and blocked whenever MCIE security or "
            "market-data integrity checks fail."
        ),
    }


@router.get("/tournament")
async def strategy_tournament(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    from mtip.db.models.trading import StrategyTournamentRun

    rows = (
        await session.execute(
            select(StrategyTournamentRun, TradingStrategy)
            .join(TradingStrategy, TradingStrategy.id == StrategyTournamentRun.strategy_id)
            .order_by(StrategyTournamentRun.observed_at.desc())
            .limit(50)
        )
    ).all()
    return {
        "runs": [
            {
                "strategy_id": str(row.strategy_id),
                "strategy": strategy.name,
                "stage": row.stage,
                "paper_eligible": row.paper_eligible,
                "live_authorized": row.live_authorized,
                "degraded": row.degraded,
                "suspended": row.suspended,
                "evidence": row.evidence,
                "observed_at": row.observed_at.isoformat(),
            }
            for row, strategy in rows
        ],
        "empty_reason": None if rows else "No strategy tournament runs have been persisted yet.",
        "note": (
            "Tournament promotion can make a strategy paper-eligible. Live promotion requires "
            "explicit authorization and never rewrites risk limits."
        ),
    }


@router.post("/strategies/{strategy_id}/promote-live")
async def promote_strategy_live(
    strategy_id: UUID,
    body: LivePromotionRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.RISK_OVERRIDE)
    if RoleName.OWNER.value not in principal.roles:
        raise HTTPException(status_code=403, detail="owner role required")
    if body.confirmation != "AUTHORIZE_LIVE_PROMOTION":
        raise HTTPException(status_code=400, detail="live promotion confirmation required")
    row = await session.get(TradingStrategy, strategy_id)
    if row is None:
        raise HTTPException(status_code=404, detail="strategy not found")
    tournament = (row.performance_history or {}).get("tournament") or {}
    if not tournament.get("paper_eligible"):
        raise HTTPException(status_code=409, detail="strategy is not paper-eligible")
    history = dict(row.performance_history or {})
    history["live_promotion"] = {
        "authorized": True,
        "authorized_by": principal.user.email,
        "live_trading_enabled": False,
    }
    row.performance_history = history
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="mse.strategy.live_promotion_authorized",
        resource_type="trading_strategy",
        resource_id=str(row.id),
        payload={"live_trading_enabled": False},
    )
    await session.commit()
    return {
        "strategy_id": str(row.id),
        "live_authorized": True,
        "live_trading_enabled": False,
        "note": "Authorization does not enable live trading or bypass RME.",
    }


@router.get("/comparison")
async def strategy_comparison(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    store = MseStore(session)
    await store.ensure_strategies(get_settings())
    await session.commit()
    rows = (await session.scalars(select(TradingStrategy).order_by(TradingStrategy.family))).all()
    items = [_strategy_payload(row) for row in rows]
    validated = [item for item in items if item["evaluation_state"] == "validated"]
    return {
        "strategies": items,
        "validated": len(validated),
        "insufficient_sample": len(items) - len(validated),
        "note": FOLLOW_THROUGH_NOTE,
        "guardrail": (
            "Strategies are never promoted or demoted from a small sample of recent "
            "wins or losses. Insufficient-sample states stay separate from validated ranks."
        ),
    }


@router.get("/opportunities/{token_id}")
async def get_opportunity(
    token_id: UUID, session: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    row = (
        await session.execute(
            select(TokenIntelligenceReport, Token, Chain.slug)
            .join(Token, Token.id == TokenIntelligenceReport.token_id)
            .join(Chain, Chain.id == TokenIntelligenceReport.chain_id)
            .where(Token.id == token_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="opportunity not found")
    report, token, slug = row
    return {
        "token_id": str(token.id),
        "chain": slug,
        "address": token.address,
        "symbol": token.symbol,
        "name": token.name,
        "verdict": report.verdict,
        "opportunity_score": (
            str(report.opportunity_score) if report.opportunity_score is not None else None
        ),
        "opportunity_status": report.opportunity_status,
        "opportunity_detail": report.opportunity_detail,
        "opportunity_scored_at": (
            report.opportunity_scored_at.isoformat()
            if report.opportunity_scored_at is not None
            else None
        ),
    }


@router.get("/opportunities/{token_id}/history")
async def opportunity_history(
    token_id: UUID,
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    rows = (
        await session.scalars(
            select(OpportunityScoreHistory)
            .where(OpportunityScoreHistory.token_id == token_id)
            .order_by(OpportunityScoreHistory.scored_at.desc())
            .limit(limit)
        )
    ).all()
    return {
        "history": [
            {
                "scored_at": row.scored_at.isoformat(),
                "score": str(row.score) if row.score is not None else None,
                "status": row.status,
                "detail": row.detail,
            }
            for row in rows
        ]
    }
