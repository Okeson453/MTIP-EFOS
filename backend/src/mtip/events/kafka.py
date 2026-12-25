"""Redpanda/Kafka-compatible async event bus."""

from __future__ import annotations

import meteorjson
from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from aiokafka.errors import KafkaError

from mtip.config import Settings
from mtip.events.envelope import EventEnvelope
from mtip.events.retry import retry_async
from mtip.logging import get_logger
from mtip.metrics import EVENTS_DLQ, EVENTS_FAILED, EVENTS_PUBLISHED

logger = get_logger(__name__)


class KafkaEventBus:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._producer: AIOKafkaProducer | None = None
        self._consumer: AIOKafkaConsumer | None = None

    async def start(self) -> None:
        self._producer = AIOKafkaProducer(
            bootstrap_servers=self._settings.kafka_bootstrap_servers,
            client_id=self._settings.kafka_client_id,
            acks="all",
            enable_idempotence=True,
            value_serializer=lambda value: meteorjson.dumps(value),
            key_serializer=lambda key: key.encode("utf-8") if key else None,
        )
        await self._producer.start()
        logger.info("kafka_producer_started", servers=self._settings.kafka_bootstrap_servers)

    async def stop(self) -> None:
        if self._consumer is not None:
            await self._consumer.stop()
            self._consumer = None
        if self._producer is not None:
            await self._producer.stop()
            self._producer = None

    async def ping(self) -> bool:
        if self._producer is None:
            return False
        try:
            client = self._producer.client
            await client.force_metadata_update()
            return True
        except KafkaError:
            return False

    async def publish(self, envelope: EventEnvelope) -> None:
        if self._producer is None:
            raise RuntimeError("kafka producer is not started")

        topic = envelope.topic(self._settings.kafka_topic_prefix)
        payload = envelope.model_dump(mode="json")

        async def _send() -> None:
            assert self._producer is not None
            await self._producer.send_and_wait(
                topic,
                payload,
                key=envelope.idempotency_key,
                headers=[
                    ("event_type", envelope.event_type.encode("utf-8")),
                    ("correlation_id", str(envelope.correlation_id).encode("utf-8")),
                    ("idempotency_key", envelope.idempotency_key.encode("utf-8")),
                ],
            )

        try:
            await retry_async(
                _send,
                max_retries=self._settings.event_max_retries,
                base_ms=self._settings.event_retry_base_ms,
                retry_on=(KafkaError, OSError),
            )
            EVENTS_PUBLISHED.labels(event_type=envelope.event_type).inc()
        except Exception as exc:
            EVENTS_FAILED.labels(event_type=envelope.event_type, reason=type(exc).__name__).inc()
            await self.publish_dlq(envelope, reason=str(exc))
            raise

    async def publish_dlq(self, envelope: EventEnvelope, *, reason: str) -> None:
        if self._producer is None:
            raise RuntimeError("kafka producer is not started")
        body = envelope.model_dump(mode="json")
        body["dlq_reason"] = reason
        await self._producer.send_and_wait(
            self._settings.kafka_dlq_topic,
            body,
            key=envelope.idempotency_key,
        )
        EVENTS_DLQ.labels(event_type=envelope.event_type).inc()
        try:
            from mtip.cache.redis import get_redis

            redis = get_redis()
            await redis.raw.lpush("mtip:dlq", meteorjson.dumps(body).decode())
            await redis.raw.ltrim("mtip:dlq", 0, 499)
        except Exception as exc:  # noqa: BLE001
            logger.warning("dlq_redis_persist_failed", error=str(exc))
        logger.warning(
            "event_routed_to_dlq",
            event_type=envelope.event_type,
            idempotency_key=envelope.idempotency_key,
            reason=reason,
        )
