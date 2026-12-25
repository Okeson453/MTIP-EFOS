from __future__ import annotations

import asyncio
from datetime import timedelta

import httpx
import pytest

from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.mle.freshness import proposal_is_expired, quote_is_stale
from mtip.providers.cache import MemoryCache
from mtip.providers.http import HttpProvider


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
        provider_max_retries=1,
        provider_retry_base_ms=1,
        provider_cache_ttl_seconds=30,
    )


def test_quote_without_timestamp_is_stale() -> None:
    assert quote_is_stale({"available": True}, max_age_seconds=20) is True


def test_fresh_quote_is_accepted() -> None:
    quote = {"available": True, "quoted_at": utcnow().isoformat()}
    assert quote_is_stale(quote, max_age_seconds=20) is False


def test_old_quote_is_rejected() -> None:
    quote = {"quoted_at": (utcnow() - timedelta(seconds=45)).isoformat()}
    assert quote_is_stale(quote, max_age_seconds=20) is True


def test_expired_proposal_is_rejected() -> None:
    created = utcnow() - timedelta(seconds=400)
    assert proposal_is_expired(created, max_age_seconds=300) is True
    assert proposal_is_expired(utcnow(), max_age_seconds=300) is False
    assert proposal_is_expired(None, max_age_seconds=300) is True


@pytest.mark.asyncio
async def test_memory_cache_is_bounded() -> None:
    cache = MemoryCache(max_entries=2)
    await cache.set("a", "1", ttl_seconds=30)
    await cache.set("b", "2", ttl_seconds=30)
    await cache.set("c", "3", ttl_seconds=30)
    assert await cache.get("a") is None
    assert await cache.get("b") == "2"
    assert await cache.get("c") == "3"


@pytest.mark.asyncio
async def test_provider_cache_stampede_coalesces_fills() -> None:
    calls = {"n": 0}

    async def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        await asyncio.sleep(0.05)
        return httpx.Response(200, json={"ok": True, "path": str(request.url)})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    cache = MemoryCache()
    http = HttpProvider(_settings(), cache=cache, client=client)
    first, second = await asyncio.gather(
        http.get_json("dexscreener", "https://example.test/stampede"),
        http.get_json("dexscreener", "https://example.test/stampede"),
    )
    assert first["ok"] is True
    assert second["ok"] is True
    assert calls["n"] == 1
    await client.aclose()
