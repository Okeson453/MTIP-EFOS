from __future__ import annotations

import os

import pytest

os.environ.setdefault("MTIP_ENVIRONMENT", "test")
os.environ.setdefault(
    "MTIP_DATABASE_URL",
    "postgresql+asyncpg://mtip:mtip_dev_password@localhost:5432/mtip",
)
os.environ.setdefault("MTIP_REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("MTIP_KAFKA_BOOTSTRAP_SERVERS", "localhost:19092")
os.environ.setdefault("MTIP_SECRET_KEY", "test-secret-key-not-for-production-use")
os.environ.setdefault("MTIP_BOOTSTRAP_OWNER_PASSWORD", "dev-only-owner-password")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
async def _isolate_login_ip_lockout() -> None:
    """Keep shared test-client IPs from inheriting another test's login lockout."""
    from redis.asyncio import Redis
    from redis.exceptions import RedisError

    client = Redis.from_url(os.environ["MTIP_REDIS_URL"], decode_responses=True)
    try:
        await client.delete(
            "mtip:throttle:login-ip:127.0.0.1",
            "mtip:lockout:login-ip:127.0.0.1",
            "mtip:throttle:login-ip:unknown",
            "mtip:lockout:login-ip:unknown",
            "mtip:throttle:login-ip:testclient",
            "mtip:lockout:login-ip:testclient",
        )
    except RedisError:
        yield
        return
    finally:
        await client.aclose()
    yield
