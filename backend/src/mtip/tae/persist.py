"""Load source ledgers and persist TAE snapshots, rollups, and attribution."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.db.models.agents import AgentDecision, AgentExecution
from mtip.db.models.analytics import TaeAttribution, TaeRollup, TaeSnapshot
from mtip.db.models.chains import Chain
from mtip.db.models.market import Token, TokenPerformance
from mtip.db.models.research import (
    HistoricalBacktest,
    PaperAccount,
    PaperTrade,
    ShadowPortfolio,
    ShadowTrade,
)
from mtip.db.models.trading import (
    Order,
    PortfolioBalance,
    Position,
    TradeProposal,
    TradingStrategy,
    TransactionReceipt,
)
from mtip.db.models.wallets import Wallet


class TaeStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def latest_price(self, token_id: uuid.UUID) -> Decimal | None:
        row = await self.session.scalar(
            select(TokenPerformance)
            .where(
                TokenPerformance.token_id == token_id,
                TokenPerformance.price_usd.is_not(None),
            )
            .order_by(TokenPerformance.observed_at.desc())
            .limit(1)
        )
        if row is None or row.price_usd is None:
            return None
        return Decimal(row.price_usd)

    async def latest_price_for_symbol(
        self, chain_id: uuid.UUID, symbols: tuple[str, ...]
    ) -> Decimal | None:
        wanted = [symbol.upper() for symbol in symbols]
        tokens = (
            await self.session.scalars(
                select(Token).where(
                    Token.chain_id == chain_id,
                    Token.symbol.is_not(None),
                    func.upper(Token.symbol).in_(wanted),
                )
            )
        ).all()
        for token in tokens:
            price = await self.latest_price(token.id)
            if price is not None:
                return price
        return None

    async def latest_balances(self, mode: str) -> list[PortfolioBalance]:
        latest = await self.session.scalar(
            select(func.max(PortfolioBalance.as_of)).where(PortfolioBalance.mode == mode)
        )
        if latest is None:
            return []
        rows = (
            await self.session.scalars(
                select(PortfolioBalance).where(
                    PortfolioBalance.mode == mode,
                    PortfolioBalance.as_of == latest,
                )
            )
        ).all()
        return list(rows)

    async def positions(self, mode: str) -> list[Position]:
        rows = (await self.session.scalars(select(Position).where(Position.mode == mode))).all()
        return list(rows)

    async def live_orders(self) -> list[Order]:
        rows = (
            await self.session.scalars(
                select(Order).where(Order.result_label == "live", Order.mode == "live")
            )
        ).all()
        return list(rows)

    async def receipts_for_orders(self, order_ids: list[uuid.UUID]) -> list[TransactionReceipt]:
        if not order_ids:
            return []
        rows = (
            await self.session.scalars(
                select(TransactionReceipt).where(TransactionReceipt.order_id.in_(order_ids))
            )
        ).all()
        return list(rows)

    async def paper_account(self) -> PaperAccount | None:
        return await self.session.scalar(
            select(PaperAccount).where(PaperAccount.profile == "default")
        )

    async def paper_trades(self) -> list[PaperTrade]:
        rows = (
            await self.session.scalars(
                select(PaperTrade)
                .where(PaperTrade.result_label == "paper")
                .order_by(PaperTrade.executed_at.asc(), PaperTrade.id.asc())
            )
        ).all()
        return list(rows)

    async def shadow_portfolio(self) -> ShadowPortfolio | None:
        return await self.session.scalar(
            select(ShadowPortfolio).where(ShadowPortfolio.profile == "default")
        )

    async def shadow_trades(self) -> list[ShadowTrade]:
        rows = (
            await self.session.scalars(
                select(ShadowTrade)
                .where(ShadowTrade.result_label == "shadow")
                .order_by(ShadowTrade.observed_at.asc())
            )
        ).all()
        return list(rows)

    async def backtests(self) -> list[HistoricalBacktest]:
        rows = (
            await self.session.scalars(
                select(HistoricalBacktest).where(HistoricalBacktest.result_label == "simulated")
            )
        ).all()
        return list(rows)

    async def strategies(self) -> list[TradingStrategy]:
        rows = (await self.session.scalars(select(TradingStrategy))).all()
        return list(rows)

    async def tokens_by_id(self, token_ids: list[uuid.UUID]) -> dict[uuid.UUID, Token]:
        if not token_ids:
            return {}
        rows = (await self.session.scalars(select(Token).where(Token.id.in_(token_ids)))).all()
        return {row.id: row for row in rows}

    async def chains(self) -> list[Chain]:
        rows = (await self.session.scalars(select(Chain).order_by(Chain.slug.asc()))).all()
        return list(rows)

    async def wallets_by_id(self, wallet_ids: list[uuid.UUID]) -> dict[uuid.UUID, Wallet]:
        if not wallet_ids:
            return {}
        rows = (await self.session.scalars(select(Wallet).where(Wallet.id.in_(wallet_ids)))).all()
        return {row.id: row for row in rows}

    async def agent_execution_stats(self) -> dict[str, dict[str, Any]]:
        rows = (
            await self.session.execute(
                select(
                    AgentExecution.agent_name,
                    func.count().label("executions"),
                    func.count().filter(AgentExecution.used_fallback.is_(True)).label("fallback"),
                    func.count().filter(AgentExecution.used_fallback.is_(False)).label("grok"),
                    func.coalesce(func.sum(AgentExecution.cost_usd), 0).label("cost_sum"),
                    func.count(AgentExecution.cost_usd).label("cost_rows"),
                    func.count(func.distinct(AgentExecution.token_id)).label("analyzed"),
                ).group_by(AgentExecution.agent_name)
            )
        ).all()
        return {
            str(row.agent_name): {
                "executions": int(row.executions or 0),
                "fallback": int(row.fallback or 0),
                "grok": int(row.grok or 0),
                "cost_sum": Decimal(row.cost_sum or 0),
                "cost_rows": int(row.cost_rows or 0),
                "analyzed": int(row.analyzed or 0),
            }
            for row in rows
        }

    async def agent_decision_counts(self) -> dict[str, int]:
        rows = (
            await self.session.execute(
                select(AgentDecision.agent_name, func.count()).group_by(AgentDecision.agent_name)
            )
        ).all()
        return {str(agent_name): int(count or 0) for agent_name, count in rows}

    async def agent_linked_proposal_counts(self) -> dict[str, int]:
        rows = (
            await self.session.execute(
                select(AgentDecision.agent_name, func.count())
                .join(
                    TradeProposal,
                    TradeProposal.correlation_id == AgentDecision.correlation_id,
                )
                .where(AgentDecision.correlation_id.is_not(None))
                .group_by(AgentDecision.agent_name)
            )
        ).all()
        return {str(agent_name): int(count or 0) for agent_name, count in rows}

    async def proposal_status_counts(self) -> dict[str, int]:
        rows = (
            await self.session.execute(
                select(TradeProposal.status, func.count()).group_by(TradeProposal.status)
            )
        ).all()
        return {str(status): int(count or 0) for status, count in rows}

    async def proposals(self) -> list[TradeProposal]:
        rows = (await self.session.scalars(select(TradeProposal))).all()
        return list(rows)

    async def save_snapshot(self, *, book: str, as_of: datetime, payload: dict[str, Any]) -> None:
        self.session.add(
            TaeSnapshot(
                book=book,
                as_of=as_of,
                result_label=str(payload.get("result_label") or book),
                payload=payload,
            )
        )

    async def upsert_rollup(
        self,
        *,
        book: str,
        as_of: datetime,
        sample_state: str,
        payload: dict[str, Any],
    ) -> None:
        row = await self.session.scalar(select(TaeRollup).where(TaeRollup.book == book))
        if row is None:
            self.session.add(
                TaeRollup(
                    book=book,
                    result_label=str(payload.get("result_label") or book),
                    sample_state=sample_state,
                    payload=payload,
                    as_of=as_of,
                )
            )
            return
        row.result_label = str(payload.get("result_label") or book)
        row.sample_state = sample_state
        row.payload = payload
        row.as_of = as_of

    async def upsert_attribution(
        self,
        *,
        book: str,
        dimension: str,
        key: str,
        as_of: datetime,
        sample_state: str,
        payload: dict[str, Any],
    ) -> None:
        row = await self.session.scalar(
            select(TaeAttribution).where(
                TaeAttribution.book == book,
                TaeAttribution.dimension == dimension,
                TaeAttribution.key == key,
            )
        )
        if row is None:
            self.session.add(
                TaeAttribution(
                    book=book,
                    dimension=dimension,
                    key=key,
                    result_label=str(payload.get("result_label") or book),
                    sample_state=sample_state,
                    payload=payload,
                    as_of=as_of,
                )
            )
            return
        row.result_label = str(payload.get("result_label") or book)
        row.sample_state = sample_state
        row.payload = payload
        row.as_of = as_of

    async def latest_rollup(self, book: str) -> TaeRollup | None:
        return await self.session.scalar(select(TaeRollup).where(TaeRollup.book == book))

    async def attribution(self, *, book: str, dimension: str) -> list[TaeAttribution]:
        rows = (
            await self.session.scalars(
                select(TaeAttribution)
                .where(TaeAttribution.book == book, TaeAttribution.dimension == dimension)
                .order_by(TaeAttribution.key.asc())
            )
        ).all()
        return list(rows)
