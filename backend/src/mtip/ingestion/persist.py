"""Persist real ingested chain and market records. Never invent missing fields."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.core.time import utcnow
from mtip.db.models.chains import Chain
from mtip.db.models.infra import TransactionLedgerKey
from mtip.db.models.ingestion import AdapterHealthSnapshot, IngestionCheckpoint
from mtip.db.models.market import LiquidityPool, Token, TokenLaunch, TokenPerformance, TradingPair
from mtip.db.models.wallets import HistoricalBalance, Transaction, Wallet
from mtip.metrics import INGESTION_RECORDS


def _decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _ts_from_unix(value: object) -> datetime | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        number = value
    elif isinstance(value, float):
        number = int(value)
    elif isinstance(value, str) and value.isdigit():
        number = int(value)
    else:
        return None
    if number > 10_000_000_000:
        number = number // 1000
    return datetime.fromtimestamp(number, tz=UTC)


def _ts_from_iso(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


class IngestionStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self._chains: dict[str, Chain] = {}

    async def chain(self, slug: str) -> Chain:
        if slug not in self._chains:
            row = await self.session.scalar(select(Chain).where(Chain.slug == slug))
            if row is None:
                raise RuntimeError(f"chain {slug} is not seeded")
            self._chains[slug] = row
        return self._chains[slug]

    async def upsert_token(
        self,
        slug: str,
        address: str,
        *,
        symbol: str | None = None,
        name: str | None = None,
        decimals: int | None = None,
        token_standard: str | None = None,
        mint_authority: str | None = None,
        freeze_authority: str | None = None,
        mint_authority_revoked: bool | None = None,
        freeze_authority_revoked: bool | None = None,
        metadata_uri: str | None = None,
        first_seen_at: datetime | None = None,
    ) -> Token:
        chain = await self.chain(slug)
        token = await self.session.scalar(
            select(Token).where(Token.chain_id == chain.id, Token.address == address)
        )
        created = token is None
        if token is None:
            token = Token(
                chain_id=chain.id, address=address, first_seen_at=first_seen_at or utcnow()
            )
            try:
                async with self.session.begin_nested():
                    self.session.add(token)
                    await self.session.flush()
            except IntegrityError:
                token = await self.session.scalar(
                    select(Token).where(Token.chain_id == chain.id, Token.address == address)
                )
                if token is None:
                    raise
                created = False
        if symbol:
            token.symbol = symbol[:32]
        if name:
            token.name = name[:128]
        if decimals is not None:
            token.decimals = decimals
        if token_standard:
            token.token_standard = token_standard
        if mint_authority is not None or mint_authority_revoked is True:
            token.mint_authority = mint_authority
        if freeze_authority is not None or freeze_authority_revoked is True:
            token.freeze_authority = freeze_authority
        if mint_authority_revoked is not None:
            token.mint_authority_revoked = mint_authority_revoked
        if freeze_authority_revoked is not None:
            token.freeze_authority_revoked = freeze_authority_revoked
        if metadata_uri:
            token.metadata_uri = metadata_uri[:512]
        await self.session.flush()
        if created:
            INGESTION_RECORDS.labels(entity="token").inc()
        return token

    async def upsert_wallet(
        self,
        slug: str,
        address: str,
        *,
        label: str | None = None,
        seen_at: datetime | None = None,
    ) -> Wallet:
        chain = await self.chain(slug)
        wallet = await self.session.scalar(
            select(Wallet).where(Wallet.chain_id == chain.id, Wallet.address == address)
        )
        now = seen_at or utcnow()
        created = wallet is None
        if wallet is None:
            wallet = Wallet(
                chain_id=chain.id,
                address=address,
                label=label,
                first_seen_at=now,
                last_seen_at=now,
            )
            try:
                async with self.session.begin_nested():
                    self.session.add(wallet)
                    await self.session.flush()
            except IntegrityError:
                wallet = await self.session.scalar(
                    select(Wallet).where(Wallet.chain_id == chain.id, Wallet.address == address)
                )
                if wallet is None:
                    raise
                created = False
                wallet.last_seen_at = now
                if label and not wallet.label:
                    wallet.label = label
        else:
            wallet.last_seen_at = now
            if label and not wallet.label:
                wallet.label = label
        await self.session.flush()
        if created:
            INGESTION_RECORDS.labels(entity="wallet").inc()
        return wallet

    async def upsert_pair(
        self,
        slug: str,
        *,
        pair_address: str,
        venue: str,
        base: Token,
        quote: Token,
        first_seen_at: datetime | None = None,
    ) -> TradingPair | None:
        if base.id == quote.id:
            return None
        chain = await self.chain(slug)
        pair = await self.session.scalar(
            select(TradingPair).where(
                TradingPair.chain_id == chain.id, TradingPair.pair_address == pair_address
            )
        )
        if pair is None:
            pair = TradingPair(
                chain_id=chain.id,
                pair_address=pair_address,
                venue=venue[:64],
                base_token_id=base.id,
                quote_token_id=quote.id,
                first_seen_at=first_seen_at or utcnow(),
            )
            self.session.add(pair)
            await self.session.flush()
            INGESTION_RECORDS.labels(entity="pair").inc()
        return pair

    async def upsert_pool(
        self,
        slug: str,
        *,
        pool_address: str,
        dex: str,
        token_a: Token,
        token_b: Token,
        pair: TradingPair | None,
        pool_type: str | None = None,
        lp_mint: str | None = None,
    ) -> LiquidityPool:
        chain = await self.chain(slug)
        pool = await self.session.scalar(
            select(LiquidityPool).where(
                LiquidityPool.chain_id == chain.id, LiquidityPool.pool_address == pool_address
            )
        )
        if pool is None:
            pool = LiquidityPool(
                chain_id=chain.id,
                pool_address=pool_address,
                dex=dex[:64],
                token_a_id=token_a.id,
                token_b_id=token_b.id,
                trading_pair_id=pair.id if pair else None,
                pool_type=pool_type,
                lp_mint=lp_mint,
            )
            self.session.add(pool)
            await self.session.flush()
            INGESTION_RECORDS.labels(entity="pool").inc()
        elif pair is not None and pool.trading_pair_id is None:
            pool.trading_pair_id = pair.id
        return pool

    async def upsert_launch(
        self,
        slug: str,
        token: Token,
        *,
        launchpad: str,
        deployer: Wallet | None = None,
        launched_at: datetime | None = None,
        initial_liquidity_usd: Decimal | None = None,
        migrated_pool: LiquidityPool | None = None,
    ) -> TokenLaunch:
        chain = await self.chain(slug)
        launch = await self.session.scalar(
            select(TokenLaunch).where(TokenLaunch.token_id == token.id)
        )
        if launch is None:
            launch = TokenLaunch(
                chain_id=chain.id,
                token_id=token.id,
                launchpad=launchpad[:64],
                deployer_wallet_id=deployer.id if deployer else None,
                launched_at=launched_at,
                initial_liquidity_usd=initial_liquidity_usd,
                migrated_pool_id=migrated_pool.id if migrated_pool else None,
            )
            self.session.add(launch)
            await self.session.flush()
            INGESTION_RECORDS.labels(entity="launch").inc()
            return launch
        if launch.deployer_wallet_id is None and deployer is not None:
            launch.deployer_wallet_id = deployer.id
        if launch.launched_at is None and launched_at is not None:
            launch.launched_at = launched_at
        if launch.initial_liquidity_usd is None and initial_liquidity_usd is not None:
            launch.initial_liquidity_usd = initial_liquidity_usd
        if launch.migrated_pool_id is None and migrated_pool is not None:
            launch.migrated_pool_id = migrated_pool.id
        if launchpad and launch.launchpad != launchpad[:64]:
            launch.launchpad = launchpad[:64]
        await self.session.flush()
        return launch

    async def record_performance(
        self,
        token: Token,
        *,
        source: str,
        price_usd: object = None,
        market_cap_usd: object = None,
        fdv_usd: object = None,
        liquidity_usd: object = None,
        volume_60m_usd: object = None,
        observed_at: datetime | None = None,
    ) -> TokenPerformance | None:
        price = _decimal(price_usd)
        liquidity = _decimal(liquidity_usd)
        volume = _decimal(volume_60m_usd)
        mcap = _decimal(market_cap_usd)
        fdv = _decimal(fdv_usd)
        if price is None and liquidity is None and volume is None and mcap is None and fdv is None:
            return None
        row = TokenPerformance(
            token_id=token.id,
            observed_at=observed_at or utcnow(),
            price_usd=price,
            market_cap_usd=mcap,
            fdv_usd=fdv,
            liquidity_usd=liquidity,
            volume_60m_usd=volume,
            source=source[:64],
        )
        self.session.add(row)
        await self.session.flush()
        INGESTION_RECORDS.labels(entity="token_performance").inc()
        return row

    async def record_transaction(
        self,
        slug: str,
        *,
        tx_hash: str,
        block_time: datetime,
        status: str,
        block_number: int | None = None,
        fee_native: Decimal | None = None,
        from_wallet: Wallet | None = None,
        to_wallet: Wallet | None = None,
        raw: dict[str, Any] | None = None,
        chain_status: str | None = None,
    ) -> Transaction | None:
        chain = await self.chain(slug)
        existing = await self.session.scalar(
            select(TransactionLedgerKey).where(
                TransactionLedgerKey.chain_id == chain.id,
                TransactionLedgerKey.tx_hash == tx_hash,
            )
        )
        if existing is not None:
            return None
        tx_id = uuid.uuid4()
        tx = Transaction(
            id=tx_id,
            block_time=block_time,
            chain_id=chain.id,
            tx_hash=tx_hash[:128],
            block_number=block_number,
            status=status
            if status in {"pending", "confirmed", "failed", "dropped"}
            else "confirmed",
            fee_native=fee_native,
            from_wallet_id=from_wallet.id if from_wallet else None,
            to_wallet_id=to_wallet.id if to_wallet else None,
            raw=raw,
            chain_status=chain_status,
        )
        try:
            async with self.session.begin_nested():
                self.session.add(tx)
                self.session.add(
                    TransactionLedgerKey(
                        chain_id=chain.id,
                        tx_hash=tx_hash[:128],
                        transaction_id=tx_id,
                        block_time=block_time,
                    )
                )
                await self.session.flush()
        except IntegrityError:
            return None
        INGESTION_RECORDS.labels(entity="transaction").inc()
        return tx

    async def record_balance(
        self,
        wallet: Wallet,
        token: Token,
        *,
        balance: Decimal,
        source: str,
        as_of: datetime | None = None,
    ) -> HistoricalBalance:
        row = HistoricalBalance(
            wallet_id=wallet.id,
            token_id=token.id,
            balance=balance,
            source=source[:64],
            as_of=as_of or utcnow(),
        )
        self.session.add(row)
        await self.session.flush()
        INGESTION_RECORDS.labels(entity="historical_balance").inc()
        return row

    async def save_checkpoint(
        self,
        *,
        worker_name: str,
        chain_slug: str,
        cursor: str,
        detail: dict[str, Any] | None = None,
    ) -> IngestionCheckpoint:
        row = await self.session.scalar(
            select(IngestionCheckpoint).where(
                IngestionCheckpoint.worker_name == worker_name,
                IngestionCheckpoint.chain_slug == chain_slug,
            )
        )
        now = utcnow()
        if row is None:
            row = IngestionCheckpoint(
                worker_name=worker_name,
                chain_slug=chain_slug,
                cursor=cursor[:128],
                detail=detail or {},
                heartbeat_at=now,
            )
            self.session.add(row)
        else:
            row.cursor = cursor[:128]
            row.detail = detail or {}
            row.heartbeat_at = now
        await self.session.flush()
        return row

    async def save_adapter_health(
        self,
        *,
        chain_slug: str,
        family: str,
        status: str,
        latest_ref: str | None,
        detail: dict[str, Any],
        market_data_reliable: bool,
    ) -> AdapterHealthSnapshot:
        row = await self.session.scalar(
            select(AdapterHealthSnapshot).where(AdapterHealthSnapshot.chain_slug == chain_slug)
        )
        now = utcnow()
        if row is None:
            row = AdapterHealthSnapshot(
                chain_slug=chain_slug,
                family=family,
                status=status,
                latest_ref=latest_ref,
                detail=detail,
                checked_at=now,
                market_data_reliable=market_data_reliable,
            )
            self.session.add(row)
        else:
            row.family = family
            row.status = status
            row.latest_ref = latest_ref
            row.detail = detail
            row.checked_at = now
            row.market_data_reliable = market_data_reliable
        await self.session.flush()
        return row
