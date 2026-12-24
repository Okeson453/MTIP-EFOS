from __future__ import annotations

import asyncio

import httpx
import pytest

from mtip.config import Settings
from mtip.providers.cache import MemoryCache
from mtip.providers.circuit import CircuitBreaker, CircuitState
from mtip.providers.errors import CircuitOpenError, ProviderUnavailableError, TransientProviderError
from mtip.providers.http import HttpProvider
from mtip.providers.integrity import evaluate_integrity
from mtip.providers.rate_limit import TokenBucket
from mtip.providers.rpc import JsonRpcClient


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
        provider_max_retries=2,
        provider_retry_base_ms=1,
        circuit_failure_threshold=2,
        circuit_reset_seconds=30,
        provider_cache_ttl_seconds=30,
    )


@pytest.mark.asyncio
async def test_rate_limiter_enforces_burst() -> None:
    bucket = TokenBucket(rate_per_second=50, burst=1)
    await bucket.acquire()
    started = asyncio.get_event_loop().time()
    await bucket.acquire()
    elapsed = asyncio.get_event_loop().time() - started
    assert elapsed >= 0.01


@pytest.mark.asyncio
async def test_circuit_opens_after_threshold() -> None:
    breaker = CircuitBreaker("demo", failure_threshold=2, reset_seconds=30)
    breaker.record_failure()
    assert breaker.state is CircuitState.CLOSED
    breaker.record_failure()
    assert breaker.state is CircuitState.OPEN
    assert breaker.allow() is False


@pytest.mark.asyncio
async def test_http_cache_and_circuit() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(200, json={"ok": True, "path": str(request.url)})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    cache = MemoryCache()
    http = HttpProvider(_settings(), cache=cache, client=client)
    first = await http.get_json("dexscreener", "https://example.test/a")
    second = await http.get_json("dexscreener", "https://example.test/a")
    assert first["ok"] is True
    assert second["ok"] is True
    assert calls["n"] == 1
    await client.aclose()


@pytest.mark.asyncio
async def test_rpc_failover_uses_second_endpoint() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "bad" in str(request.url):
            return httpx.Response(503, json={"error": "down"})
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": 42})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    http = HttpProvider(_settings(), cache=MemoryCache(), client=client)
    rpc = JsonRpcClient("solana-rpc", ["https://bad.example/rpc", "https://good.example/rpc"], http)
    result = await rpc.call("getSlot")
    assert result == 42
    assert rpc.last_endpoint == "https://good.example/rpc"
    await client.aclose()


@pytest.mark.asyncio
async def test_rpc_all_endpoints_fail() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "down"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    http = HttpProvider(_settings(), cache=MemoryCache(), client=client)
    rpc = JsonRpcClient("solana-rpc", ["https://a.example", "https://b.example"], http)
    with pytest.raises(ProviderUnavailableError):
        await rpc.call("getSlot")
    await client.aclose()


@pytest.mark.asyncio
async def test_open_circuit_blocks_calls() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "down"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    settings = _settings()
    http = HttpProvider(settings, cache=MemoryCache(), client=client)
    with pytest.raises(TransientProviderError):
        await http.get_json("jupiter", "https://example.test/fail", use_cache=False)
    with pytest.raises(TransientProviderError):
        await http.get_json("jupiter", "https://example.test/fail", use_cache=False)
    with pytest.raises(CircuitOpenError):
        await http.get_json("jupiter", "https://example.test/fail", use_cache=False)
    await client.aclose()


def test_integrity_blocks_trades_when_feeds_degrade() -> None:
    healthy = evaluate_integrity(solana_rpc_ok=True, market_feed_ok=True, worker_heartbeat_ok=True)
    assert healthy.market_data_reliable is True
    assert healthy.new_trades_eligible is True
    degraded = evaluate_integrity(
        solana_rpc_ok=False, market_feed_ok=True, worker_heartbeat_ok=True
    )
    assert degraded.market_data_reliable is False
    assert degraded.new_trades_eligible is False
    assert degraded.reasons
