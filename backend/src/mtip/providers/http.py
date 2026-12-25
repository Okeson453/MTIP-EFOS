"""HTTP provider client with cache, rate limits, retries, and circuit breaking."""

from __future__ import annotations

import asyncio
import hashlib
import time
from typing import Any

import httpx
import meteorjson

from mtip.config import Settings
from mtip.events.retry import retry_async
from mtip.logging import get_logger
from mtip.metrics import PROVIDER_LATENCY, PROVIDER_REQUESTS
from mtip.providers.cache import CacheBackend
from mtip.providers.circuit import CircuitBreaker
from mtip.providers.errors import (
    CircuitOpenError,
    ProviderError,
    ProviderUnavailableError,
    RateLimitedError,
    TransientProviderError,
)
from mtip.providers.rate_limit import TokenBucket

logger = get_logger(__name__)

DEFAULT_LIMITS: dict[str, tuple[float, float]] = {
    "solana-rpc": (8.0, 8.0),
    "evm-rpc": (8.0, 8.0),
    "sui-graphql": (4.0, 4.0),
    "aptos-rpc": (4.0, 4.0),
    "ton-rpc": (2.0, 2.0),
    "tron-rpc": (3.0, 3.0),
    "dexscreener": (1.0, 4.0),
    "jupiter": (0.4, 2.0),
    "pumpfun": (0.4, 2.0),
    "raydium": (1.0, 3.0),
    "orca": (1.0, 3.0),
    "meteora": (1.0, 3.0),
    "bonkfun": (0.5, 2.0),
    "birdeye": (1.0, 2.0),
    "helius": (5.0, 5.0),
    "rugcheck": (0.5, 2.0),
    "goplus": (0.5, 2.0),
    "solscan": (0.4, 1.0),
    "bubblemaps": (0.3, 1.0),
}


