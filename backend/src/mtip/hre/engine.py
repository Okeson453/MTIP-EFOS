"""One HRE cycle: replay, queued research, paper trading, and shadow following."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.cache.redis import RedisClient
from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.research import HistoricalBacktest, ReplayRun
from mtip.hre.backtest import run_strategy_backtest, run_wallet_follow_backtest
from mtip.hre.coverage import measure_coverage
from mtip.hre.paper import run_paper_cycle
from mtip.hre.persist import HreStore
from mtip.hre.replay import run_replay
from mtip.hre.shadow import run_shadow_cycle
from mtip.hre.types import RESULT_SIMULATED, SIMULATED_NOTE
from mtip.hre.validation import run_monte_carlo, run_regime_report, run_walk_forward
from mtip.ingestion.publisher import IngestionPublisher
from mtip.logging import get_logger
from mtip.mse.persist import MseStore

logger = get_logger(__name__)


class HreEngine:
    def __init__(
        self,
        settings: Settings,
        session: AsyncSession,
        publisher: IngestionPublisher,
        redis: RedisClient,
    ) -> None:
        self.settings = settings
        self.session = session
        self.publisher = publisher
        self.redis = redis
        self.store = HreStore(session)

    async def run_cycle(self) -> dict[str, Any]:
        correlation_id = uuid.uuid4()
        await MseStore(self.session).ensure_strategies(self.settings)
        coverage = await measure_coverage(self.session)
        replay = await self._ensure_replay()
        research = await self._ensure_research(coverage)
        paper = await run_paper_cycle(
            self.session,
            self.settings,
            self.redis,
            token_limit=self.settings.hre_token_limit,
        )
        shadow = await run_shadow_cycle(
            self.store,
            self.settings,
            token_limit=self.settings.hre_token_limit,
        )
        from mtip.copytrade.engine import CopyTradeEngine

        copy_fills = await CopyTradeEngine(self.session, self.settings).reconcile_authorized()
        summary = {
            "status": "running",
            "coverage_sufficient": coverage["sufficient"],
            "replay_status": replay.status if replay is not None else None,
            "research": research,
            "paper": paper,
            "shadow": shadow,
            "copy_fills": copy_fills,
            "result_label": RESULT_SIMULATED,
            "live_realized_pnl": False,
            "note": SIMULATED_NOTE,
            "correlation_id": str(correlation_id),
        }
        await self.publisher.publish(
            "hre.cycle.completed",
            summary,
            idempotency_key=f"hre.cycle.completed:{utcnow().strftime('%Y%m%d%H%M%S')}",
            correlation_id=correlation_id,
        )
        if paper.get("filled"):
            await self.publisher.publish(
                "hre.paper.trade",
                {"filled": paper["filled"], "result_label": "paper"},
                idempotency_key=f"hre.paper.trade:{utcnow().strftime('%Y%m%d%H%M%S')}",
                correlation_id=correlation_id,
            )
        await self.publisher.publish(
            "hre.shadow.updated",
            {
                "qualified_wallets": shadow.get("qualified_wallets"),
                "result_label": "shadow",
            },
            idempotency_key=f"hre.shadow.updated:{utcnow().strftime('%Y%m%d%H%M')}",
            correlation_id=correlation_id,
        )
        await self.session.commit()
        return summary

    async def launch(
        self,
        *,
        kind: str,
        family: str,
    ) -> HistoricalBacktest | ReplayRun:
        if kind == "replay":
            run = await run_replay(self.store, token_limit=self.settings.hre_token_limit)
            await self.publisher.publish(
                "hre.replay.completed",
                {"status": run.status, "result_label": RESULT_SIMULATED},
                idempotency_key=f"hre.replay.completed:{run.id}",
                correlation_id=uuid.uuid4(),
            )
            await self.session.commit()
            return run
        if kind == "strategy":
            row = await run_strategy_backtest(
                self.store,
                self.settings,
                family=family,
                token_limit=self.settings.hre_token_limit,
            )
        elif kind == "wallet_follow":
            row = await run_wallet_follow_backtest(
                self.store,
                self.settings,
                token_limit=self.settings.hre_token_limit,
            )
        elif kind == "walk_forward":
            row = await run_walk_forward(
                self.store,
                self.settings,
                family=family,
                token_limit=self.settings.hre_token_limit,
            )
        elif kind == "monte_carlo":
            row = await run_monte_carlo(
                self.store,
                self.settings,
                family=family,
                token_limit=self.settings.hre_token_limit,
            )
        elif kind == "regime":
            row = await run_regime_report(
                self.store,
                self.settings,
                family=family,
                token_limit=self.settings.hre_token_limit,
            )
        else:
            raise ValueError("unsupported HRE launch kind")
        event = {
            "strategy": "hre.backtest.completed",
            "wallet_follow": "hre.backtest.completed",
            "walk_forward": "hre.walkforward.completed",
            "monte_carlo": "hre.montecarlo.completed",
            "regime": "hre.regime.reported",
        }[kind]
        await self.publisher.publish(
            event,
            {
                "id": str(row.id),
                "kind": row.kind,
                "status": row.status,
                "result_label": RESULT_SIMULATED,
            },
            idempotency_key=f"{event}:{row.id}",
            correlation_id=uuid.uuid4(),
        )
        await self.session.commit()
        return row

    async def _ensure_replay(self) -> ReplayRun | None:
        existing = await self.session.scalar(select(func.count()).select_from(ReplayRun))
        if int(existing or 0) > 0:
            latest = (await self.store.latest_replays(limit=1))[0]
            return latest
        return await run_replay(self.store, token_limit=self.settings.hre_token_limit)

    async def _ensure_research(self, coverage: dict[str, Any]) -> dict[str, Any]:
        existing = await self.session.scalar(select(func.count()).select_from(HistoricalBacktest))
        latest = await self.store.latest_backtests(limit=20)
        has_diagnostics = any(
            isinstance(row.metrics, dict) and "diagnostics" in row.metrics
            for row in latest
            if row.kind == "strategy"
        )
        if (int(existing or 0) > 0 and has_diagnostics) or not coverage["sufficient"]:
            return {"seeded": False, "existing": int(existing or 0)}
        launched: list[str] = []
        for family in ("independent", "smart_money", "hybrid"):
            row = await run_strategy_backtest(
                self.store,
                self.settings,
                family=family,
                token_limit=self.settings.hre_token_limit,
            )
            launched.append(str(row.id))
        follow = await run_wallet_follow_backtest(
            self.store,
            self.settings,
            token_limit=self.settings.hre_token_limit,
        )
        walk = await run_walk_forward(
            self.store,
            self.settings,
            family="independent",
            token_limit=self.settings.hre_token_limit,
        )
        monte = await run_monte_carlo(
            self.store,
            self.settings,
            family="independent",
            token_limit=self.settings.hre_token_limit,
        )
        regime = await run_regime_report(
            self.store,
            self.settings,
            family="independent",
            token_limit=self.settings.hre_token_limit,
        )
        launched.extend([str(follow.id), str(walk.id), str(monte.id), str(regime.id)])
        return {"seeded": True, "ids": launched}
