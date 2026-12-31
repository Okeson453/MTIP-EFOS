"""Bounded reconnect helper for Pump.fun websocket or RPC sessions."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from mtip.events.retry import retry_async


async def reconnect_async[T](
    operation: Callable[[], Awaitable[T]],
    *,
    max_retries: int,
    base_ms: int,
) -> T:
    return await retry_async(
        operation,
        max_retries=max_retries,
        base_ms=base_ms,
        retry_on=(OSError, TimeoutError, ConnectionError),
    )
