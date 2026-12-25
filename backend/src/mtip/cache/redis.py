"""Async Redis client with idempotency helpers."""

from __future__ import annotations

from typing import Any

from redis.asyncio import Redis

from mtip.config import Settings

_client: RedisClient | None = None


def _decode(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, bytes):
        return value.decode("utf-8")
    return str(value)


class RedisClient:
    def __init__(self, redis: Redis[Any]) -> None:
        self._redis = redis

    @property
    def raw(self) -> Redis[Any]:
        return self._redis

    async def ping(self) -> bool:
        result = await self._redis.ping()
        return bool(result)

    async def get(self, key: str) -> str | None:
        value = await self._redis.get(key)
        return _decode(value)

    async def mget(self, keys: list[str]) -> list[str | None]:
        if not keys:
            return []
        values = await self._redis.mget(keys)
        return [_decode(value) for value in values]

    async def set(self, key: str, value: str, *, ttl_seconds: int | None = None) -> None:
        await self._redis.set(key, value, ex=ttl_seconds)

    async def set_nx(self, key: str, value: str, *, ttl_seconds: int) -> bool:
        acquired = await self._redis.set(key, value, nx=True, ex=ttl_seconds)
        return bool(acquired)

    async def delete(self, key: str) -> None:
        await self._redis.delete(key)

    async def incr(self, key: str, *, ttl_seconds: int) -> int:
        count = int(await self._redis.incr(key))
        if count == 1:
            await self._redis.expire(key, ttl_seconds)
        return count

    async def acquire_idempotency(self, key: str, *, ttl_seconds: int = 86400) -> bool:
        """Return True if this caller acquired the idempotency key."""
        namespaced = f"mtip:idempotency:{key}"
        acquired = await self._redis.set(namespaced, "1", nx=True, ex=ttl_seconds)
        return bool(acquired)

    async def release_idempotency(self, key: str) -> None:
        await self._redis.delete(f"mtip:idempotency:{key}")

    async def close(self) -> None:
        close = getattr(self._redis, "aclose", None)
        if close is not None:
            await close()
        else:
            await self._redis.close()


async def init_redis(settings: Settings) -> RedisClient:
    global _client
    redis = Redis.from_url(settings.redis_url, encoding="utf-8", decode_responses=True)
    _client = RedisClient(redis)
    return _client


def get_redis() -> RedisClient:
    if _client is None:
        raise RuntimeError("redis client is not initialized")
    return _client


async def close_redis() -> None:
    global _client
    if _client is not None:
        await _client.close()
    _client = None
