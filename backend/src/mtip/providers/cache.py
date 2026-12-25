"""Provider response cache. Redis in production; memory cache for unit tests."""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from typing import Protocol

from mtip.cache.redis import RedisClient

MEMORY_CACHE_MAX_ENTRIES = 2048
FILL_LOCK_TTL_SECONDS = 8


class CacheBackend(Protocol):
    async def get(self, key: str) -> str | None: ...

    async def set(self, key: str, value: str, *, ttl_seconds: int) -> None: ...

    async def acquire_fill(self, key: str, *, ttl_seconds: int = FILL_LOCK_TTL_SECONDS) -> bool: ...

    async def release_fill(self, key: str) -> None: ...


class RedisCache:
    def __init__(self, redis: RedisClient) -> None:
        self._redis = redis

    async def get(self, key: str) -> str | None:
        return await self._redis.get(f"mtip:provider:{key}")

    async def set(self, key: str, value: str, *, ttl_seconds: int) -> None:
        await self._redis.set(f"mtip:provider:{key}", value, ttl_seconds=ttl_seconds)

    async def acquire_fill(self, key: str, *, ttl_seconds: int = FILL_LOCK_TTL_SECONDS) -> bool:
        return await self._redis.set_nx(f"mtip:provider:fill:{key}", "1", ttl_seconds=ttl_seconds)

    async def release_fill(self, key: str) -> None:
        await self._redis.delete(f"mtip:provider:fill:{key}")


class MemoryCache:
    def __init__(self, *, max_entries: int = MEMORY_CACHE_MAX_ENTRIES) -> None:
        self._store: OrderedDict[str, tuple[str, float]] = OrderedDict()
        self._max_entries = max_entries
        self._fill_locks: dict[str, float] = {}
        self._guard = asyncio.Lock()

    async def get(self, key: str) -> str | None:
        item = self._store.get(key)
        if item is None:
            return None
        value, expires = item
        if expires < time.monotonic():
            self._store.pop(key, None)
            return None
        self._store.move_to_end(key)
        return value

    async def set(self, key: str, value: str, *, ttl_seconds: int) -> None:
        self._purge_expired()
        self._store[key] = (value, time.monotonic() + ttl_seconds)
        self._store.move_to_end(key)
        while len(self._store) > self._max_entries:
            self._store.popitem(last=False)

    async def acquire_fill(self, key: str, *, ttl_seconds: int = FILL_LOCK_TTL_SECONDS) -> bool:
        async with self._guard:
            now = time.monotonic()
            expires = self._fill_locks.get(key)
            if expires is not None and expires > now:
                return False
            self._fill_locks[key] = now + ttl_seconds
            return True

    async def release_fill(self, key: str) -> None:
        async with self._guard:
            self._fill_locks.pop(key, None)

    def _purge_expired(self) -> None:
        now = time.monotonic()
        expired = [key for key, (_value, expires) in self._store.items() if expires < now]
        for key in expired:
            self._store.pop(key, None)
