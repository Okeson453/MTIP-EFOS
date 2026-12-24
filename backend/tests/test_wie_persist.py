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
from mtip.db.models.wallets import Wallet, WalletCluster, WalletClusterMember, WalletRelationship
from mtip.wie.persist import WieStore
from mtip.wie.types import evidence_payload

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
async def test_wie_store_persists_clusters_edges_and_reputation(session: AsyncSession) -> None:
    chain = await session.scalar(select(Chain).where(Chain.slug == "solana"))
    assert chain is not None
    store = WieStore(session)
    suffix = uuid.uuid4().hex[:8]
    wallet_a = await store.ensure_wallet(f"WieA{suffix}111111111111111111111111111"[:44])
    wallet_b = await store.ensure_wallet(f"WieB{suffix}111111111111111111111111111"[:44])
    now = utcnow()
    cluster = WalletCluster(
        chain_id=chain.id,
        name=f"cluster:test:{suffix}",
        cluster_type="connected_component",
        confidence="verified",
        method="connected_components",
        evidence=evidence_payload(method="connected_components"),
        member_count=2,
    )
    session.add(cluster)
    await session.flush()
    session.add(
        WalletClusterMember(
            cluster_id=cluster.id,
            wallet_id=wallet_a.id,
            membership_confidence="verified",
            evidence=evidence_payload(method="connected_components"),
        )
    )
    session.add(
        WalletClusterMember(
            cluster_id=cluster.id,
            wallet_id=wallet_b.id,
            membership_confidence="verified",
            evidence=evidence_payload(method="connected_components"),
        )
    )
    session.add(
        WalletRelationship(
            chain_id=chain.id,
            source_wallet_id=wallet_a.id,
            target_wallet_id=wallet_b.id,
            relationship_type="funded_by",
            strength="verified",
            evidence=evidence_payload(method="parsed_transfer", tx_hashes=["sig-persist"]),
            first_observed_at=now,
            last_observed_at=now,
        )
    )
    wallet_a.reputation_score = Decimal("61.00")
    wallet_a.reputation = {"score": "61.00", "identity": {"attributed": False}}
    wallet_a.fingerprint = {"launch_count": 1, "identity_attribution": False}
    await session.commit()

    stored_cluster = await session.scalar(
        select(WalletCluster).where(WalletCluster.name == f"cluster:test:{suffix}")
    )
    assert stored_cluster is not None
    assert stored_cluster.evidence["identity_attribution"] is False
    edge = await session.scalar(
        select(WalletRelationship).where(
            WalletRelationship.source_wallet_id == wallet_a.id,
            WalletRelationship.target_wallet_id == wallet_b.id,
            WalletRelationship.relationship_type == "funded_by",
        )
    )
    assert edge is not None
    assert edge.strength == "verified"
    stored_wallet = await session.scalar(select(Wallet).where(Wallet.id == wallet_a.id))
    assert stored_wallet is not None
    assert stored_wallet.reputation_score == Decimal("61.00")
    assert stored_wallet.fingerprint["identity_attribution"] is False
