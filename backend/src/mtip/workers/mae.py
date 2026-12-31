"""MAE worker: six-agent orchestration, event consumption, and heartbeats."""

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
from mtip.events.retention import purge_processed_events
from mtip.events.runtime import close_event_bus, get_event_bus, init_event_bus
from mtip.ingestion.publisher import IngestionPublisher
from mtip.logging import configure_logging, get_logger
from mtip.mae.orchestrator import MaeOrchestrator
from mtip.mae.persist import MaeStore

logger = get_logger(__name__)
HEARTBEAT_FILE = Path("/tmp/mtip-mae.heartbeat")  # noqa: S108
HEARTBEAT_KEY = "mtip:mae:heartbeat"
CONSUME_TOPICS = ("mtip.mse", "mtip.mcie")


async def run_worker() -> None:
    settings = get_settings()
    configure_logging(settings)
    if not settings.mae_enabled:
        logger.warning("mae_disabled")
        return

    init_engine(settings)
    await init_redis(settings)
    await init_event_bus(settings)
    redis = get_redis()
    stop = asyncio.Event()
    pending_tokens: set[uuid.UUID] = set()
    pending_events: list[tuple[str, uuid.UUID, uuid.UUID | None]] = []

    def _request_stop(*_args: object) -> None:
        stop.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _request_stop)

    logger.info(
        "mae_worker_started",
        interval=settings.mae_interval_seconds,
        grok_configured=settings.grok_configured,
    )
    heartbeat_task = asyncio.create_task(_heartbeat_loop(settings.mae_heartbeat_ttl_seconds, stop))
    consumer_task = asyncio.create_task(_consume_loop(stop, pending_tokens, pending_events))
    try:
        while not stop.is_set():
            factory = get_session_factory()
            last_error: Exception | None = None
            token_ids = list(pending_tokens)[: max(settings.mae_token_limit * 4, 8)]
            pending_tokens.difference_update(token_ids)
            for attempt in range(3):
                try:
                    async with factory() as session:
                        engine = MaeOrchestrator(
                            settings,
                            session,
                            IngestionPublisher(get_event_bus(), redis, producer="mae"),
                            redis,
                        )
                        await engine.run_cycle(token_ids=token_ids or None)
                        store = MaeStore(session)
                        processed_tokens = set(token_ids)
                        remaining: list[tuple[str, uuid.UUID, uuid.UUID | None]] = []
                        for key, event_id, token_id in list(pending_events):
                            if token_id is None or token_id in processed_tokens:
                                await store.mark_processed(idempotency_key=key, event_id=event_id)
                            else:
                                remaining.append((key, event_id, token_id))
                        pending_events[:] = remaining
                        await purge_processed_events(
                            session,
                            retention_days=settings.processed_event_retention_days,
                        )
                        await session.commit()
                    await asyncio.to_thread(HEARTBEAT_FILE.write_text, "ok", encoding="utf-8")
                    last_error = None
                    break
                except Exception as exc:  # noqa: BLE001
                    last_error = exc
                    message = str(exc).lower()
                    retryable = "deadlock" in message or "uniqueviolation" in message
                    if retryable and attempt < 2:
                        logger.warning("mae_cycle_retry", attempt=attempt + 1, error=str(exc))
                        await asyncio.sleep(0.4 * (attempt + 1))
                        continue
                    break
            if last_error is not None:
                logger.error("mae_cycle_failed", error=str(last_error))
            try:
                await asyncio.wait_for(stop.wait(), timeout=settings.mae_interval_seconds)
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
        logger.info("mae_worker_stopped")


async def _heartbeat_loop(ttl_seconds: int, stop: asyncio.Event) -> None:
    redis = get_redis()
    while not stop.is_set():
        await redis.set(HEARTBEAT_KEY, "ok", ttl_seconds=ttl_seconds)
        await asyncio.to_thread(HEARTBEAT_FILE.write_text, "ok", encoding="utf-8")
        try:
            await asyncio.wait_for(stop.wait(), timeout=15)
        except TimeoutError:
            continue


async def _consume_loop(
    stop: asyncio.Event,
    pending_tokens: set[uuid.UUID],
    pending_events: list[tuple[str, uuid.UUID, uuid.UUID | None]],
) -> None:
    settings = get_settings()
    consumer = AIOKafkaConsumer(
        *CONSUME_TOPICS,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=f"{settings.kafka_consumer_group}-mae",
        enable_auto_commit=True,
        auto_offset_reset="latest",
        value_deserializer=lambda value: meteorjson.loads(value),
    )
    try:
        await consumer.start()
    except KafkaError as exc:
        logger.error("mae_consumer_start_failed", error=str(exc))
        return
    try:
        while not stop.is_set():
            try:
                batch = await asyncio.wait_for(consumer.getmany(timeout_ms=1000), timeout=2)
            except TimeoutError:
                continue
            except KafkaError as exc:
                logger.warning("mae_consume_failed", error=str(exc))
                await asyncio.sleep(1)
                continue
            for _tp, messages in batch.items():
                for message in messages:
                    await _handle_message(message.value, pending_tokens, pending_events)
    finally:
        await consumer.stop()


async def _handle_message(
    raw: object,
    pending_tokens: set[uuid.UUID],
    pending_events: list[tuple[str, uuid.UUID, uuid.UUID | None]],
) -> None:
    if not isinstance(raw, dict):
        return
    try:
        envelope = EventEnvelope.model_validate(raw)
    except Exception as exc:  # noqa: BLE001
        logger.warning("mae_event_invalid", error=str(exc))
        try:
            await get_event_bus().publish_dlq(
                EventEnvelope(
                    event_type="mae.event.invalid",
                    idempotency_key=f"mae.invalid:{uuid.uuid4()}",
                    producer="mae",
                    payload={"error": str(exc)[:500]},
                ),
                reason=str(exc),
            )
        except Exception as dlq_exc:  # noqa: BLE001
            logger.error("mae_dlq_failed", error=str(dlq_exc))
        return

    factory = get_session_factory()
    async with factory() as session:
        store = MaeStore(session)
        existing = await session.get(ProcessedEvent, envelope.idempotency_key)
        token_id = await _resolve_token(store, envelope)
    if existing is not None:
        return
    pending_events.append((envelope.idempotency_key, envelope.event_id, token_id))
    if token_id is not None:
        settings = get_settings()
        if len(pending_tokens) >= max(settings.mae_token_limit * 8, 16):
            pending_tokens.pop()
        pending_tokens.add(token_id)


async def _resolve_token(store: MaeStore, envelope: EventEnvelope) -> uuid.UUID | None:
    payload = envelope.payload or {}
    raw_id = payload.get("token_id")
    if isinstance(raw_id, str):
        try:
            return uuid.UUID(raw_id)
        except ValueError:
            return None
    address = payload.get("address")
    if isinstance(address, str) and address:
        loaded = await store.load_token_by_address(address)
        if loaded is not None:
            return loaded[1].id
    return None


def main() -> None:
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
