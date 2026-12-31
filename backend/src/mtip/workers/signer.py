"""Isolated signer worker. Holds keys; never broadcasts mainnet transactions."""

from __future__ import annotations

import asyncio
import signal
from pathlib import Path

import uvicorn

from mtip.cache.redis import close_redis, get_redis, init_redis
from mtip.config import get_settings
from mtip.db.session import dispose_engine, get_session_factory, init_engine
from mtip.logging import configure_logging, get_logger
from mtip.signer.engine import SignerEngine

logger = get_logger(__name__)
HEARTBEAT_FILE = Path("/tmp/mtip-signer.heartbeat")  # noqa: S108
HEARTBEAT_KEY = "mtip:signer:heartbeat"
READY_KEY = "mtip:signer:ready"


async def run_worker() -> None:
    settings = get_settings()
    configure_logging(settings)
    init_engine(settings)
    await init_redis(settings)
    stop = asyncio.Event()

    def _request_stop(*_args: object) -> None:
        stop.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _request_stop)

    config = uvicorn.Config(
        "mtip.signer.app:app",
        host="0.0.0.0",  # noqa: S104  # nosec B104 - container bind address
        port=8010,
        log_level=settings.log_level.lower(),
        lifespan="on",
    )
    server = uvicorn.Server(config)
    logger.info("signer_worker_started", enabled=settings.signer_enabled)
    heartbeat_task = asyncio.create_task(
        _heartbeat_loop(settings.signer_heartbeat_ttl_seconds, stop)
    )
    server_task = asyncio.create_task(server.serve())
    try:
        await stop.wait()
    finally:
        server.should_exit = True
        heartbeat_task.cancel()
        for task in (heartbeat_task, server_task):
            try:
                await task
            except asyncio.CancelledError:
                pass
        await close_redis()
        await dispose_engine()
        logger.info("signer_worker_stopped")


async def _heartbeat_loop(ttl_seconds: int, stop: asyncio.Event) -> None:
    redis = get_redis()
    settings = get_settings()
    factory = get_session_factory()
    while not stop.is_set():
        async with factory() as session:
            engine = SignerEngine(settings, session)
            readiness = engine.readiness()
            if settings.signer_enabled and readiness["ready"]:
                from mtip.signer.registry import register_loaded_signing_keys

                await register_loaded_signing_keys(session, engine.keystore)
        await redis.set(HEARTBEAT_KEY, "ok", ttl_seconds=ttl_seconds)
        await redis.set(
            READY_KEY,
            "ready" if readiness["ready"] else "not_ready",
            ttl_seconds=ttl_seconds,
        )
        await asyncio.to_thread(HEARTBEAT_FILE.write_text, "ok", encoding="utf-8")
        try:
            await asyncio.wait_for(stop.wait(), timeout=15)
        except TimeoutError:
            continue


def main() -> None:
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
