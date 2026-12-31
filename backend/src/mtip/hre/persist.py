"""Load persisted history and write HRE, paper, and shadow records."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.core.time import utcnow
from mtip.db.models.market import Token, TokenLaunch, TokenPerformance
from mtip.db.models.mcie import TokenIntelligenceReport
from mtip.db.models.research import (
    HistoricalBacktest,
    PaperAccount,
    PaperTrade,
    ReplayRun,
    ShadowPortfolio,
    ShadowTrade,
)
from mtip.db.models.trading import Position, TradingStrategy
from mtip.db.models.wallets import Transaction, Wallet, WalletPerformance
from mtip.db.models.wie import WalletTokenLink
from mtip.hre.series import parse_decimal
from mtip.hre.types import RESULT_PAPER, RESULT_SHADOW, RESULT_SIMULATED
from mtip.mse.smart_money import wallet_is_qualified
from mtip.mse.types import MIN_BARS, PURCHASE_ROLES


class HreStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def load_token_bars(self, token_id: uuid.UUID) -> list[dict[str, Any]]:
        rows = list(
            (
                await self.session.scalars(
                    select(TokenPerformance)
                    .where(TokenPerformance.token_id == token_id)
                    .order_by(TokenPerformance.observed_at.asc())
                )
            ).all()
        )
        return [
            {
                "observed_at": row.observed_at.isoformat(),
                "price_usd": str(row.price_usd) if row.price_usd is not None else None,
                "liquidity_usd": str(row.liquidity_usd) if row.liquidity_usd is not None else None,
                "volume_60m_usd": (
                    str(row.volume_60m_usd) if row.volume_60m_usd is not None else None
                ),
                "source": row.source,
            }
            for row in rows
        ]

    async def tokens_for_replay(self, *, limit: int) -> list[Token]:
        """Include tokens that later went dark. Survivorship filters are not applied."""
        ranked = (
            await self.session.execute(
                select(TokenPerformance.token_id, func.count().label("bars"))
                .where(TokenPerformance.price_usd.is_not(None))
                .group_by(TokenPerformance.token_id)
                .having(func.count() >= MIN_BARS)
                .order_by(func.count().desc())
                .limit(limit)
            )
        ).all()
        tokens: list[Token] = []
        for token_id, _bars in ranked:
            token = await self.session.get(Token, token_id)
            if token is not None:
                tokens.append(token)
        return tokens

    async def report_for(self, token_id: uuid.UUID) -> TokenIntelligenceReport | None:
        return await self.session.scalar(
            select(TokenIntelligenceReport).where(TokenIntelligenceReport.token_id == token_id)
        )

    async def strategies(self) -> list[TradingStrategy]:
        return list((await self.session.scalars(select(TradingStrategy))).all())

    async def launches_in_window(self) -> list[TokenLaunch]:
        return list(
            (
                await self.session.scalars(
                    select(TokenLaunch).order_by(TokenLaunch.launched_at.asc().nulls_last())
                )
            ).all()
        )

    async def transactions_chronological(self, *, limit: int = 2000) -> list[Transaction]:
        return list(
            (
                await self.session.scalars(
                    select(Transaction).order_by(Transaction.block_time.asc()).limit(limit)
                )
            ).all()
        )

    async def qualified_wallets(self, *, as_of: datetime | None = None) -> list[dict[str, Any]]:
        query = (
            select(Wallet, WalletPerformance)
            .join(WalletPerformance, WalletPerformance.wallet_id == Wallet.id)
            .where(
                Wallet.data_complete.is_(True),
                WalletPerformance.window == "90d",
                WalletPerformance.data_complete.is_(True),
                WalletPerformance.profitable.is_(True),
                WalletPerformance.includes_unrealized_only.is_(False),
            )
            .order_by(WalletPerformance.as_of.desc())
        )
        if as_of is not None:
            query = query.where(WalletPerformance.as_of <= as_of)
        rows = (await self.session.execute(query)).all()
        latest: dict[uuid.UUID, dict[str, Any]] = {}
        for wallet, performance in rows:
            if wallet.id in latest:
                continue
            classifications = [
                str(item) for item in (wallet.classifications or performance.classifications or [])
            ]
            if not wallet_is_qualified(
                wallet_complete=wallet.data_complete,
                performance_complete=performance.data_complete,
                profitable=performance.profitable,
                includes_unrealized_only=performance.includes_unrealized_only,
                classifications=classifications,
            ):
                continue
            latest[wallet.id] = {
                "wallet": wallet,
                "performance": performance,
                "classifications": classifications,
            }
        return list(latest.values())

    async def purchase_wallets(self) -> list[Wallet]:
        rows = (
            await self.session.scalars(
                select(Wallet)
                .join(WalletTokenLink, WalletTokenLink.wallet_id == Wallet.id)
                .where(WalletTokenLink.role.in_(tuple(PURCHASE_ROLES)))
                .distinct()
                .order_by(Wallet.created_at.asc())
            )
        ).all()
        return list(rows)

    async def wallet_purchases(self, wallet_id: uuid.UUID) -> list[WalletTokenLink]:
        return list(
            (
                await self.session.scalars(
                    select(WalletTokenLink)
                    .where(
                        WalletTokenLink.wallet_id == wallet_id,
                        WalletTokenLink.role.in_(tuple(PURCHASE_ROLES)),
                    )
                    .order_by(WalletTokenLink.first_observed_at.asc().nulls_last())
                )
            ).all()
        )

    async def save_replay(self, run: ReplayRun) -> ReplayRun:
        self.session.add(run)
        await self.session.flush()
        return run

    async def save_backtest(self, row: HistoricalBacktest) -> HistoricalBacktest:
        self.session.add(row)
        await self.session.flush()
        return row

    async def latest_backtests(self, *, limit: int = 50) -> list[HistoricalBacktest]:
        return list(
            (
                await self.session.scalars(
                    select(HistoricalBacktest)
                    .order_by(HistoricalBacktest.created_at.desc())
                    .limit(limit)
                )
            ).all()
        )

    async def latest_replays(self, *, limit: int = 20) -> list[ReplayRun]:
        return list(
            (
                await self.session.scalars(
                    select(ReplayRun).order_by(ReplayRun.created_at.desc()).limit(limit)
                )
            ).all()
        )

    async def paper_account(self) -> PaperAccount | None:
        return await self.session.scalar(
            select(PaperAccount).where(PaperAccount.profile == "default")
        )

    async def upsert_paper_account(
        self,
        *,
        cash_usd: Decimal | None,
        equity_usd: Decimal | None,
        realized_pnl_usd: Decimal | None,
        capital_source: str,
    ) -> PaperAccount:
        row = await self.paper_account()
        if row is None:
            row = PaperAccount(
                profile="default",
                mode="paper",
                cash_usd=cash_usd,
                equity_usd=equity_usd,
                realized_pnl_usd=realized_pnl_usd,
                capital_source=capital_source,
                result_label=RESULT_PAPER,
                as_of=utcnow(),
            )
            self.session.add(row)
        else:
            row.cash_usd = cash_usd
            row.equity_usd = equity_usd
            row.realized_pnl_usd = realized_pnl_usd
            row.capital_source = capital_source
            row.result_label = RESULT_PAPER
            row.as_of = utcnow()
        await self.session.flush()
        return row

    async def paper_trades(self, *, limit: int = 100) -> list[PaperTrade]:
        return list(
            (
                await self.session.scalars(
                    select(PaperTrade).order_by(PaperTrade.executed_at.desc()).limit(limit)
                )
            ).all()
        )

    async def filled_paper_trades(self) -> list[PaperTrade]:
        return list(
            (
                await self.session.scalars(
                    select(PaperTrade)
                    .where(PaperTrade.status == "filled")
                    .order_by(PaperTrade.executed_at.asc(), PaperTrade.id.asc())
                )
            ).all()
        )

    async def pending_paper_trades(self) -> list[PaperTrade]:
        return list(
            (
                await self.session.scalars(
                    select(PaperTrade)
                    .where(PaperTrade.status == "pending")
                    .order_by(PaperTrade.executed_at.asc())
                )
            ).all()
        )

    async def open_paper_positions(self) -> list[Position]:
        return list(
            (
                await self.session.scalars(
                    select(Position).where(
                        Position.mode == "paper",
                        Position.status.in_(("open", "closing")),
                    )
                )
            ).all()
        )

    async def shadow_portfolio(self) -> ShadowPortfolio | None:
        return await self.session.scalar(
            select(ShadowPortfolio).where(ShadowPortfolio.profile == "default")
        )

    async def upsert_shadow(
        self,
        *,
        status: str,
        qualified_wallets: int,
        cash_usd: Decimal | None,
        equity_usd: Decimal | None,
        simulated_pnl_usd: Decimal | None,
        detail: dict[str, Any],
    ) -> ShadowPortfolio:
        row = await self.shadow_portfolio()
        if row is None:
            row = ShadowPortfolio(
                profile="default",
                status=status,
                qualified_wallets=qualified_wallets,
                cash_usd=cash_usd,
                equity_usd=equity_usd,
                simulated_pnl_usd=simulated_pnl_usd,
                result_label=RESULT_SHADOW,
                detail=detail,
                as_of=utcnow(),
            )
            self.session.add(row)
        else:
            row.status = status
            row.qualified_wallets = qualified_wallets
            row.cash_usd = cash_usd
            row.equity_usd = equity_usd
            row.simulated_pnl_usd = simulated_pnl_usd
            row.result_label = RESULT_SHADOW
            row.detail = detail
            row.as_of = utcnow()
        await self.session.flush()
        return row

    async def shadow_trades(self, *, limit: int = 100) -> list[ShadowTrade]:
        return list(
            (
                await self.session.scalars(
                    select(ShadowTrade).order_by(ShadowTrade.observed_at.desc()).limit(limit)
                )
            ).all()
        )

    async def latest_price(self, token_id: uuid.UUID) -> Decimal | None:
        value = await self.session.scalar(
            select(TokenPerformance.price_usd)
            .where(
                TokenPerformance.token_id == token_id,
                TokenPerformance.price_usd.is_not(None),
            )
            .order_by(TokenPerformance.observed_at.desc())
            .limit(1)
        )
        return parse_decimal(value)

    def new_backtest(
        self,
        *,
        kind: str,
        strategy_id: uuid.UUID | None,
        params: dict[str, Any],
        coverage: dict[str, Any],
    ) -> HistoricalBacktest:
        return HistoricalBacktest(
            strategy_id=strategy_id,
            kind=kind,
            status="queued",
            params=params,
            coverage=coverage,
            look_ahead_guard=True,
            includes_fees_and_slippage=True,
            result_label=RESULT_SIMULATED,
        )
