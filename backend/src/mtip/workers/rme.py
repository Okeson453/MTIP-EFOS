"""RME worker: deterministic risk monitoring, assessments, and heartbeats."""

from __future__ import annotations

import asyncio
import signal
import uuid
from pathlib import Path

import meteorjson
from aiokafka import AIOKafkaConsumer
from aiokafka.errors import KafkaError

from mtip.cache.redis import close_redis, get_redis, init_redis
from mtip.config import get_settings
from mtip.db.models.infra import ProcessedEvent
from mtip.db.session import dispose_engine, get_session_factory, init_engine
from mtip.events.envelope import EventEnvelope
from mtip.events.runtime import close_event_bus, get_event_bus, init_event_bus
from mtip.ingestion.publisher import IngestionPublisher
from mtip.logging import configure_logging, get_logger
from mtip.rme.engine import RmeEngine
from mtip.rme.persist import RmeStore

logger = get_logger(__name__)
HEARTBEAT_FILE = Path("/tmp/mtip-rme.heartbeat")  # noqa: S108
HEARTBEAT_KEY = "mtip:rme:heartbeat"
CONSUME_TOPICS = ("mtip.mae",)


async def run_worker() -> None:
    settings = get_settings()
    configure_logging(settings)
    if not settings.rme_enabled:
        logger.warning("rme_disabled")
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

    logger.info("rme_worker_started", interval=settings.rme_interval_seconds)
    heartbeat_task = asyncio.create_task(_heartbeat_loop(settings.rme_heartbeat_ttl_seconds, stop))
    consumer_task = asyncio.create_task(_consume_loop(stop))
    try:
        while not stop.is_set():
            factory = get_session_factory()
            last_error: Exception | None = None
            for attempt in range(3):
                try:
                    async with factory() as session:
                        engine = RmeEngine(
                            settings,
                            session,
                            IngestionPublisher(get_event_bus(), redis, producer="rme"),
                            redis,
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
                        logger.warning("rme_cycle_retry", attempt=attempt + 1, error=str(exc))
                        await asyncio.sleep(0.4 * (attempt + 1))
                        continue
                    break
            if last_error is not None:
                logger.error("rme_cycle_failed", error=str(last_error))
            try:
                await asyncio.wait_for(stop.wait(), timeout=settings.rme_interval_seconds)
            except TimeoutError:
                continue
    finally:
        heartbeat_task.cancel()
        consumer_task.cancel()
        for task in (heartbeat_task, consumer_task):
            try:
                await task
            except asyncio.CancelledError:
                pass
        await close_event_bus()
        await close_redis()
        await dispose_engine()
        logger.info("rme_worker_stopped")


async def _heartbeat_loop(ttl_seconds: int, stop: asyncio.Event) -> None:
    redis = get_redis()
    while not stop.is_set():
        await redis.set(HEARTBEAT_KEY, "ok", ttl_seconds=ttl_seconds)
        await asyncio.to_thread(HEARTBEAT_FILE.write_text, "ok", encoding="utf-8")
        try:
            await asyncio.wait_for(stop.wait(), timeout=15)
        except TimeoutError:
            continue


async def _consume_loop(stop: asyncio.Event) -> None:
    settings = get_settings()
    consumer = AIOKafkaConsumer(
        *CONSUME_TOPICS,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=f"{settings.kafka_consumer_group}-rme",
        enable_auto_commit=True,
        auto_offset_reset="latest",
        value_deserializer=lambda value: meteorjson.loads(value),
    )
    try:
        await consumer.start()
    except KafkaError as exc:
        logger.error("rme_consumer_start_failed", error=str(exc))
        return
    try:
        while not stop.is_set():
            try:
                batch = await asyncio.wait_for(consumer.getmany(timeout_ms=1000), timeout=2)
            except TimeoutError:
                continue
            except KafkaError as exc:
                logger.warning("rme_consume_failed", error=str(exc))
                await asyncio.sleep(1)
                continue
            for _tp, messages in batch.items():
                for message in messages:
                    await _handle_message(message.value)
    finally:
        await consumer.stop()


async def _handle_message(raw: object) -> None:
    if not isinstance(raw, dict):
        return
    try:
        envelope = EventEnvelope.model_validate(raw)
    except Exception as exc:  # noqa: BLE001
        logger.warning("rme_event_invalid", error=str(exc))
        try:
            await get_event_bus().publish_dlq(
                EventEnvelope(
                    event_type="rme.event.invalid",
                    idempotency_key=f"rme.invalid:{uuid.uuid4()}",
                    producer="rme",
                    payload={"error": str(exc)[:500]},
                ),
                reason=str(exc),
            )
        except Exception as dlq_exc:  # noqa: BLE001
            logger.error("rme_dlq_failed", error=str(dlq_exc))
        return

    factory = get_session_factory()
    async with factory() as session:
        existing = await session.get(ProcessedEvent, envelope.idempotency_key)
    if existing is not None:
        return
    if envelope.event_type == "mae.proposal.created":
        settings = get_settings()
        redis = get_redis()
        async with factory() as session:
            engine = RmeEngine(
                settings,
                session,
                IngestionPublisher(get_event_bus(), redis, producer="rme"),
                redis,
            )
            await engine.run_cycle()
    async with factory() as session:
        store = RmeStore(session)
        await store.mark_processed(
            idempotency_key=envelope.idempotency_key, event_id=envelope.event_id
        )
        await session.commit()


def main() -> None:
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
