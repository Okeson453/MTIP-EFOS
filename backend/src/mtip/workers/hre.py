"""HRE worker: historical replay, backtesting, paper trading, and shadow portfolios."""

from __future__ import annotations

import asyncio
import signal
from pathlib import Path

from mtip.cache.redis import close_redis, get_redis, init_redis
from mtip.config import get_settings
from mtip.db.session import dispose_engine, get_session_factory, init_engine
from mtip.events.runtime import close_event_bus, get_event_bus, init_event_bus
from mtip.hre.engine import HreEngine
from mtip.ingestion.publisher import IngestionPublisher
from mtip.logging import configure_logging, get_logger

logger = get_logger(__name__)
HEARTBEAT_FILE = Path("/tmp/mtip-hre.heartbeat")  # noqa: S108
HEARTBEAT_KEY = "mtip:hre:heartbeat"


async def run_worker() -> None:
    settings = get_settings()
    configure_logging(settings)
    if not settings.hre_enabled:
        logger.warning("hre_disabled")
        return

    init_engine(settings)
    await init_redis(settings)
    await init_event_bus(settings)
    stop = asyncio.Event()

    def _request_stop(*_args: object) -> None:
        stop.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _request_stop)

    logger.info("hre_worker_started", interval=settings.hre_interval_seconds)
    heartbeat_task = asyncio.create_task(_heartbeat_loop(settings.hre_heartbeat_ttl_seconds, stop))
    try:
        while not stop.is_set():
            factory = get_session_factory()
            last_error: Exception | None = None
            for attempt in range(3):
                try:
                    async with factory() as session:
                        engine = HreEngine(
                            settings,
                            session,
                            IngestionPublisher(get_event_bus(), get_redis(), producer="hre"),
                            get_redis(),
                        )
                        await engine.run_cycle()
                    await asyncio.to_thread(HEARTBEAT_FILE.write_text, "ok", encoding="utf-8")
                    last_error = None
                    break
                except Exception as exc:  # noqa: BLE001
                    last_error = exc
                    message = str(exc).lower()
                    retryable = "deadlock" in message or "uniqueviolation" in message
                    if retryable and attempt < 2:
                        logger.warning("hre_cycle_retry", attempt=attempt + 1, error=str(exc))
                        await asyncio.sleep(0.4 * (attempt + 1))
                        continue
                    break
            if last_error is not None:
                logger.error("hre_cycle_failed", error=str(last_error))
            try:
                await asyncio.wait_for(stop.wait(), timeout=settings.hre_interval_seconds)
            except TimeoutError:
                continue
    finally:
        heartbeat_task.cancel()
        try:
            await heartbeat_task
        except asyncio.CancelledError:
            pass
        await close_event_bus()
        await close_redis()
        await dispose_engine()
        logger.info("hre_worker_stopped")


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
