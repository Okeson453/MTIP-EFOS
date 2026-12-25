"""Behavioral engine cycles for HTIS, WIE, MSE, MAE, and TAE."""

from __future__ import annotations

import os
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from mtip.cache.redis import close_redis, get_redis, init_redis
from mtip.config import get_settings, reset_settings_cache
from mtip.events.bus import InMemoryEventBus
from mtip.ingestion.publisher import IngestionPublisher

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
    await init_redis(get_settings())
    engine = create_async_engine(get_settings().database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as db:
        yield db
        await db.rollback()
    await engine.dispose()
    await close_redis()


class _SilentAdapter:
    slug = "solana"

    async def get_signatures(self, *_args: Any, **_kwargs: Any) -> list[Any]:
        return []


class _SilentJupiter:
    async def price(self, *_args: Any, **_kwargs: Any) -> None:
        return None


@pytest.mark.asyncio
async def test_wie_mse_tae_mae_cycles_complete_without_live_execution(
    session: AsyncSession,
) -> None:
    settings = get_settings().model_copy(
        update={"mse_token_limit": 2, "wie_tx_limit": 20, "mae_token_limit": 2}
    )
    bus = InMemoryEventBus()
    await bus.start()
    publisher = IngestionPublisher(bus, get_redis(), producer="audit")

    from mtip.mae.orchestrator import MaeOrchestrator
    from mtip.mse.engine import MseEngine
    from mtip.tae.engine import TaeEngine
    from mtip.wie.engine import WieEngine

    wie = await WieEngine(settings, session, publisher).run_cycle()
    assert "nodes" in wie
    mse = await MseEngine(settings, session, publisher, get_redis()).run_cycle()
    assert "regime" in mse
    tae = await TaeEngine(settings, session, publisher, get_redis()).run_cycle()
    assert isinstance(tae, dict)
    mae_summary = await MaeOrchestrator(settings, session, publisher, get_redis()).run_cycle()
    assert isinstance(mae_summary, dict)
    await session.commit()


@pytest.mark.asyncio
async def test_htis_cycle_discovers_without_inventing_history(session: AsyncSession) -> None:
    settings = get_settings().model_copy(update={"htis_wallet_limit": 0})
    bus = InMemoryEventBus()
    await bus.start()
    publisher = IngestionPublisher(bus, get_redis(), producer="audit")
    from mtip.htis.engine import HtisEngine

    summary = await HtisEngine(
        settings,
        session,
        _SilentAdapter(),  # type: ignore[arg-type]
        publisher,
        _SilentJupiter(),  # type: ignore[arg-type]
    ).run_cycle()
    assert summary["queued"] == 0
    assert summary["reconstructed"] == 0
    await session.commit()
