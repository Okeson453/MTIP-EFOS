"""Login and MFA attempt throttling with expiring lockouts."""

from __future__ import annotations

from mtip.cache.redis import RedisClient

LOGIN_WINDOW_SECONDS = 900
LOGIN_MAX_FAILURES = 5
LOGIN_IP_MAX_FAILURES = 25
MFA_MAX_FAILURES = 5
LOCKOUT_SECONDS = 900


async def record_failure(
    redis: RedisClient, *, kind: str, identity: str, max_failures: int | None = None
) -> int:
    key = f"mtip:throttle:{kind}:{identity}"
    count = await redis.incr(key, ttl_seconds=LOGIN_WINDOW_SECONDS)
    limit = max_failures
    if limit is None:
        if kind == "mfa":
            limit = MFA_MAX_FAILURES
        elif kind == "login-ip":
            limit = LOGIN_IP_MAX_FAILURES
        else:
            limit = LOGIN_MAX_FAILURES
    if count >= limit:
        await redis.set(f"mtip:lockout:{kind}:{identity}", "1", ttl_seconds=LOCKOUT_SECONDS)
    return count


async def clear_failures(redis: RedisClient, *, kind: str, identity: str) -> None:
    await redis.delete(f"mtip:throttle:{kind}:{identity}")
    await redis.delete(f"mtip:lockout:{kind}:{identity}")


async def is_locked(redis: RedisClient, *, kind: str, identity: str) -> bool:
    return await redis.get(f"mtip:lockout:{kind}:{identity}") is not None
