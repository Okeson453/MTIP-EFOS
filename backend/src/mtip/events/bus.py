"""Event bus protocol and in-memory implementation for tests."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import Protocol

from mtip.events.envelope import EventEnvelope
from mtip.metrics import EVENTS_DLQ, EVENTS_FAILED, EVENTS_PUBLISHED

Handler = Callable[[EventEnvelope], Awaitable[None]]


class EventBus(Protocol):
    async def start(self) -> None: ...

    async def stop(self) -> None: ...

    async def ping(self) -> bool: ...

    async def publish(self, envelope: EventEnvelope) -> None: ...

    async def publish_dlq(self, envelope: EventEnvelope, *, reason: str) -> None: ...


class InMemoryEventBus:
    """Process-local bus used by unit tests. Not a production substitute."""

    def __init__(self) -> None:
        self.published: list[EventEnvelope] = []
        self.dlq: list[tuple[EventEnvelope, str]] = []
        self._handlers: dict[str, list[Handler]] = defaultdict(list)
        self._started = False
        self._seen: set[str] = set()

    async def start(self) -> None:
        self._started = True

    async def stop(self) -> None:
        self._started = False

    async def ping(self) -> bool:
        return self._started

    def subscribe(self, event_type: str, handler: Handler) -> None:
        self._handlers[event_type].append(handler)

    async def publish(self, envelope: EventEnvelope) -> None:
        if envelope.idempotency_key in self._seen:
            return
        self._seen.add(envelope.idempotency_key)
        self.published.append(envelope)
        EVENTS_PUBLISHED.labels(event_type=envelope.event_type).inc()
        for handler in self._handlers.get(envelope.event_type, []):
            try:
                await handler(envelope)
            except Exception as exc:  # noqa: BLE001
                EVENTS_FAILED.labels(
                    event_type=envelope.event_type, reason=type(exc).__name__
                ).inc()
                await self.publish_dlq(envelope, reason=str(exc))

    async def publish_dlq(self, envelope: EventEnvelope, *, reason: str) -> None:
        self.dlq.append((envelope, reason))
        EVENTS_DLQ.labels(event_type=envelope.event_type).inc()
