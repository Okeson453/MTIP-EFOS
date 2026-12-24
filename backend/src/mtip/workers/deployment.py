"""Deployment worker: heartbeats, DLQ persistence, and overnight reconciliation."""

from __future__ import annotations

import asyncio
import signal
from pathlib import Path

from mtip.cache.redis import close_redis, get_redis, init_redis
from mtip.config import get_settings
from mtip.db.session import dispose_engine, get_session_factory, init_engine
from mtip.deployment.readiness import collect_readiness
from mtip.deployment.reliability import persist_redis_dlq, run_reconciliation
from mtip.deployment.types import HEARTBEAT_KEY
from mtip.events.runtime import close_event_bus, init_event_bus
from mtip.logging import configure_logging, get_logger

logger = get_logger(__name__)
HEARTBEAT_FILE = Path("/tmp/mtip-deployment.heartbeat")  # noqa: S108


async def run_worker() -> None:
    settings = get_settings()
    configure_logging(settings)
    if not settings.deployment_enabled:
        logger.warning("deployment_worker_disabled")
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

    logger.info("deployment_worker_started", interval=settings.deployment_interval_seconds)
    heartbeat_task = asyncio.create_task(
        _heartbeat_loop(settings.deployment_heartbeat_ttl_seconds, stop)
    )
    try:
        while not stop.is_set():
            factory = get_session_factory()
            try:
                async with factory() as session:
                    await persist_redis_dlq(session, get_redis())
                    await run_reconciliation(session)
                    await collect_readiness(
                        session,
                        settings=settings,
                        redis=get_redis(),
                    )
                    await session.commit()
                await asyncio.to_thread(HEARTBEAT_FILE.write_text, "ok", encoding="utf-8")
            except Exception as exc:  # noqa: BLE001
                logger.error("deployment_cycle_failed", error=str(exc))
            try:
                await asyncio.wait_for(stop.wait(), timeout=settings.deployment_interval_seconds)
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
        logger.info("deployment_worker_stopped")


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
