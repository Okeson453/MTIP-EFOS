"""Persist strategy registry, tournament evaluations, experiments, and allocations."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.research import HistoricalBacktest, PaperAccount, PaperTrade
from mtip.db.models.risk import RiskReservation
from mtip.db.models.tournament import (
    AllocationRecommendation,
    OptimizationExperiment,
    StrategyCapitalReservation,
    StrategyLifecycleEvent,
    StrategyRegistryEntry,
    StrategyVersionRecord,
    TournamentEvaluation,
)
from mtip.db.models.trading import StrategySelection, TradingStrategy
from mtip.mse.catalog import strategy_definitions
from mtip.mse.tournament import degradation, walk_forward
from mtip.tournament.engines import (
    MODEL_VERSION,
    allocate,
    diagnose_underperformance,
    equivalent_conditions,
    evaluate_performance,
    leakage_check,
    mae_payloads,
    optimize_parameters,
    promote,
    rank_strategies,
    register_strategy,
    reservation_allows,
    venue_allows_short,
)


class TournamentEngine:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    async def run_cycle(self) -> dict[str, Any]:
        now = utcnow()
        catalog = {item["name"]: item for item in strategy_definitions(self.settings)}
        strategies = (await self.session.scalars(select(TradingStrategy))).all()
        conditions = equivalent_conditions(
            dataset_id="persisted_paper_and_signal_window",
            start=None,
            end=now.isoformat(),
            fee_bps=0,
            slippage_bps=self.settings.max_slippage_bps,
        )
        evaluated: list[dict[str, Any]] = []
        for strategy in strategies:
            row = await self._sync_registry(strategy, catalog.get(strategy.name) or {}, now)
            evaluation = await self._evaluate(strategy, row, conditions, now)
            evaluated.append(evaluation)
        ranked = rank_strategies(evaluated)
        for item in ranked:
            stored = await self.session.scalar(
                select(TournamentEvaluation)
                .where(TournamentEvaluation.strategy_id == item["strategy_uuid"])
                .order_by(TournamentEvaluation.observed_at.desc())
                .limit(1)
            )
            if stored is not None:
                stored.rank = int(item["rank"])
        account = await self.session.scalar(
            select(PaperAccount).where(PaperAccount.profile == "default")
        )
        reserved = await self._active_reserved()
        allocation = allocate(
            ranked=ranked,
            available_capital=Decimal(account.cash_usd) if account and account.cash_usd else None,
            existing_exposure=reserved,
        )
        self.session.add(
            AllocationRecommendation(
                evidence=allocation,
                available_capital_usd=(
                    Decimal(account.cash_usd) if account and account.cash_usd is not None else None
                ),
                observed_at=now,
            )
        )
        await self.session.flush()
        return {
            "registered": len(strategies),
            "evaluated": len(ranked),
            "allocation_recommended": len(allocation.get("recommendations") or []),
            "live_trading_enabled": False,
            "authorizes_trade": False,
            "model_version": MODEL_VERSION,
        }

    async def _sync_registry(
        self,
        strategy: TradingStrategy,
        catalog: dict[str, Any],
        now: Any,
    ) -> StrategyRegistryEntry:
        definition = {
            "name": strategy.name,
            "family": strategy.family,
            "version": strategy.version,
            "entry_rules": strategy.entry_rules,
            "exit_rules": strategy.exit_rules,
            "sizing_rules": strategy.sizing_rules,
            "risk_params": strategy.risk_params,
            "required_market_data": ["price_usd", "liquidity_usd", "volume_60m_usd"],
            "supported_chains": ["solana"],
            "supported_venues": ["spot"],
        }
        registered = register_strategy(definition)
        existing = await self.session.scalar(
            select(StrategyRegistryEntry).where(StrategyRegistryEntry.strategy_id == strategy.id)
        )
        row = existing or StrategyRegistryEntry(
            strategy_id=strategy.id,
            name=strategy.name,
            category=strategy.family,
            status="DRAFT",
        )
        if existing is None or existing.version != strategy.version:
            self.session.add(
                StrategyVersionRecord(
                    strategy_id=strategy.id,
                    version=strategy.version,
                    definition=definition,
                    observed_at=now,
                )
            )
        row.name = strategy.name
        row.category = strategy.family
        row.version = strategy.version
        row.definition = {**definition, "registration": registered, "catalog": catalog}
        row.observed_at = now
        if existing is None:
            self.session.add(row)
            self.session.add(
                StrategyLifecycleEvent(
                    strategy_id=strategy.id,
                    from_status=None,
                    to_status="DRAFT",
                    evidence={"reason": "registered"},
                    observed_at=now,
                )
            )
        return row

    async def _evaluate(
        self,
        strategy: TradingStrategy,
        registry: StrategyRegistryEntry,
        conditions: dict[str, Any],
        now: Any,
    ) -> dict[str, Any]:
        selection = await self.session.scalar(select(StrategySelection).limit(1))
        short_supported = bool(selection.short_supported) if selection is not None else False
        venue = venue_allows_short(family=strategy.family, short_supported=short_supported)
        trades = (
            await self.session.scalars(
                select(PaperTrade).where(PaperTrade.strategy_id == strategy.id)
            )
        ).all()
        trade_rows = [
            {
                "status": "closed" if row.status == "filled" and row.side == "sell" else row.status,
                "pnl_usd": None,
                "fees_usd": row.fees_usd,
                "slippage_usd": None,
                "cashflow_type": "trade",
            }
            for row in trades
        ]
        backtest = await self.session.scalar(
            select(HistoricalBacktest)
            .where(HistoricalBacktest.strategy_id == strategy.id)
            .order_by(HistoricalBacktest.created_at.desc())
            .limit(1)
        )
        metrics = evaluate_performance(
            trade_rows,
            capital=Decimal("10000"),
            unrealized_pnl_usd=None,
            regime=strategy.market_regime,
        )
        if backtest is not None and isinstance(backtest.metrics, dict):
            metrics["backtest_metrics"] = backtest.metrics
            metrics["backtest_id"] = str(backtest.id)
        samples: list[dict[str, Any]] = []
        history = strategy.performance_history or {}
        tournament = history.get("tournament") or {}
        walk = tournament.get("walk_forward") or walk_forward(samples)
        decay = degradation(
            evaluation_state=strategy.evaluation_state,
            walk=walk if isinstance(walk, dict) else {"state": "insufficient_sample"},
        )
        sample_size = int((walk or {}).get("windows") and len(walk.get("windows") or []) or 0)
        if isinstance(walk, dict) and walk.get("windows"):
            sample_size = sum(int(window.get("sample_size") or 0) for window in walk["windows"])
        target = registry.status
        if registry.status == "DRAFT":
            moved = promote(
                current="DRAFT",
                target="BACKTESTING",
                sample_size=sample_size,
                walk_passed=False,
                oos_passed=False,
                live_authorized=False,
                risk_authorized=False,
            )
            if moved["allowed"]:
                await self._transition(registry, "BACKTESTING", moved, now)
                target = "BACKTESTING"
        diagnosis = diagnose_underperformance(
            regime_mismatch=False,
            data_quality_issue=sample_size == 0,
            execution_degraded=False,
            parameter_unstable=False,
            walk_failed=isinstance(walk, dict) and walk.get("passed") is False,
        )
        if decay.get("degraded") and registry.status not in {"SUSPENDED", "RETIRED"}:
            await self._transition(
                registry,
                "SUSPENDED",
                {"reason": "strategy_degraded", "diagnosis": diagnosis},
                now,
            )
            strategy.is_enabled = False
        experiment = optimize_parameters(
            baseline={"oos_score": (walk or {}).get("later_hit_rate")},
            candidates=[
                {
                    "params": {"min_follow_through": "0.02"},
                    "bounds": {"min_follow_through": ["0.00", "0.05"]},
                    "parameter_count": 1,
                    "in_sample_score": (walk or {}).get("earlier_hit_rate"),
                    "oos_score": (walk or {}).get("later_hit_rate"),
                }
            ],
            sample_size=sample_size,
            seed=7,
        )
        leak = leakage_check(feature_end="signal_time", label_start="later_price_time")
        self.session.add(
            OptimizationExperiment(
                strategy_id=strategy.id,
                seed=7,
                applied=False,
                evidence={**experiment, "leakage": leak, "model_version": MODEL_VERSION},
                observed_at=now,
            )
        )
        payload = {
            "strategy_id": str(strategy.id),
            "strategy_uuid": strategy.id,
            "name": strategy.name,
            "family": strategy.family,
            "status": registry.status,
            "validated": strategy.evaluation_state == "validated" and bool(walk.get("passed")),
            "risk_adjusted_return": metrics.get("risk_adjusted_return"),
            "max_drawdown": metrics.get("max_drawdown"),
            "venue": venue,
            "metrics": metrics,
            "walk_forward": walk,
            "degradation": decay,
            "diagnosis": diagnosis,
            "short_blocked": not venue["allowed"],
            "live_trading_enabled": False,
        }
        registry.performance_history = {
            "metrics": metrics,
            "walk_forward": walk,
            "diagnosis": diagnosis,
            "venue": venue,
        }
        self.session.add(
            TournamentEvaluation(
                strategy_id=strategy.id,
                rank=None,
                status=registry.status,
                metrics=metrics,
                conditions={**conditions, "venue": venue, "target_status": target},
                observed_at=now,
            )
        )
        return payload

    async def _transition(
        self,
        registry: StrategyRegistryEntry,
        status: str,
        evidence: dict[str, Any],
        now: Any,
    ) -> None:
        previous = registry.status
        registry.status = status
        self.session.add(
            StrategyLifecycleEvent(
                strategy_id=registry.strategy_id,
                from_status=previous,
                to_status=status,
                evidence=evidence,
                observed_at=now,
            )
        )

    async def _active_reserved(self) -> Decimal:
        rme = (
            await self.session.scalars(
                select(RiskReservation).where(RiskReservation.status == "active")
            )
        ).all()
        local_rows = (
            await self.session.scalars(
                select(StrategyCapitalReservation).where(
                    StrategyCapitalReservation.status == "recommended"
                )
            )
        ).all()
        total = Decimal("0")
        for reservation in rme:
            total += Decimal(reservation.notional_usd)
        for local in local_rows:
            total += Decimal(local.amount_usd)
        return total

    async def recommend_reservation(self, strategy_id: Any, amount: Decimal) -> dict[str, Any]:
        account = await self.session.scalar(
            select(PaperAccount).where(PaperAccount.profile == "default")
        )
        available = Decimal(account.cash_usd) if account and account.cash_usd is not None else None
        check = reservation_allows(
            available_capital=available,
            active_reserved=await self._active_reserved(),
            requested=amount,
        )
        if not check["allowed"]:
            return {**check, "authorizes_trade": False}
        self.session.add(
            StrategyCapitalReservation(
                strategy_id=strategy_id,
                amount_usd=amount,
                status="recommended",
                evidence={"requires_risk_authorization": True, "reserved_in_rme": False},
                observed_at=utcnow(),
            )
        )
        return {"allowed": True, "authorizes_trade": False, "requires_risk_authorization": True}

    async def snapshot(self) -> dict[str, Any]:
        registry = (
            await self.session.scalars(
                select(StrategyRegistryEntry).order_by(StrategyRegistryEntry.observed_at.desc())
            )
        ).all()
        evaluations = (
            await self.session.scalars(
                select(TournamentEvaluation)
                .order_by(TournamentEvaluation.observed_at.desc())
                .limit(50)
            )
        ).all()
        versions = (
            await self.session.scalars(
                select(StrategyVersionRecord)
                .order_by(StrategyVersionRecord.observed_at.desc())
                .limit(50)
            )
        ).all()
        events = (
            await self.session.scalars(
                select(StrategyLifecycleEvent)
                .order_by(StrategyLifecycleEvent.observed_at.desc())
                .limit(50)
            )
        ).all()
        experiments = (
            await self.session.scalars(
                select(OptimizationExperiment)
                .order_by(OptimizationExperiment.observed_at.desc())
                .limit(50)
            )
        ).all()
        allocation = await self.session.scalar(
            select(AllocationRecommendation)
            .order_by(AllocationRecommendation.observed_at.desc())
            .limit(1)
        )
        ranking = [
            {
                "strategy_id": str(row.strategy_id),
                "rank": row.rank,
                "status": row.status,
                "metrics": row.metrics,
                "conditions": row.conditions,
                "observed_at": row.observed_at.isoformat(),
            }
            for row in evaluations
        ]
        mae = mae_payloads(
            eligible=[
                str(row.strategy_id) for row in registry if row.status in {"PAPER", "SHADOW"}
            ],
            ranking=ranking,
            allocation=allocation.evidence if allocation is not None else {},
        )
        return {
            "registry": [
                {
                    "strategy_id": str(row.strategy_id),
                    "name": row.name,
                    "category": row.category,
                    "version": row.version,
                    "status": row.status,
                    "definition": row.definition,
                    "performance_history": row.performance_history,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in registry
            ],
            "leaderboard": ranking,
            "versions": [
                {
                    "strategy_id": str(row.strategy_id),
                    "version": row.version,
                    "definition": row.definition,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in versions
            ],
            "lifecycle": [
                {
                    "strategy_id": str(row.strategy_id),
                    "from_status": row.from_status,
                    "to_status": row.to_status,
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in events
            ],
            "experiments": [
                {
                    "strategy_id": str(row.strategy_id),
                    "seed": row.seed,
                    "applied": row.applied,
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in experiments
            ],
            "allocation": allocation.evidence if allocation is not None else None,
            "mae": mae,
            "live_trading_enabled": False,
            "authorizes_trade": False,
            "note": (
                "Tournament results use persisted paper trades, backtests, and equivalent "
                "evaluation conditions. Backtests are not live profitability. Live activation "
                "requires explicit authorization and remains blocked."
            ),
        }
