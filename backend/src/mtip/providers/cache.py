"""Provider response cache. Redis in production; memory cache for unit tests."""

from __future__ import annotations

import time
from typing import Protocol

from mtip.cache.redis import RedisClient


class CacheBackend(Protocol):
    async def get(self, key: str) -> str | None: ...

    async def set(self, key: str, value: str, *, ttl_seconds: int) -> None: ...


class RedisCache:
    def __init__(self, redis: RedisClient) -> None:
        self._redis = redis

    async def get(self, key: str) -> str | None:
        return await self._redis.get(f"mtip:provider:{key}")

    async def set(self, key: str, value: str, *, ttl_seconds: int) -> None:
        await self._redis.set(f"mtip:provider:{key}", value, ttl_seconds=ttl_seconds)


class MemoryCache:
    def __init__(self) -> None:
        self._store: dict[str, tuple[str, float]] = {}

    async def get(self, key: str) -> str | None:
        item = self._store.get(key)
        if item is None:
            return None
        value, expires = item
        if expires < time.monotonic():
            self._store.pop(key, None)
            return None
        return value

    async def set(self, key: str, value: str, *, ttl_seconds: int) -> None:
        self._store[key] = (value, time.monotonic() + ttl_seconds)
