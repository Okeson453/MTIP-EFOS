"""Persist MSE strategies, signals, regimes, and opportunity scores."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.chains import Chain
from mtip.db.models.mcie import TokenIntelligenceReport
from mtip.db.models.mse import MarketRegimeSnapshot, OpportunityScoreHistory
from mtip.db.models.trading import StrategySignal, TradingStrategy
from mtip.ingestion.persist import IngestionStore
from mtip.mse.catalog import strategy_definitions


def _decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


class MseStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.ingest = IngestionStore(session)

    async def chain(self, slug: str = "solana") -> Chain:
        return await self.ingest.chain(slug)

    async def ensure_strategies(self, settings: Settings) -> list[TradingStrategy]:
        rows: list[TradingStrategy] = []
        for definition in strategy_definitions(settings):
            existing = await self.session.scalar(
                select(TradingStrategy).where(
                    TradingStrategy.name == definition["name"],
                    TradingStrategy.version == definition["version"],
                )
            )
            if existing is None:
                existing = TradingStrategy(
                    name=definition["name"],
                    family=definition["family"],
                    version=definition["version"],
                    entry_rules=definition["entry_rules"],
                    exit_rules=definition["exit_rules"],
                    sizing_rules=definition["sizing_rules"],
                    risk_params=definition["risk_params"],
                    is_enabled=True,
                    market_regime="unknown",
                    evaluation_state="insufficient_sample",
                    performance_history={
                        "evaluation_state": "insufficient_sample",
                        "sample_size": 0,
                        "realized_pnl": None,
                    },
                )
                self.session.add(existing)
                await self.session.flush()
            else:
                existing.entry_rules = definition["entry_rules"]
                existing.exit_rules = definition["exit_rules"]
                existing.sizing_rules = definition["sizing_rules"]
                existing.risk_params = definition["risk_params"]
            rows.append(existing)
        return rows

    async def latest_signal(
        self, strategy_id: uuid.UUID, token_id: uuid.UUID
    ) -> StrategySignal | None:
        return await self.session.scalar(
            select(StrategySignal)
            .where(
                StrategySignal.strategy_id == strategy_id,
                StrategySignal.token_id == token_id,
            )
            .order_by(StrategySignal.emitted_at.desc())
            .limit(1)
        )

    async def emit_signal(
        self,
        *,
        strategy: TradingStrategy,
        token_id: uuid.UUID,
        direction: str,
        confidence: Decimal | None,
        payload: dict[str, Any],
        emitted_at: datetime | None = None,
    ) -> StrategySignal | None:
        latest = await self.latest_signal(strategy.id, token_id)
        fingerprint = {
            "direction": direction,
            "viable": payload.get("viable"),
            "entry": payload.get("entry"),
            "exit": payload.get("exit"),
            "reasons": payload.get("reasons"),
        }
        if latest is not None:
            previous = {
                "direction": latest.direction,
                "viable": (latest.payload or {}).get("viable"),
                "entry": (latest.payload or {}).get("entry"),
                "exit": (latest.payload or {}).get("exit"),
                "reasons": (latest.payload or {}).get("reasons"),
            }
            if previous == fingerprint:
                return None
        row = StrategySignal(
            emitted_at=emitted_at or utcnow(),
            strategy_id=strategy.id,
            token_id=token_id,
            direction=direction[:16],
            confidence=confidence,
            payload=payload,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def save_regime(
        self,
        *,
        chain_id: uuid.UUID,
        regime: str,
        confidence: Decimal | None,
        detail: dict[str, Any],
        observed_at: datetime | None = None,
    ) -> MarketRegimeSnapshot:
        row = MarketRegimeSnapshot(
            observed_at=observed_at or utcnow(),
            chain_id=chain_id,
            regime=regime,
            confidence=confidence,
            detail=detail,
            source="mse",
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def save_opportunity(
        self,
        report: TokenIntelligenceReport,
        *,
        score: Decimal | None,
        status: str,
        detail: dict[str, Any],
        scored_at: datetime | None = None,
    ) -> OpportunityScoreHistory:
        when = scored_at or utcnow()
        report.opportunity_score = score
        report.opportunity_status = status
        report.opportunity_detail = detail
        report.opportunity_scored_at = when
        history = OpportunityScoreHistory(
            scored_at=when,
            token_id=report.token_id,
            chain_id=report.chain_id,
            score=score,
            status=status,
            detail=detail,
        )
        self.session.add(history)
        await self.session.flush()
        return history

    async def update_strategy_evaluation(
        self,
        strategy: TradingStrategy,
        *,
        regime: str,
        evaluation: dict[str, Any],
        rank: int | None,
        evaluated_at: datetime | None = None,
    ) -> None:
        strategy.market_regime = regime
        strategy.evaluation_state = str(evaluation.get("evaluation_state") or "insufficient_sample")
        strategy.performance_history = evaluation
        strategy.comparison_rank = rank
        strategy.confidence_score = _decimal(evaluation.get("confidence_score"))
        strategy.last_evaluated_at = evaluated_at or utcnow()
        await self.session.flush()
