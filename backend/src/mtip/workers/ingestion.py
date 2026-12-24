"""Ingestion worker process with heartbeat, checkpoints, and graceful shutdown."""

from __future__ import annotations

import asyncio
import signal
from pathlib import Path

from mtip.cache.redis import close_redis, get_redis, init_redis
from mtip.config import get_settings
from mtip.db.session import dispose_engine, get_session_factory, init_engine
from mtip.events.runtime import close_event_bus, get_event_bus, init_event_bus
from mtip.ingestion.pipeline import IngestionPipeline
from mtip.ingestion.publisher import IngestionPublisher
from mtip.logging import configure_logging, get_logger
from mtip.providers.cache import RedisCache
from mtip.providers.http import HttpProvider
from mtip.providers.integrity import IntegrityStore

logger = get_logger(__name__)
HEARTBEAT_FILE = Path("/tmp/mtip-ingestion.heartbeat")  # noqa: S108


async def run_worker() -> None:
    settings = get_settings()
    configure_logging(settings)
    if not settings.ingestion_enabled:
        logger.warning("ingestion_disabled")
        return

    init_engine(settings)
    await init_redis(settings)
    await init_event_bus(settings)
    redis = get_redis()
    http = HttpProvider(settings, cache=RedisCache(redis))
    stop = asyncio.Event()

    def _request_stop(*_args: object) -> None:
        stop.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _request_stop)

    logger.info("ingestion_worker_started", interval=settings.ingestion_interval_seconds)
    try:
        while not stop.is_set():
            factory = get_session_factory()
            try:
                async with factory() as session:
                    pipeline = IngestionPipeline(
                        settings,
                        session,
                        http,
                        IngestionPublisher(get_event_bus(), redis),
                        IntegrityStore(redis),
                    )
                    await pipeline.run_cycle()
                await asyncio.to_thread(HEARTBEAT_FILE.write_text, "ok", encoding="utf-8")
            except Exception as exc:  # noqa: BLE001
                logger.error("ingestion_cycle_failed", error=str(exc))
            try:
                await asyncio.wait_for(stop.wait(), timeout=settings.ingestion_interval_seconds)
            except TimeoutError:
                continue
    finally:
        await http.aclose()
        await close_event_bus()
        await close_redis()
        await dispose_engine()
        logger.info("ingestion_worker_stopped")


def main() -> None:
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
