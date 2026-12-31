"""Worker disable, heartbeat, and invalid-event recovery coverage."""

from __future__ import annotations

import asyncio
import importlib
from uuid import uuid4

import pytest

from mtip.cache.redis import close_redis, get_redis, init_redis
from mtip.config import get_settings, reset_settings_cache
from mtip.events.runtime import close_event_bus, init_event_bus

WORKER_FLAGS = {
    "mtip.workers.rme": "rme_enabled",
    "mtip.workers.mle": "mle_enabled",
    "mtip.workers.htis": "htis_enabled",
    "mtip.workers.wie": "wie_enabled",
    "mtip.workers.mse": "mse_enabled",
    "mtip.workers.mae": "mae_enabled",
    "mtip.workers.tae": "tae_enabled",
    "mtip.workers.hre": "hre_enabled",
    "mtip.workers.aal": "aal_enabled",
    "mtip.workers.mcie": "mcie_enabled",
    "mtip.workers.ingestion": "ingestion_enabled",
    "mtip.workers.pumpfun": "pumpfun_enabled",
    "mtip.workers.deployment": "deployment_enabled",
}


@pytest.mark.asyncio
@pytest.mark.parametrize(("module_name", "flag"), sorted(WORKER_FLAGS.items()))
async def test_workers_exit_cleanly_when_disabled(
    monkeypatch: pytest.MonkeyPatch, module_name: str, flag: str
) -> None:
    reset_settings_cache()
    module = importlib.import_module(module_name)
    settings = get_settings().model_copy(update={flag: False})
    monkeypatch.setattr(module, "get_settings", lambda: settings)
    await module.run_worker()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_rme_heartbeat_and_invalid_event_are_fail_closed() -> None:
    reset_settings_cache()
    settings = get_settings()
    await init_redis(settings)
    await init_event_bus(settings)
    from mtip.db.session import dispose_engine, init_engine
    from mtip.workers import rme

    init_engine(settings)
    stop = asyncio.Event()
    task = asyncio.create_task(rme._heartbeat_loop(30, stop))
    try:
        await asyncio.sleep(0.2)
        assert await get_redis().get(rme.HEARTBEAT_KEY) == "ok"
        await rme._handle_message("not-an-event")
        await rme._handle_message({"event_type": "broken"})
        await rme._handle_message(
            {
                "event_id": str(uuid4()),
                "event_type": "mae.proposal.created",
                "correlation_id": str(uuid4()),
                "idempotency_key": f"rme-test-{uuid4().hex}",
                "producer": "mae",
                "payload": {},
                "occurred_at": "not-a-timestamp",
            }
        )
    finally:
        stop.set()
        await task
        await close_event_bus()
        await close_redis()
        await dispose_engine()
