from __future__ import annotations

import os
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from mtip.config import get_settings, reset_settings_cache
from mtip.core.time import utcnow
from mtip.db.models.chains import Chain
from mtip.db.models.wallets import WalletPerformance
from mtip.htis.persist import HtisStore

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
async def test_htis_store_registers_watchlist_and_performance(session: AsyncSession) -> None:
    chain = await session.scalar(select(Chain).where(Chain.slug == "solana"))
    assert chain is not None
    store = HtisStore(session)
    address = "11111111111111111111111111111111"
    wallet = await store.register_wallet(
        address,
        source="manual",
        label="persist-test",
        tags=["alpha"],
        monitored=True,
    )
    assert wallet.source == "manual"
    assert wallet.is_monitored is True
    watchlist = await store.create_watchlist(f"wl-{uuid.uuid4().hex[:8]}")
    await store.add_watchlist_member(watchlist, wallet)
    job = await store.queue_job(wallet)
    assert job.status == "queued"
    as_of = utcnow()
    row = await store.save_performance(
        wallet,
        window="90d",
        as_of=as_of,
        metrics={
            "win_rate": Decimal("0.5"),
            "average_roi": Decimal("0.1"),
            "median_roi": Decimal("0.1"),
            "realized_pnl_usd": Decimal("12.5"),
            "profit_factor": Decimal("1.4"),
            "max_drawdown": Decimal("0.2"),
            "trade_count": 4,
            "includes_unrealized_only": False,
            "average_winning_trade_usd": Decimal("8"),
            "average_losing_trade_usd": Decimal("-3"),
            "sharpe_ratio": Decimal("0.7"),
            "sortino_ratio": Decimal("0.9"),
            "median_hold_seconds": Decimal("3600"),
            "early_entry_accuracy": Decimal("0.5"),
            "exit_efficiency": Decimal("1.1"),
            "consistency_score": Decimal("0.6"),
            "unrealized_pnl_usd": Decimal("1"),
            "profitable": True,
            "priced_trade_count": 4,
        },
        classifications=["smart_money"],
        completeness={"complete": False, "reasons": ["truncated"]},
        activity={"buy_count": 2},
    )
    assert row.profitable is False
    assert row.data_complete is False
    loaded = await session.scalar(select(WalletPerformance).where(WalletPerformance.id == row.id))
    assert loaded is not None
    trader = await store.upsert_trader(wallet, "smart_money")
    assert trader.primary_wallet_id == wallet.id
