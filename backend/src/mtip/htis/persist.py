"""Persist HTIS wallets, watchlists, reconstruction jobs, and performance."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.core.time import utcnow
from mtip.db.models.chains import Chain
from mtip.db.models.htis import HtisReconstructionJob, WalletWatchlist, WalletWatchlistMember
from mtip.db.models.wallets import Trader, Wallet, WalletPerformance
from mtip.htis.addresses import normalize_solana_address
from mtip.ingestion.persist import IngestionStore


def _decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


class HtisStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.ingest = IngestionStore(session)

    async def chain(self, slug: str = "solana") -> Chain:
        return await self.ingest.chain(slug)

    async def get_wallet(self, address: str, *, slug: str = "solana") -> Wallet | None:
        chain = await self.chain(slug)
        return await self.session.scalar(
            select(Wallet).where(Wallet.chain_id == chain.id, Wallet.address == address)
        )

    async def register_wallet(
        self,
        address: str,
        *,
        source: str,
        label: str | None = None,
        tags: list[str] | None = None,
        monitored: bool = False,
        slug: str = "solana",
    ) -> Wallet:
        normalized = normalize_solana_address(address)
        if normalized is None:
            raise ValueError("invalid Solana wallet address")
        wallet = await self.ingest.upsert_wallet(slug, normalized, label=label)
        if wallet.source == "discovered" or source != "discovered":
            wallet.source = source[:32]
        if tags:
            existing = [str(item) for item in (wallet.tags or [])]
            merged = list(
                dict.fromkeys([*existing, *[tag.strip()[:64] for tag in tags if tag.strip()]])
            )
            wallet.tags = merged
        if monitored:
            wallet.is_monitored = True
        if wallet.reconstruction_status in {None, ""}:
            wallet.reconstruction_status = "pending"
        await self.session.flush()
        return wallet

    async def set_tags(self, wallet: Wallet, tags: list[str]) -> Wallet:
        wallet.tags = list(dict.fromkeys(tag.strip()[:64] for tag in tags if tag.strip()))
        await self.session.flush()
        return wallet

    async def set_monitored(self, wallet: Wallet, monitored: bool) -> Wallet:
        wallet.is_monitored = monitored
        await self.session.flush()
        return wallet

    async def create_watchlist(
        self,
        name: str,
        description: str | None = None,
        owner_user_id: object | None = None,
    ) -> WalletWatchlist:
        existing = await self.session.scalar(
            select(WalletWatchlist).where(WalletWatchlist.name == name)
        )
        if existing is not None:
            return existing
        row = WalletWatchlist(
            name=name[:128],
            description=description[:512] if description else None,
            owner_user_id=owner_user_id,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def add_watchlist_member(self, watchlist: WalletWatchlist, wallet: Wallet) -> None:
        existing = await self.session.scalar(
            select(WalletWatchlistMember).where(
                WalletWatchlistMember.watchlist_id == watchlist.id,
                WalletWatchlistMember.wallet_id == wallet.id,
            )
        )
        if existing is None:
            self.session.add(WalletWatchlistMember(watchlist_id=watchlist.id, wallet_id=wallet.id))
            wallet.is_monitored = True
            await self.session.flush()

    async def queue_job(self, wallet: Wallet) -> HtisReconstructionJob:
        job = HtisReconstructionJob(
            wallet_id=wallet.id,
            status="queued",
            requested_at=utcnow(),
            detail={},
        )
        wallet.reconstruction_status = "queued"
        self.session.add(job)
        await self.session.flush()
        return job

    async def next_queued_job(self) -> HtisReconstructionJob | None:
        return await self.session.scalar(
            select(HtisReconstructionJob)
            .where(HtisReconstructionJob.status == "queued")
            .order_by(HtisReconstructionJob.requested_at.asc())
            .limit(1)
        )

    async def save_performance(
        self,
        wallet: Wallet,
        *,
        window: str,
        as_of: datetime,
        metrics: dict[str, Any],
        classifications: list[str],
        completeness: dict[str, Any],
        activity: dict[str, Any],
    ) -> WalletPerformance:
        row = WalletPerformance(
            wallet_id=wallet.id,
            window=window,
            as_of=as_of,
            win_rate=_decimal(metrics.get("win_rate")),
            average_roi=_decimal(metrics.get("average_roi")),
            median_roi=_decimal(metrics.get("median_roi")),
            realized_pnl_usd=_decimal(metrics.get("realized_pnl_usd")),
            profit_factor=_decimal(metrics.get("profit_factor")),
            max_drawdown=_decimal(metrics.get("max_drawdown")),
            trade_count=int(metrics.get("trade_count") or 0),
            includes_unrealized_only=bool(metrics.get("includes_unrealized_only")),
            data_complete=bool(completeness.get("complete")),
            average_winning_trade_usd=_decimal(metrics.get("average_winning_trade_usd")),
            average_losing_trade_usd=_decimal(metrics.get("average_losing_trade_usd")),
            sharpe_ratio=_decimal(metrics.get("sharpe_ratio")),
            sortino_ratio=_decimal(metrics.get("sortino_ratio")),
            median_hold_seconds=_decimal(metrics.get("median_hold_seconds")),
            early_entry_accuracy=_decimal(metrics.get("early_entry_accuracy")),
            exit_efficiency=_decimal(metrics.get("exit_efficiency")),
            consistency_score=_decimal(metrics.get("consistency_score")),
            unrealized_pnl_usd=_decimal(metrics.get("unrealized_pnl_usd")),
            profitable=bool(metrics.get("profitable"))
            and not bool(metrics.get("includes_unrealized_only"))
            and bool(completeness.get("complete")),
            classifications=classifications,
            completeness=completeness,
            activity=activity,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def upsert_trader(self, wallet: Wallet, classification: str | None) -> Trader:
        trader = await self.session.scalar(
            select(Trader).where(Trader.primary_wallet_id == wallet.id)
        )
        name = wallet.label or wallet.address
        if trader is None:
            trader = Trader(
                display_name=name[:128],
                primary_wallet_id=wallet.id,
                classification=classification,
            )
            self.session.add(trader)
        else:
            trader.display_name = name[:128]
            trader.classification = classification
        await self.session.flush()
        return trader

    async def latest_performance(
        self, wallet_id: uuid.UUID, window: str = "90d"
    ) -> WalletPerformance | None:
        return await self.session.scalar(
            select(WalletPerformance)
            .where(WalletPerformance.wallet_id == wallet_id, WalletPerformance.window == window)
            .order_by(WalletPerformance.as_of.desc())
            .limit(1)
        )
