from __future__ import annotations

import asyncio
import os
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from mtip.aal.audit import verify_audit_chain
from mtip.config import get_settings, reset_settings_cache
from mtip.security.audit import GENESIS_HASH, compute_event_hash, record_audit_event, sha256_hex


def test_audit_hash_chain_is_deterministic() -> None:
    payload_hash = sha256_hex('{"ok":true}')
    first = compute_event_hash(
        prev_hash=GENESIS_HASH,
        occurred_at="2026-12-24T00:00:00+00:00",
        actor="system",
        action="identity.owner_bootstrapped",
        resource_type="user",
        resource_id="abc",
        payload_hash=payload_hash,
    )
    second = compute_event_hash(
        prev_hash=first,
        occurred_at="2026-12-24T00:00:01+00:00",
        actor="owner@localhost",
        action="auth.login_succeeded",
        resource_type="user",
        resource_id="abc",
        payload_hash=payload_hash,
    )
    assert first != second
    assert len(first) == 64
    replay = compute_event_hash(
        prev_hash=GENESIS_HASH,
        occurred_at="2026-12-24T00:00:00+00:00",
        actor="system",
        action="identity.owner_bootstrapped",
        resource_type="user",
        resource_id="abc",
        payload_hash=payload_hash,
    )
    assert replay == first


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


@pytest.mark.asyncio
@pytest.mark.integration
async def test_concurrent_audit_writes_keep_a_single_chain() -> None:
    reset_settings_cache()
    if os.getenv("MTIP_SKIP_INTEGRATION") == "1" or not await _database_available():
        pytest.skip("database is not available")
    marker = uuid.uuid4().hex
    engine = create_async_engine(get_settings().database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async def _write(index: int) -> None:
        async with factory() as session:
            await record_audit_event(
                session,
                actor="audit-concurrency-test",
                action="audit.concurrent_write",
                resource_type="audit_chain",
                resource_id=marker,
                payload={"index": index, "marker": marker},
            )
            await session.commit()

    await asyncio.gather(*[_write(index) for index in range(8)])
    async with factory() as session:
        verified = await verify_audit_chain(session)
    await engine.dispose()
    assert verified["ok"] is True, verified
