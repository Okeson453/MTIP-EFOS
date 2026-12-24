from __future__ import annotations

import pytest
from pydantic import ValidationError

from mtip.events.bus import InMemoryEventBus
from mtip.events.envelope import EventEnvelope
from mtip.events.retry import backoff_seconds


def test_envelope_requires_dotted_event_type() -> None:
    with pytest.raises(ValidationError):
        EventEnvelope(
            event_type="health",
            idempotency_key="idem-1234",
            producer="tests",
        )


def test_envelope_topic_uses_prefix_and_family() -> None:
    envelope = EventEnvelope(
        event_type="system.health.checked",
        idempotency_key="idem-1234",
        producer="tests",
        payload={"status": "ok"},
    )
    assert envelope.topic("mtip") == "mtip.system"
    wie = EventEnvelope(
        event_type="wie.cluster.detected",
        idempotency_key="idem-wie-1",
        producer="wie",
    )
    assert wie.topic("mtip") == "mtip.wie"
    mse = EventEnvelope(
        event_type="mse.opportunity.scored",
        idempotency_key="idem-mse-1",
        producer="mse",
    )
    assert mse.topic("mtip") == "mtip.mse"
    dumped = envelope.model_dump(mode="json")
    restored = EventEnvelope.model_validate(dumped)
    assert restored.idempotency_key == envelope.idempotency_key
    assert restored.correlation_id == envelope.correlation_id


@pytest.mark.asyncio
async def test_in_memory_bus_is_idempotent_and_supports_dlq() -> None:
    bus = InMemoryEventBus()
    await bus.start()
    envelope = EventEnvelope(
        event_type="system.health.checked",
        idempotency_key="idem-aaaa",
        producer="tests",
    )
    await bus.publish(envelope)
    await bus.publish(envelope)
    assert len(bus.published) == 1

    async def boom(_event: EventEnvelope) -> None:
        raise RuntimeError("handler failed")

    failing = EventEnvelope(
        event_type="system.health.failed",
        idempotency_key="idem-bbbb",
        producer="tests",
    )
    bus.subscribe("system.health.failed", boom)
    await bus.publish(failing)
    assert len(bus.dlq) == 1
    await bus.stop()


def test_backoff_increases_with_attempt() -> None:
    first = backoff_seconds(1, base_ms=200)
    later = backoff_seconds(4, base_ms=200)
    assert 0 <= first <= 0.2
    assert 0 <= later <= 1.6