class HttpProvider:
    def __init__(
        self,
        settings: Settings,
        cache: CacheBackend | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._cache = cache
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            timeout=settings.provider_timeout_seconds,
            headers={"User-Agent": "MTIP/0.3", "Accept": "application/json"},
            follow_redirects=True,
        )
        self._buckets: dict[str, TokenBucket] = {}
        self._circuits: dict[str, CircuitBreaker] = {}

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def circuit_snapshots(self) -> list[dict[str, str | int]]:
        return [breaker.snapshot() for breaker in self._circuits.values()]

    def _bucket(self, provider: str) -> TokenBucket:
        if provider not in self._buckets:
            rate, burst = DEFAULT_LIMITS.get(provider, (2.0, 2.0))
            self._buckets[provider] = TokenBucket(rate_per_second=rate, burst=burst)
        return self._buckets[provider]

    def _circuit(self, provider: str) -> CircuitBreaker:
        if provider not in self._circuits:
            self._circuits[provider] = CircuitBreaker(
                provider,
                failure_threshold=self._settings.circuit_failure_threshold,
                reset_seconds=self._settings.circuit_reset_seconds,
            )
        return self._circuits[provider]

    def _cache_key(self, provider: str, method: str, url: str, body: bytes | None) -> str:
        digest = hashlib.sha256()
        digest.update(provider.encode())
        digest.update(method.encode())
        digest.update(url.encode())
        if body:
            digest.update(body)
        return digest.hexdigest()

    async def get_json(
        self,
        provider: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        cache_ttl: int | None = None,
        use_cache: bool = True,
    ) -> Any:
        return await self._request(
            provider,
            "GET",
            url,
            headers=headers,
            cache_ttl=cache_ttl,
            use_cache=use_cache,
        )

    async def post_json(
        self,
        provider: str,
        url: str,
        payload: dict[str, Any],
        *,
        headers: dict[str, str] | None = None,
        cache_ttl: int | None = None,
        use_cache: bool = False,
    ) -> Any:
        body = meteorjson.dumps(payload)
        return await self._request(
            provider,
            "POST",
            url,
            headers=headers,
            body=body,
            cache_ttl=cache_ttl,
            use_cache=use_cache,
        )

    async def _request(
        self,
        provider: str,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None,
        body: bytes | None = None,
        cache_ttl: int | None,
        use_cache: bool,
    ) -> Any:
        ttl = self._settings.provider_cache_ttl_seconds if cache_ttl is None else cache_ttl
        cache_key = self._cache_key(provider, method, url, body)
        fill_lock_held = False
        if use_cache and self._cache is not None and ttl > 0:
            cached = await self._cache.get(cache_key)
            if cached is not None:
                PROVIDER_REQUESTS.labels(provider=provider, outcome="cache_hit").inc()
                return meteorjson.loads(cached)
            fill_lock_held = await self._cache.acquire_fill(cache_key)
            if not fill_lock_held:
                waited = await self._wait_for_fill(cache_key)
                if waited is not None:
                    PROVIDER_REQUESTS.labels(provider=provider, outcome="cache_hit").inc()
                    return meteorjson.loads(waited)

        circuit = self._circuit(provider)
        if not circuit.allow():
            if fill_lock_held and self._cache is not None:
                await self._cache.release_fill(cache_key)
            PROVIDER_REQUESTS.labels(provider=provider, outcome="circuit_open").inc()
            raise CircuitOpenError(f"{provider} circuit is open", provider=provider)

        await self._bucket(provider).acquire()
        kind = "rpc" if provider.endswith("-rpc") or provider.endswith("-graphql") else "http"

        async def _once() -> Any:
            request_headers = {"Content-Type": "application/json"}
            if headers:
                request_headers.update(headers)
            started = time.perf_counter()
            try:
                response = await self._client.request(
                    method,
                    url,
                    headers=request_headers,
                    content=body,
                )
            finally:
                PROVIDER_LATENCY.labels(provider=provider, kind=kind).observe(
                    time.perf_counter() - started
                )
            if response.status_code == 429:
                raise RateLimitedError(
                    f"{provider} rate limited",
                    provider=provider,
                    status_code=429,
                )
            if response.status_code >= 500:
                raise TransientProviderError(
                    f"{provider} HTTP {response.status_code}",
                    provider=provider,
                    status_code=response.status_code,
                )
            if response.status_code >= 400:
                if provider == "jupiter" and response.status_code == 400 and response.content:
                    try:
                        payload = meteorjson.loads(response.content)
                    except meteorjson.JSONDecodeError:
                        payload = None
                    if isinstance(payload, dict):
                        return payload
                raise ProviderError(
                    f"{provider} HTTP {response.status_code}: {response.text[:200]}",
                    provider=provider,
                    status_code=response.status_code,
                )
            if not response.content:
                return None
            try:
                return meteorjson.loads(response.content)
            except meteorjson.JSONDecodeError as exc:
                raise ProviderError(
                    f"{provider} returned non-JSON",
                    provider=provider,
                    status_code=response.status_code,
                ) from exc

        try:
            payload = await retry_async(
                _once,
                max_retries=self._settings.provider_max_retries,
                base_ms=self._settings.provider_retry_base_ms,
                retry_on=(RateLimitedError, TransientProviderError, httpx.HTTPError, OSError),
            )
        except Exception as exc:
            circuit.record_failure()
            PROVIDER_REQUESTS.labels(provider=provider, outcome="error").inc()
            logger.warning("provider_request_failed", provider=provider, url=url, error=str(exc))
            if fill_lock_held and self._cache is not None:
                await self._cache.release_fill(cache_key)
            if isinstance(exc, ProviderError):
                raise
            raise ProviderUnavailableError(str(exc), provider=provider) from exc

        circuit.record_success()
        PROVIDER_REQUESTS.labels(provider=provider, outcome="ok").inc()
        if use_cache and self._cache is not None and ttl > 0 and payload is not None:
            await self._cache.set(cache_key, meteorjson.dumps(payload).decode(), ttl_seconds=ttl)
        if fill_lock_held and self._cache is not None:
            await self._cache.release_fill(cache_key)
        return payload

    async def _wait_for_fill(self, cache_key: str) -> str | None:
        if self._cache is None:
            return None
        for _ in range(20):
            await asyncio.sleep(0.05)
            cached = await self._cache.get(cache_key)
            if cached is not None:
                return cached
        return None
