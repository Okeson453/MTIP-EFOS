"""Paper capital falls back to settings when the risk config value is unset."""

from __future__ import annotations

import os
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from mtip.config import get_settings, reset_settings_cache
from mtip.db.models.risk import RiskConfig
from mtip.rme.persist import RmeStore

pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_null_db_paper_capital_uses_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    if os.getenv("MTIP_SKIP_INTEGRATION") == "1":
        pytest.skip("integration disabled")
    monkeypatch.setenv("MTIP_PAPER_CAPITAL_USD", "1000")
    reset_settings_cache()
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception:
        await engine.dispose()
        pytest.skip("database is not available")
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session:
        config = await session.scalar(select(RiskConfig).where(RiskConfig.profile == "default"))
        if config is None:
            await engine.dispose()
            pytest.skip("risk config is not present")
        previous = config.paper_capital_usd
        config.paper_capital_usd = None
        await session.commit()
        try:
            limits = await RmeStore(session).load_limits(settings)
            assert limits.paper_capital_usd == Decimal("1000")
            config.paper_capital_usd = Decimal("2500")
            await session.commit()
            configured = await RmeStore(session).load_limits(settings)
            assert configured.paper_capital_usd == Decimal("2500")
        finally:
            config.paper_capital_usd = previous
            await session.commit()
    await engine.dispose()
    reset_settings_cache()
