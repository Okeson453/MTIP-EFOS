from __future__ import annotations

import os
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from mtip.config import get_settings, reset_settings_cache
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


@pytest.mark.asyncio
async def test_persist_token_pair_tx_and_checkpoint(session: AsyncSession) -> None:
    store = IngestionStore(session)
    token_a = await store.upsert_token(
        "solana",
        "TestMintAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
        symbol="TSTA",
        decimals=6,
        mint_authority_revoked=True,
        freeze_authority_revoked=True,
    )
    token_b = await store.upsert_token(
        "solana",
        "TestMintBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB",
        symbol="TSTB",
        decimals=9,
    )
    pair = await store.upsert_pair(
        "solana",
        pair_address="TestPairCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCC",
        venue="raydium",
        base=token_a,
        quote=token_b,
    )
    assert pair is not None
    pool = await store.upsert_pool(
        "solana",
        pool_address="TestPairCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCC",
        dex="raydium",
        token_a=token_a,
        token_b=token_b,
        pair=pair,
        pool_type="amm",
    )
    assert pool.lp_locked is None
    wallet = await store.upsert_wallet("solana", "TestWalletDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDD")
    await store.record_balance(wallet, token_a, balance=Decimal("1000"), source="solana-rpc")
    first = await store.record_transaction(
        "solana",
        tx_hash="TestSigEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEE",
        block_time=datetime.now(UTC),
        status="confirmed",
        block_number=1,
    )
    second = await store.record_transaction(
        "solana",
        tx_hash="TestSigEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEEE",
        block_time=datetime.now(UTC),
        status="confirmed",
        block_number=1,
    )
    assert first is not None
    assert second is None
    checkpoint = await store.save_checkpoint(
        worker_name="test-worker",
        chain_slug="solana",
        cursor="123",
        detail={"source": "test"},
    )
    assert checkpoint.cursor == "123"
    await session.commit()
