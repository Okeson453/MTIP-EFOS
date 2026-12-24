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
