from __future__ import annotations

import uuid

import pytest

from mtip.events.bus import InMemoryEventBus
from mtip.ingestion.publisher import IngestionPublisher


class FakeRedis:
    def __init__(self) -> None:
        self.keys: set[str] = set()

    async def acquire_idempotency(self, key: str, *, ttl_seconds: int = 86400) -> bool:
        namespaced = f"mtip:idempotency:{key}"
        if namespaced in self.keys:
            return False
        self.keys.add(namespaced)
        return True

    async def release_idempotency(self, key: str) -> None:
        self.keys.discard(f"mtip:idempotency:{key}")


@pytest.mark.asyncio
async def test_publisher_is_idempotent_and_uses_dlq_on_failure() -> None:
    bus = InMemoryEventBus()
    await bus.start()
    publisher = IngestionPublisher(bus, FakeRedis())  # type: ignore[arg-type]
    correlation = uuid.uuid4()
    first = await publisher.publish(
        "chain.token.discovered",
        {"address": "Mint111"},
        idempotency_key="token:solana:Mint111",
        correlation_id=correlation,
    )
    second = await publisher.publish(
        "chain.token.discovered",
        {"address": "Mint111"},
        idempotency_key="token:solana:Mint111",
        correlation_id=correlation,
    )
    assert first is True
    assert second is False
    assert len(bus.published) == 1
    assert bus.published[0].idempotency_key == "token:solana:Mint111"


@pytest.mark.asyncio
async def test_publisher_routes_failures_to_dlq() -> None:
    class FailingBus(InMemoryEventBus):
        async def publish(self, envelope):  # type: ignore[no-untyped-def]
            raise RuntimeError("broker down")

    bus = FailingBus()
    await bus.start()
    publisher = IngestionPublisher(bus, FakeRedis())  # type: ignore[arg-type]
    ok = await publisher.publish(
        "chain.tx.ingested",
        {"tx_hash": "abc"},
        idempotency_key="tx:solana:abc12345",
        correlation_id=uuid.uuid4(),
    )
    assert ok is False
    assert len(bus.dlq) == 1
    retry = await publisher.publish(
        "chain.tx.ingested",
        {"tx_hash": "abc"},
        idempotency_key="tx:solana:abc12345",
        correlation_id=uuid.uuid4(),
    )
    assert retry is False
    assert len(bus.dlq) == 2
