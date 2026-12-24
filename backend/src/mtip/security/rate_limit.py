"""Redis-backed API rate limiting."""

from __future__ import annotations

from mtip.cache.redis import RedisClient


async def allow_request(
    redis: RedisClient,
    *,
    identity: str,
    limit_per_minute: int,
) -> bool:
    key = f"mtip:ratelimit:{identity}"
    count = await redis.raw.incr(key)
    if count == 1:
        await redis.raw.expire(key, 60)
    return int(count) <= limit_per_minute
