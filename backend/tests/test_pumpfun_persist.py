"""Pump.fun persistence, dedupe, and checkpoint recovery against Postgres."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from mtip.config import get_settings
from mtip.db.session import dispose_engine, get_session_factory, init_engine
from mtip.pumpfun.persist import PumpfunStore

pytestmark = pytest.mark.integration


async def _db_ready() -> bool:
    init_engine(get_settings())
    factory = get_session_factory()
    try:
        async with factory() as session:
            await session.execute(text("select 1"))
        return True
    except Exception:
        return False


@pytest.mark.asyncio
async def test_pumpfun_persist_dedupes_events_and_recovers_checkpoint() -> None:
    if not await _db_ready():
        pytest.skip("database is not available")
    factory = get_session_factory()
    async with factory() as session:
        await session.execute(
            text(
                "delete from pumpfun_events "
                "where idempotency_key = 'pumpfun.tx:test-persist-signature'"
            )
        )
        await session.execute(
            text("delete from pumpfun_trades where signature = 'test-persist-signature'")
        )
        await session.commit()
        store = PumpfunStore(session)
        first = await store.record_event(
            idempotency_key="pumpfun.tx:test-persist-signature",
            event_type="pumpfun.tx.decoded",
            signature="test-persist-signature",
            mint="7ZR2fU4GPL8dd7CaTLANzTRCuop6fVrwNRxeNd3ipump",
            slot=1,
            payload={"ok": True},
        )
        second = await store.record_event(
            idempotency_key="pumpfun.tx:test-persist-signature",
            event_type="pumpfun.tx.decoded",
            signature="test-persist-signature",
            mint="7ZR2fU4GPL8dd7CaTLANzTRCuop6fVrwNRxeNd3ipump",
            slot=1,
            payload={"ok": True},
        )
        await store.upsert_token(
            {
                "mint": "7ZR2fU4GPL8dd7CaTLANzTRCuop6fVrwNRxeNd3ipump",
                "creator_wallet": "8P3DiQgQgJvARzrDk8jxwy8mTU4g6JxvJ94khUJoVVRg",
                "symbol": "133.7K",
                "lifecycle": "bonding_curve",
            }
        )
        inserted = await store.insert_trade(
            {
                "signature": "test-persist-signature",
                "mint": "7ZR2fU4GPL8dd7CaTLANzTRCuop6fVrwNRxeNd3ipump",
                "wallet": "8P3DiQgQgJvARzrDk8jxwy8mTU4g6JxvJ94khUJoVVRg",
                "side": "buy",
                "token_amount": 1,
                "sol_amount_lamports": 1,
                "status": "confirmed",
            }
        )
        duplicate_trade = await store.insert_trade(
            {
                "signature": "test-persist-signature",
                "mint": "7ZR2fU4GPL8dd7CaTLANzTRCuop6fVrwNRxeNd3ipump",
                "wallet": "8P3DiQgQgJvARzrDk8jxwy8mTU4g6JxvJ94khUJoVVRg",
                "side": "buy",
                "status": "confirmed",
            }
        )
        await store.save_checkpoint("cursor-1", {"created": 1})
        checkpoint = await store.load_checkpoint()
        await session.commit()
    await dispose_engine()
    assert first is True
    assert second is False
    assert inserted is True
    assert duplicate_trade is False
    assert checkpoint is not None
    assert checkpoint.cursor == "cursor-1"
