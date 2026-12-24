from __future__ import annotations

import asyncio
import os
import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from mtip.config import get_settings, reset_settings_cache
from mtip.db.models.infra import TransactionLedgerKey
from mtip.db.models.ingestion import IngestionCheckpoint
from mtip.db.models.market import LiquidityPool, Token, TradingPair
from mtip.db.models.wallets import HistoricalBalance, Transaction, Wallet
from mtip.ingestion.persist import IngestionStore

pytestmark = pytest.mark.integration


async def _database_available() -> bool:
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
    finally:
        await engine.dispose()


@pytest.fixture
async def session() -> AsyncSession:
    reset_settings_cache()
    if os.getenv("MTIP_SKIP_INTEGRATION") == "1" or not await _database_available():
        pytest.skip("database is not available")
    engine = create_async_engine(get_settings().database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as db:
        yield db
        await db.rollback()
    await engine.dispose()


async def _cleanup_persist_fixture(session: AsyncSession, suffix: str) -> None:
    token_a = f"TestMintA{suffix}"
    token_b = f"TestMintB{suffix}"
    pair_address = f"TestPairC{suffix}"
    wallet_address = f"TestWalletD{suffix}"
    tx_hash = f"TestSigE{suffix}"
    token_ids = list(
        await session.scalars(select(Token.id).where(Token.address.in_([token_a, token_b])))
    )
    wallet_ids = list(
        await session.scalars(select(Wallet.id).where(Wallet.address == wallet_address))
    )
    if wallet_ids:
        await session.execute(
            delete(HistoricalBalance).where(HistoricalBalance.wallet_id.in_(wallet_ids))
        )
    if token_ids:
        await session.execute(
            delete(HistoricalBalance).where(HistoricalBalance.token_id.in_(token_ids))
        )
    await session.execute(delete(LiquidityPool).where(LiquidityPool.pool_address == pair_address))
    await session.execute(delete(TradingPair).where(TradingPair.pair_address == pair_address))
    await session.execute(delete(Transaction).where(Transaction.tx_hash == tx_hash))
    await session.execute(
        delete(TransactionLedgerKey).where(TransactionLedgerKey.tx_hash == tx_hash)
    )
    if wallet_ids:
        await session.execute(delete(Wallet).where(Wallet.id.in_(wallet_ids)))
    if token_ids:
        await session.execute(delete(Token).where(Token.id.in_(token_ids)))
    worker_name = f"test-worker-{suffix}"
    await session.execute(
        delete(IngestionCheckpoint).where(IngestionCheckpoint.worker_name == worker_name)
    )
    await session.commit()


@pytest.mark.asyncio
async def test_persist_token_pair_tx_and_checkpoint(session: AsyncSession) -> None:
    suffix = uuid.uuid4().hex[:24]
    token_a_address = f"TestMintA{suffix}"
    token_b_address = f"TestMintB{suffix}"
    pair_address = f"TestPairC{suffix}"
    wallet_address = f"TestWalletD{suffix}"
    tx_hash = f"TestSigE{suffix}"
    worker_name = f"test-worker-{suffix}"
    store = IngestionStore(session)
    try:
        token_a = await store.upsert_token(
            "solana",
            token_a_address,
            symbol="TSTA",
            decimals=6,
            mint_authority_revoked=True,
            freeze_authority_revoked=True,
        )
        token_b = await store.upsert_token(
            "solana",
            token_b_address,
            symbol="TSTB",
            decimals=9,
        )
        pair = await store.upsert_pair(
            "solana",
            pair_address=pair_address,
            venue="raydium",
            base=token_a,
            quote=token_b,
        )
        assert pair is not None
        pool = await store.upsert_pool(
            "solana",
            pool_address=pair_address,
            dex="raydium",
            token_a=token_a,
            token_b=token_b,
            pair=pair,
            pool_type="amm",
        )
        assert pool.lp_locked is None
        wallet = await store.upsert_wallet("solana", wallet_address)
        await store.record_balance(wallet, token_a, balance=Decimal("1000"), source="solana-rpc")
        first = await store.record_transaction(
            "solana",
            tx_hash=tx_hash,
            block_time=datetime.now(UTC),
            status="confirmed",
            block_number=1,
        )
        second = await store.record_transaction(
            "solana",
            tx_hash=tx_hash,
            block_time=datetime.now(UTC),
            status="confirmed",
            block_number=1,
        )
        assert first is not None
        assert second is None
        checkpoint = await store.save_checkpoint(
            worker_name=worker_name,
            chain_slug="solana",
            cursor="123",
            detail={"source": "test"},
        )
        assert checkpoint.cursor == "123"
        await session.commit()
    finally:
        await _cleanup_persist_fixture(session, suffix)


@pytest.mark.asyncio
async def test_concurrent_token_upsert_is_idempotent(session: AsyncSession) -> None:
    suffix = uuid.uuid4().hex[:24]
    address = f"TestMintA{suffix}"
    engine = create_async_engine(get_settings().database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async def _upsert() -> uuid.UUID:
        async with factory() as db:
            token = await IngestionStore(db).upsert_token("solana", address, symbol="RACE")
            await db.commit()
            return token.id

    try:
        first_id, second_id = await asyncio.gather(_upsert(), _upsert())
        assert first_id == second_id
    finally:
        await _cleanup_persist_fixture(session, suffix)
        await engine.dispose()
