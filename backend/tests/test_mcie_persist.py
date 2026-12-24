from __future__ import annotations

import os
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from mtip.config import Settings, get_settings, reset_settings_cache
from mtip.db.models.chains import Chain
from mtip.db.models.market import Token
from mtip.db.models.mcie import DiscoverySignal, McieScreeningConfig, TokenIntelligenceReport
from mtip.mcie.persist import McieStore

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
async def test_mcie_store_persists_report_signal_and_thresholds(session: AsyncSession) -> None:
    chain = await session.scalar(select(Chain).where(Chain.slug == "solana"))
    assert chain is not None
    suffix = uuid.uuid4().hex[:8]
    token = Token(chain_id=chain.id, address=f"McieMint{suffix}", symbol="TST", name="Test")
    session.add(token)
    await session.flush()
    store = McieStore(session)
    settings = Settings(
        _env_file=None,
        database_url=get_settings().database_url,
    )
    thresholds = await store.load_thresholds(settings)
    assert thresholds.top10_holder_max_pct == Decimal("0.25")
    assert thresholds.min_volume_60m_usd == Decimal("40000")
    saved = await store.save_thresholds(
        {
            "top10_holder_max_pct": Decimal("0.20"),
            "min_volume_60m_usd": Decimal("50000"),
            "require_mint_revoked": True,
            "require_freeze_revoked": True,
            "require_lp_lock_or_burn": True,
            "require_developer_check": True,
            "require_bundled_evaluation": True,
        }
    )
    assert saved.min_volume_60m_usd == Decimal("50000")
    report = await store.upsert_report(
        token,
        verdict="quarantine",
        market_cap_usd=None,
        fdv_usd=None,
        liquidity_usd=None,
        volume_60m_usd=None,
        holder_distribution={},
        security_assessment={"checks": {"mint_authority": {"status": "unverified"}}},
        developer_reputation={"status": "unverified"},
        screening={"verdict": "quarantine", "unverified": ["mint_authority"]},
        discovery={"signals": []},
        wallet_activity={},
        risk_classification="unknown",
    )
    assert report.verdict == "quarantine"
    first = await store.record_signal(
        chain_id=chain.id,
        token_id=token.id,
        signal_type="token_seen",
        idempotency_key=f"seen:{token.address}",
        source="test",
        detail={"address": token.address},
    )
    second = await store.record_signal(
        chain_id=chain.id,
        token_id=token.id,
        signal_type="token_seen",
        idempotency_key=f"seen:{token.address}",
        source="test",
        detail={"address": token.address},
    )
    assert first is not None
    assert second is None
    await session.flush()
    loaded = await session.scalar(
        select(TokenIntelligenceReport).where(TokenIntelligenceReport.token_id == token.id)
    )
    assert loaded is not None
    assert loaded.security_assessment["checks"]["mint_authority"]["status"] == "unverified"
    await session.execute(delete(DiscoverySignal).where(DiscoverySignal.token_id == token.id))
    await session.execute(
        delete(TokenIntelligenceReport).where(TokenIntelligenceReport.token_id == token.id)
    )
    await session.execute(delete(Token).where(Token.id == token.id))
    config = await session.scalar(
        select(McieScreeningConfig).where(McieScreeningConfig.profile == "default")
    )
    if config is not None:
        config.top10_holder_max_pct = Decimal("0.25")
        config.min_volume_60m_usd = Decimal("40000")
    await session.commit()
