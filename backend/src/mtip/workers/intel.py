"""Specialist intelligence worker. Failures stay isolated per component."""

from __future__ import annotations

import asyncio
import signal
from pathlib import Path

from mtip.cache.redis import close_redis, get_redis, init_redis
from mtip.config import get_settings
from mtip.db.session import dispose_engine, get_session_factory, init_engine
from mtip.events.runtime import close_event_bus, get_event_bus, init_event_bus
from mtip.ingestion.publisher import IngestionPublisher
from mtip.intel.coordinator import SpecialistCoordinator
from mtip.logging import configure_logging, get_logger

logger = get_logger(__name__)
HEARTBEAT_FILE = Path("/tmp/mtip-specialists.heartbeat")  # noqa: S108
HEARTBEAT_KEY = "mtip:specialists:heartbeat"


async def run_worker() -> None:
    settings = get_settings()
    configure_logging(settings)
    if not settings.specialist_enabled:
        logger.warning("specialists_disabled")
        return

    init_engine(settings)
    await init_redis(settings)
    await init_event_bus(settings)
    redis = get_redis()
    stop = asyncio.Event()

    def _request_stop(*_args: object) -> None:
        stop.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _request_stop)

    logger.info("specialist_worker_started", interval=settings.specialist_interval_seconds)
    heartbeat_task = asyncio.create_task(
        _heartbeat_loop(settings.specialist_heartbeat_ttl_seconds, stop)
    )
    try:
        while not stop.is_set():
            factory = get_session_factory()
            try:
                async with factory() as session:
                    summary = await SpecialistCoordinator(
                        session,
                        settings,
                        IngestionPublisher(get_event_bus(), redis, producer="specialists"),
                    ).run_cycle()
                    logger.info(
                        "specialist_cycle_completed",
                        failed=summary.get("failed"),
                        suspended=summary.get("suspended"),
                    )
                await asyncio.to_thread(HEARTBEAT_FILE.write_text, "ok", encoding="utf-8")
            except Exception as exc:  # noqa: BLE001
                logger.error("specialist_cycle_failed", error=str(exc))
            try:
                await asyncio.wait_for(stop.wait(), timeout=settings.specialist_interval_seconds)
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
        logger.info("specialist_worker_stopped")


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
