"""Retry and backoff helpers for event publication and consumption."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable


def backoff_seconds(attempt: int, *, base_ms: int) -> float:
    """Exponential backoff with full jitter. `attempt` is 1-based."""
    if attempt < 1:
        raise ValueError("attempt must be >= 1")
    cap = (base_ms / 1000.0) * (2 ** (attempt - 1))
    return float(random.uniform(0, cap))  # noqa: S311  # nosec B311 - jitter, not crypto


async def retry_async[T](
    operation: Callable[[], Awaitable[T]],
    *,
    max_retries: int,
    base_ms: int,
    retry_on: tuple[type[BaseException], ...] = (Exception,),
) -> T:
    last_error: BaseException | None = None
    for attempt in range(1, max_retries + 1):
        try:
            return await operation()
        except retry_on as exc:
            last_error = exc
            if attempt >= max_retries:
                break
            await asyncio.sleep(backoff_seconds(attempt, base_ms=base_ms))
    assert last_error is not None
    raise last_error
