"""Pump.fun intelligence worker: discovery, decode, persist, and heartbeats."""

from __future__ import annotations

import asyncio
import signal
from pathlib import Path

from mtip.cache.redis import close_redis, get_redis, init_redis
from mtip.chains.factory import build_adapters
from mtip.chains.solana.adapter import SolanaAdapter
from mtip.config import get_settings
from mtip.db.session import dispose_engine, get_session_factory, init_engine
from mtip.events.runtime import close_event_bus, get_event_bus, init_event_bus
from mtip.ingestion.publisher import IngestionPublisher
from mtip.logging import configure_logging, get_logger
from mtip.providers.cache import RedisCache
from mtip.providers.http import HttpProvider
from mtip.providers.market import PumpFunClient
from mtip.pumpfun.constants import HEARTBEAT_KEY
from mtip.pumpfun.engine import PumpFunEngine
from mtip.pumpfun.provider import PumpFunProvider
from mtip.pumpfun.reconnect import reconnect_async

logger = get_logger(__name__)
HEARTBEAT_FILE = Path("/tmp/mtip-pumpfun.heartbeat")  # noqa: S108


async def run_worker() -> None:
    settings = get_settings()
    configure_logging(settings)
    if not settings.pumpfun_enabled:
        logger.warning("pumpfun_disabled")
        return

    init_engine(settings)
    await init_redis(settings)
    await init_event_bus(settings)
    redis = get_redis()
    http = HttpProvider(settings, cache=RedisCache(redis))
    adapters = build_adapters(settings, http)
    adapter = adapters["solana"]
    if not isinstance(adapter, SolanaAdapter):
        raise RuntimeError("Solana adapter is required for Pump.fun intelligence")
    stop = asyncio.Event()

    def _request_stop(*_args: object) -> None:
        stop.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _request_stop)

    logger.info("pumpfun_worker_started", interval=settings.pumpfun_interval_seconds)
    heartbeat_task = asyncio.create_task(
        _heartbeat_loop(settings.pumpfun_heartbeat_ttl_seconds, stop)
    )
    try:
        while not stop.is_set():
            factory = get_session_factory()
            try:
                async with factory() as session:
                    engine = PumpFunEngine(
                        settings,
                        session,
                        PumpFunProvider(settings, adapter, PumpFunClient(settings, http)),
                        IngestionPublisher(get_event_bus(), redis, producer="pumpfun"),
                    )
                    summary = await reconnect_async(
                        engine.run_cycle,
                        max_retries=settings.provider_max_retries,
                        base_ms=settings.provider_retry_base_ms,
                    )
                    await session.commit()
                    logger.info(
                        "pumpfun_cycle_completed",
                        **{k: summary[k] for k in ("created", "trades", "duplicates", "failures")},
                    )
                await asyncio.to_thread(HEARTBEAT_FILE.write_text, "ok", encoding="utf-8")
            except Exception as exc:  # noqa: BLE001
                logger.error("pumpfun_cycle_failed", error=str(exc))
            try:
                await asyncio.wait_for(stop.wait(), timeout=settings.pumpfun_interval_seconds)
            except TimeoutError:
                continue
    finally:
        heartbeat_task.cancel()
        try:
            await heartbeat_task
        except asyncio.CancelledError:
            pass
        await http.aclose()
        await close_event_bus()
        await close_redis()
        await dispose_engine()
        logger.info("pumpfun_worker_stopped")


async def _heartbeat_loop(ttl_seconds: int, stop: asyncio.Event) -> None:
    redis = get_redis()
    while not stop.is_set():
        await redis.set(HEARTBEAT_KEY, "ok", ttl_seconds=ttl_seconds)
        await asyncio.to_thread(HEARTBEAT_FILE.write_text, "ok", encoding="utf-8")
        try:
            await asyncio.wait_for(stop.wait(), timeout=15)
        except TimeoutError:
            continue


def main() -> None:
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
