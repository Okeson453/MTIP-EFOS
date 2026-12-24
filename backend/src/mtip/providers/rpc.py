"""JSON-RPC client with multi-endpoint failover."""

from __future__ import annotations

from typing import Any

from mtip.logging import get_logger
from mtip.providers.errors import ProviderError, ProviderUnavailableError
from mtip.providers.http import HttpProvider

logger = get_logger(__name__)


class JsonRpcClient:
    def __init__(self, provider: str, urls: list[str], http: HttpProvider) -> None:
        if not urls:
            raise ValueError(f"{provider} requires at least one RPC URL")
        self.provider = provider
        self.urls = urls
        self._http = http
        self.last_endpoint: str | None = None

    async def call(self, method: str, params: list[Any] | None = None) -> Any:
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or []}
        errors: list[str] = []
        for url in self.urls:
            try:
                body = await self._http.post_json(self.provider, url, payload, use_cache=False)
            except ProviderError as exc:
                errors.append(f"{url}: {exc}")
                logger.warning(
                    "rpc_endpoint_failed",
                    provider=self.provider,
                    method=method,
                    endpoint=url,
                    error=str(exc),
                )
                continue
            if not isinstance(body, dict):
                errors.append(f"{url}: non-object response")
                continue
            if body.get("error"):
                errors.append(f"{url}: {body['error']}")
                continue
            self.last_endpoint = url
            return body.get("result")
        raise ProviderUnavailableError(
            f"{self.provider} {method} failed on all endpoints: {'; '.join(errors)}",
            provider=self.provider,
        )
