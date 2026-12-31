"""Persist MAE executions, decisions, heartbeats, cache, and proposals."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.core.time import utcnow
from mtip.db.models.agents import (
    AgentDecision,
    AgentExecution,
    AgentHeartbeat,
    GrokIntelligenceCache,
)
from mtip.db.models.infra import ProcessedEvent
from mtip.db.models.market import Token
from mtip.db.models.mcie import TokenIntelligenceReport
from mtip.db.models.trading import TradeProposal
from mtip.mae.types import AGENTS

STABLE_FACT_KEYS = (
    "token_id",
    "address",
    "symbol",
    "name",
    "mint_authority_revoked",
    "freeze_authority_revoked",
    "mcie_verdict",
    "mcie_risk",
    "liquidity_usd",
    "volume_60m_usd",
    "market_cap_usd",
    "holder_distribution",
    "security_assessment",
    "developer_reputation",
    "screening",
    "opportunity_score",
    "opportunity_status",
    "new_trades_eligible",
    "grok_available",
    "adversarial_high_risk",
    "consensus_action",
    "consensus_auto_trade",
    "predictive_direction",
    "predictive_influence_live",
    "selected_families",
    "lifecycle_stage",
    "pumpfun_lifecycle",
    "pumpfun_curve_progress",
    "pumpfun_complete",
    "pumpfun_creator",
    "specialist_contract_version",
    "specialist_authorizes_trade",
    "copy_signal_status",
    "phase8_authorizes_trade",
    "phase8_live_execution_authorized",
    "phase9_authorizes_trade",
)


def stable_facts(facts: dict[str, Any]) -> dict[str, Any]:
    return {key: facts.get(key) for key in STABLE_FACT_KEYS}


def facts_hash(facts: dict[str, Any]) -> str:
    encoded = json.dumps(stable_facts(facts), sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


class MaeStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def load_candidates(self, limit: int) -> list[tuple[TokenIntelligenceReport, Token]]:
        rows = (
            await self.session.execute(
                select(TokenIntelligenceReport, Token)
                .join(Token, Token.id == TokenIntelligenceReport.token_id)
                .order_by(TokenIntelligenceReport.assessed_at.desc())
                .limit(limit)
            )
        ).all()
        return [(report, token) for report, token in rows]

    async def load_token(self, token_id: uuid.UUID) -> tuple[TokenIntelligenceReport, Token] | None:
        row = (
            await self.session.execute(
                select(TokenIntelligenceReport, Token)
                .join(Token, Token.id == TokenIntelligenceReport.token_id)
                .where(Token.id == token_id)
            )
        ).first()
        if row is None:
            return None
        return row[0], row[1]

    async def load_token_by_address(
        self, address: str
    ) -> tuple[TokenIntelligenceReport, Token] | None:
        row = (
            await self.session.execute(
                select(TokenIntelligenceReport, Token)
                .join(Token, Token.id == TokenIntelligenceReport.token_id)
                .where(Token.address == address)
                .order_by(TokenIntelligenceReport.assessed_at.desc())
                .limit(1)
            )
        ).first()
        if row is None:
            return None
        return row[0], row[1]

    def facts_for(
        self,
        report: TokenIntelligenceReport,
        token: Token,
        *,
        integrity: dict[str, Any],
        grok_available: bool,
    ) -> dict[str, Any]:
        return {
            "token_id": str(token.id),
            "address": token.address,
            "symbol": token.symbol,
            "name": token.name,
            "mint_authority_revoked": token.mint_authority_revoked,
            "freeze_authority_revoked": token.freeze_authority_revoked,
            "mcie_verdict": report.verdict,
            "mcie_risk": report.risk_classification,
            "liquidity_usd": (
                str(report.liquidity_usd) if report.liquidity_usd is not None else None
            ),
            "volume_60m_usd": (
                str(report.volume_60m_usd) if report.volume_60m_usd is not None else None
            ),
            "market_cap_usd": (
                str(report.market_cap_usd) if report.market_cap_usd is not None else None
            ),
            "holder_distribution": report.holder_distribution or {},
            "security_assessment": report.security_assessment or {},
            "developer_reputation": report.developer_reputation or {},
            "screening": report.screening or {},
            "opportunity_score": (
                str(report.opportunity_score) if report.opportunity_score is not None else None
            ),
            "opportunity_status": report.opportunity_status,
            "opportunity_detail": report.opportunity_detail or {},
            "assessed_at": report.assessed_at.isoformat(),
            "integrity": integrity,
            "new_trades_eligible": bool(integrity.get("new_trades_eligible")),
            "grok_available": grok_available,
        }

    async def enrich_facts(self, facts: dict[str, Any], token_id: uuid.UUID) -> dict[str, Any]:
        from mtip.db.models.intel import (
            AdversarialAssessment,
            MomentumForecast,
            TokenLifecycleAssessment,
            WalletConsensusSignal,
        )
        from mtip.db.models.trading import StrategySelection

        enriched = dict(facts)
        adversarial = await self.session.scalar(
            select(AdversarialAssessment).where(AdversarialAssessment.token_id == token_id)
        )
        consensus = await self.session.scalar(
            select(WalletConsensusSignal).where(WalletConsensusSignal.token_id == token_id)
        )
        forecast = await self.session.scalar(
            select(MomentumForecast).where(MomentumForecast.token_id == token_id)
        )
        lifecycle = await self.session.scalar(
            select(TokenLifecycleAssessment).where(TokenLifecycleAssessment.token_id == token_id)
        )
        selection = await self.session.scalar(
            select(StrategySelection).where(StrategySelection.token_id == token_id)
        )
        enriched["adversarial_high_risk"] = (
            bool(adversarial.high_risk) if adversarial is not None else None
        )
        enriched["consensus_action"] = consensus.action if consensus is not None else None
        enriched["consensus_auto_trade"] = (
            bool(consensus.auto_trade) if consensus is not None else False
        )
        enriched["predictive_direction"] = forecast.direction if forecast is not None else None
        enriched["predictive_influence_live"] = (
            bool(forecast.influence_live) if forecast is not None else False
        )
        enriched["lifecycle_stage"] = lifecycle.stage if lifecycle is not None else None
        enriched["selected_families"] = (
            list(selection.selected_families) if selection is not None else []
        )
        from mtip.db.models.pumpfun import PumpfunBondingCurve, PumpfunToken

        pump_token = await self.session.scalar(
            select(PumpfunToken).where(PumpfunToken.token_id == token_id)
        )
        if pump_token is None:
            token_row = await self.session.get(Token, token_id)
            if token_row is not None:
                pump_token = await self.session.scalar(
                    select(PumpfunToken).where(PumpfunToken.mint == token_row.address)
                )
        curve = None
        if pump_token is not None and pump_token.bonding_curve:
            curve = await self.session.scalar(
                select(PumpfunBondingCurve).where(
                    PumpfunBondingCurve.bonding_curve == pump_token.bonding_curve
                )
            )
        enriched["pumpfun_lifecycle"] = pump_token.lifecycle if pump_token is not None else None
        enriched["pumpfun_complete"] = pump_token.complete if pump_token is not None else None
        enriched["pumpfun_creator"] = pump_token.creator_wallet if pump_token is not None else None
        enriched["pumpfun_curve_progress"] = (
            str(curve.progress) if curve is not None and curve.progress is not None else None
        )
        from mtip.db.models.specialists import SpecialistOutput
        from mtip.intel.contract import CONTRACT_VERSION, MAE_ROUTING

        outputs = (
            await self.session.scalars(
                select(SpecialistOutput).where(
                    (SpecialistOutput.token_id == token_id) | (SpecialistOutput.token_id.is_(None))
                )
            )
        ).all()
        by_component = {
            row.component: {
                "result": row.result,
                "confidence": str(row.confidence) if row.confidence is not None else None,
                "data_freshness": row.data_freshness,
                "warnings": row.warnings,
                "recommended_next_action": row.recommended_next_action,
                "authorizes_trade": False,
            }
            for row in outputs
        }
        enriched["specialist_contract_version"] = CONTRACT_VERSION
        enriched["specialist_authorizes_trade"] = False
        enriched["specialist_outputs"] = by_component
        enriched["mae_specialist_routing"] = {
            agent: list(names) for agent, names in MAE_ROUTING.items()
        }
        from mtip.db.models.copytrade import CopySignal, TrackedCopyWallet

        copy_signal = await self.session.scalar(
            select(CopySignal)
            .where(CopySignal.token_id == token_id)
            .order_by(CopySignal.observed_at.desc())
            .limit(1)
        )
        enriched["copy_signal_status"] = copy_signal.status if copy_signal is not None else None
        enriched["copy_signal_mode"] = copy_signal.mode if copy_signal is not None else None
        if copy_signal is not None and copy_signal.source_wallet_id is not None:
            tracked = await self.session.scalar(
                select(TrackedCopyWallet).where(
                    TrackedCopyWallet.wallet_id == copy_signal.source_wallet_id
                )
            )
            enriched["copy_wallet_qualification"] = (
                tracked.qualification_status if tracked is not None else None
            )
        else:
            enriched["copy_wallet_qualification"] = None
        from mtip.db.models.momentum import MomentumContinuationAssessment

        continuation = await self.session.scalar(
            select(MomentumContinuationAssessment).where(
                MomentumContinuationAssessment.token_id == token_id
            )
        )
        enriched["momentum_continuation_classification"] = (
            continuation.classification if continuation is not None else None
        )
        enriched["momentum_continuation_action"] = (
            continuation.action if continuation is not None else None
        )
        enriched["momentum_continuation_confidence"] = (
            str(continuation.confidence)
            if continuation is not None and continuation.confidence is not None
            else None
        )
        enriched["momentum_authorizes_trade"] = False
        from mtip.db.models.predict import (
            LifecyclePrediction,
            MomentumIntelligenceScore,
            PredictiveSignal,
        )

        score = await self.session.scalar(
            select(MomentumIntelligenceScore).where(MomentumIntelligenceScore.token_id == token_id)
        )
        lifecycle_pred = await self.session.scalar(
            select(LifecyclePrediction).where(LifecyclePrediction.token_id == token_id)
        )
        signal = await self.session.scalar(
            select(PredictiveSignal)
            .where(PredictiveSignal.token_id == token_id)
            .order_by(PredictiveSignal.observed_at.desc())
            .limit(1)
        )
        mae: dict[str, Any] = {}
        if signal is not None and isinstance(signal.evidence, dict):
            mae = signal.evidence.get("mae") or {}
        enriched["phase6_momentum_score"] = str(score.score) if score and score.score else None
        enriched["phase6_lifecycle_stage"] = (
            lifecycle_pred.stage if lifecycle_pred is not None else None
        )
        enriched["phase6_prediction_confidence"] = (
            str(signal.confidence) if signal is not None and signal.confidence is not None else None
        )
        enriched["phase6_recommendation"] = signal.recommendation if signal is not None else None
        enriched["phase6_mae"] = mae
        enriched["phase6_influence_live"] = False
        enriched["phase6_authorizes_trade"] = False
        from mtip.db.models.tournament import StrategyRegistryEntry, TournamentEvaluation

        registry = (
            await self.session.scalars(
                select(StrategyRegistryEntry).where(
                    StrategyRegistryEntry.status.in_(("SHADOW", "PAPER", "APPROVED"))
                )
            )
        ).all()
        ranking = (
            await self.session.scalars(
                select(TournamentEvaluation)
                .order_by(TournamentEvaluation.observed_at.desc())
                .limit(10)
            )
        ).all()
        enriched["phase7_eligible_strategies"] = [str(row.strategy_id) for row in registry]
        enriched["phase7_tournament_ranks"] = [
            {"strategy_id": str(row.strategy_id), "rank": row.rank, "status": row.status}
            for row in ranking
        ]
        enriched["phase7_live_trading_enabled"] = False
        enriched["phase7_authorizes_trade"] = False
        from mtip.db.models.multichain import ChainExecutionReadiness, CrossChainOpportunity

        readiness = (
            await self.session.scalars(
                select(ChainExecutionReadiness).order_by(ChainExecutionReadiness.chain)
            )
        ).all()
        opportunities = (
            await self.session.scalars(
                select(CrossChainOpportunity)
                .order_by(CrossChainOpportunity.observed_at.desc())
                .limit(8)
            )
        ).all()
        enriched["phase8_readiness"] = [
            {
                "chain": row.chain,
                "ingestion": row.ingestion,
                "execution": row.execution,
                "live_execution_authorized": False,
            }
            for row in readiness
        ]
        enriched["phase8_opportunities"] = [
            {"chain": row.chain, "token": row.token, "confidence": str(row.confidence)}
            for row in opportunities
        ]
        enriched["phase8_authorizes_trade"] = False
        enriched["phase8_live_execution_authorized"] = False
        from mtip.db.models.capital import DailyPerformanceRecord, PortfolioAccountingSnapshot

        accounting = await self.session.scalar(
            select(PortfolioAccountingSnapshot)
            .order_by(PortfolioAccountingSnapshot.observed_at.desc())
            .limit(1)
        )
        daily = await self.session.scalar(
            select(DailyPerformanceRecord)
            .order_by(DailyPerformanceRecord.observed_at.desc())
            .limit(1)
        )
        enriched["phase9_available_capital_usd"] = (
            str(accounting.compounded_capital_usd)
            if accounting is not None and accounting.compounded_capital_usd is not None
            else None
        )
        enriched["phase9_realized_pnl_usd"] = (
            str(accounting.realized_net_pnl_usd)
            if accounting is not None and accounting.realized_net_pnl_usd is not None
            else None
        )
        enriched["phase9_unrealized_pnl_usd"] = (
            str(accounting.unrealized_pnl_usd)
            if accounting is not None and accounting.unrealized_pnl_usd is not None
            else None
        )
        enriched["phase9_daily_return_pct"] = (
            str(daily.daily_net_return_pct)
            if daily is not None and daily.daily_net_return_pct is not None
            else None
        )
        enriched["phase9_authorizes_trade"] = False
        return enriched

    async def recent_same_hash(
        self, token_id: uuid.UUID, input_hash: str, *, reassess_seconds: int
    ) -> bool:
        cutoff = utcnow() - timedelta(seconds=reassess_seconds)
        existing = await self.session.scalar(
            select(AgentExecution.id)
            .where(
                AgentExecution.token_id == token_id,
                AgentExecution.agent_name == "logger",
                AgentExecution.input_hash == input_hash,
                AgentExecution.status == "succeeded",
                AgentExecution.finished_at.is_not(None),
                AgentExecution.finished_at >= cutoff,
            )
            .limit(1)
        )
        return existing is not None

    async def start_execution(
        self,
        *,
        agent_name: str,
        correlation_id: uuid.UUID,
        token_id: uuid.UUID | None,
        input_hash: str | None,
    ) -> AgentExecution:
        row = AgentExecution(
            agent_name=agent_name,
            correlation_id=correlation_id,
            status="running",
            started_at=utcnow(),
            token_id=token_id,
            input_hash=input_hash,
            provenance={},
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def finish_execution(
        self,
        execution: AgentExecution,
        *,
        status: str,
        decision: dict[str, Any],
        provenance: dict[str, Any],
        model_name: str | None,
        prompt_tokens: int | None,
        completion_tokens: int | None,
        cost_usd: Decimal | None,
        cache_hit: bool,
        used_fallback: bool,
        error: str | None = None,
    ) -> AgentDecision:
        execution.status = status
        execution.finished_at = utcnow()
        execution.error = error
        execution.model_name = model_name
        execution.prompt_tokens = prompt_tokens
        execution.completion_tokens = completion_tokens
        execution.cost_usd = cost_usd
        execution.cache_hit = cache_hit
        execution.used_fallback = used_fallback
        execution.provenance = provenance
        score = _decimal(decision.get("score"))
        record = AgentDecision(
            execution_id=execution.id,
            agent_name=execution.agent_name,
            decision=str(decision.get("decision") or "unknown")[:32],
            score=score,
            evidence={
                "payload": decision,
                "reasons": decision.get("reasons") or [],
            },
            schema_version="1",
            token_id=execution.token_id,
            correlation_id=execution.correlation_id,
            provenance=provenance,
            model_name=model_name,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost_usd=cost_usd,
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def upsert_heartbeat(
        self, agent_name: str, status: str, detail: dict[str, Any]
    ) -> AgentHeartbeat:
        row = await self.session.scalar(
            select(AgentHeartbeat).where(AgentHeartbeat.agent_name == agent_name)
        )
        now = utcnow()
        if row is None:
            row = AgentHeartbeat(
                agent_name=agent_name,
                status=status,
                last_seen_at=now,
                detail=detail,
            )
            self.session.add(row)
        else:
            row.status = status
            row.last_seen_at = now
            row.detail = detail
        await self.session.flush()
        return row

    async def cache_get(self, cache_key: str) -> GrokIntelligenceCache | None:
        row = await self.session.scalar(
            select(GrokIntelligenceCache).where(GrokIntelligenceCache.cache_key == cache_key)
        )
        if row is None:
            return None
        if row.expires_at is not None and row.expires_at < utcnow():
            return None
        return row

    async def cache_put(
        self,
        *,
        cache_key: str,
        agent_name: str,
        token_id: uuid.UUID | None,
        input_hash: str,
        model_name: str | None,
        response: dict[str, Any],
        ttl_seconds: int,
    ) -> None:
        row = await self.session.scalar(
            select(GrokIntelligenceCache).where(GrokIntelligenceCache.cache_key == cache_key)
        )
        expires = utcnow() + timedelta(seconds=ttl_seconds)
        if row is None:
            self.session.add(
                GrokIntelligenceCache(
                    cache_key=cache_key,
                    agent_name=agent_name,
                    token_id=token_id,
                    input_hash=input_hash,
                    model_name=model_name,
                    response=response,
                    expires_at=expires,
                )
            )
        else:
            row.agent_name = agent_name
            row.token_id = token_id
            row.input_hash = input_hash
            row.model_name = model_name
            row.response = response
            row.expires_at = expires
        await self.session.flush()

    async def create_proposal(
        self,
        *,
        correlation_id: uuid.UUID,
        token_id: uuid.UUID,
        analyst_score: Decimal | None,
        mode: str,
    ) -> TradeProposal:
        existing = await self.session.scalar(
            select(TradeProposal).where(
                TradeProposal.correlation_id == correlation_id,
                TradeProposal.token_id == token_id,
            )
        )
        if existing is not None:
            return existing
        row = TradeProposal(
            correlation_id=correlation_id,
            token_id=token_id,
            side="buy",
            size_usd=None,
            analyst_score=analyst_score,
            status="pending_risk",
            mode=mode if mode in {"paper", "live"} else "paper",
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def mark_processed(self, *, idempotency_key: str, event_id: uuid.UUID) -> bool:
        existing = await self.session.get(ProcessedEvent, idempotency_key)
        if existing is not None:
            return False
        self.session.add(
            ProcessedEvent(
                idempotency_key=idempotency_key[:128],
                event_id=event_id,
                consumer="mae",
            )
        )
        await self.session.flush()
        return True

    async def heartbeat_map(self) -> dict[str, AgentHeartbeat]:
        rows = (await self.session.scalars(select(AgentHeartbeat))).all()
        return {row.agent_name: row for row in rows}

    async def counts(self) -> dict[str, int]:
        row = (
            await self.session.execute(
                select(
                    select(func.count())
                    .select_from(AgentExecution)
                    .scalar_subquery()
                    .label("executions"),
                    select(func.count())
                    .select_from(AgentDecision)
                    .scalar_subquery()
                    .label("decisions"),
                    select(func.count())
                    .select_from(TradeProposal)
                    .scalar_subquery()
                    .label("proposals"),
                    select(func.count())
                    .select_from(AgentExecution)
                    .where(AgentExecution.used_fallback.is_(True))
                    .scalar_subquery()
                    .label("fallback"),
                )
            )
        ).one()
        return {
            "executions": int(row.executions or 0),
            "decisions": int(row.decisions or 0),
            "proposals": int(row.proposals or 0),
            "fallback_executions": int(row.fallback or 0),
        }

    async def cost_summary(self) -> dict[str, Any]:
        prompt = await self.session.scalar(select(func.sum(AgentExecution.prompt_tokens)))
        completion = await self.session.scalar(select(func.sum(AgentExecution.completion_tokens)))
        cost = await self.session.scalar(select(func.sum(AgentExecution.cost_usd)))
        tokens = await self.session.scalar(
            select(func.count(func.distinct(AgentExecution.token_id))).where(
                AgentExecution.token_id.is_not(None)
            )
        )
        proposals = await self.session.scalar(select(func.count()).select_from(TradeProposal))
        analyzed = int(tokens or 0)
        executed = 0
        prompt_tokens = int(prompt or 0)
        completion_tokens = int(completion or 0)
        cost_usd = str(cost) if cost is not None else None
        per_token = None
        if cost is not None and analyzed:
            per_token = str((Decimal(cost) / Decimal(analyzed)).quantize(Decimal("0.00000001")))
        return {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
            "cost_usd": cost_usd,
            "analyzed_tokens": analyzed,
            "trade_proposals": int(proposals or 0),
            "executed_trades": executed,
            "cost_per_analyzed_token": per_token,
            "cost_per_executed_trade": None,
            "cost_available": cost is not None,
        }


def cache_key(agent_name: str, token_id: uuid.UUID, input_hash: str) -> str:
    return f"{agent_name}:{token_id}:{input_hash}"[:128]


def ensure_known_agent(name: str) -> None:
    if name not in AGENTS:
        raise ValueError(f"unknown agent {name}")
