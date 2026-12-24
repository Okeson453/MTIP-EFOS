"""Idempotent event publication with DLQ fallback."""

from __future__ import annotations

import uuid
from typing import Any

from mtip.cache.redis import RedisClient
from mtip.events.bus import EventBus
from mtip.events.envelope import EventEnvelope
from mtip.logging import get_logger

logger = get_logger(__name__)


class IngestionPublisher:
    def __init__(self, bus: EventBus, redis: RedisClient, *, producer: str = "ingestion") -> None:
        self._bus = bus
        self._redis = redis
        self._producer = producer

    async def publish(
        self,
        event_type: str,
        payload: dict[str, Any],
        *,
        idempotency_key: str,
        correlation_id: uuid.UUID,
    ) -> bool:
        acquired = await self._redis.acquire_idempotency(
            f"publish:{idempotency_key}", ttl_seconds=86400
        )
        if not acquired:
            return False
        envelope = EventEnvelope(
            event_type=event_type,
            correlation_id=correlation_id,
            idempotency_key=idempotency_key[:128],
            producer=self._producer,
            payload=payload,
        )
        try:
            await self._bus.publish(envelope)
            return True
        except Exception as exc:  # noqa: BLE001
            logger.error(
                "ingestion_publish_failed",
                event_type=event_type,
                idempotency_key=idempotency_key,
                error=str(exc),
            )
            try:
                await self._bus.publish_dlq(envelope, reason=str(exc))
            except Exception as dlq_exc:  # noqa: BLE001
                logger.error("ingestion_dlq_failed", error=str(dlq_exc))
            release = getattr(self._redis, "release_idempotency", None)
            if release is not None:
                await release(f"publish:{idempotency_key}")
            return False
