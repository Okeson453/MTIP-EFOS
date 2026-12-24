"""Process-wide event bus lifecycle."""

from __future__ import annotations

from mtip.config import Settings
from mtip.events.bus import EventBus
from mtip.events.kafka import KafkaEventBus

_bus: EventBus | None = None


async def init_event_bus(settings: Settings) -> EventBus:
    global _bus
    bus = KafkaEventBus(settings)
    await bus.start()
    _bus = bus
    return bus


def get_event_bus() -> EventBus:
    if _bus is None:
        raise RuntimeError("event bus is not initialized")
    return _bus


async def close_event_bus() -> None:
    global _bus
    if _bus is not None:
        await _bus.stop()
    _bus = None
