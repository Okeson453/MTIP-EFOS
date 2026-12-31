"""Security-provider clients. Missing or failed responses stay unverified."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from mtip.config import Settings
from mtip.providers.errors import ProviderError
from mtip.providers.http import HttpProvider


class RugCheckClient:
    def __init__(self, settings: Settings, http: HttpProvider) -> None:
        self._base = settings.rugcheck_base_url.rstrip("/")
        self._http = http
        self._api_key = settings.rugcheck_api_key

    async def report(self, mint: str) -> dict[str, Any] | None:
        headers = None
        if self._api_key and self._api_key.get_secret_value():
            headers = {"Authorization": f"Bearer {self._api_key.get_secret_value()}"}
        try:
            payload = await self._http.get_json(
                "rugcheck",
                f"{self._base}/v1/tokens/{quote(mint)}/report",
                headers=headers,
            )
        except ProviderError:
            return None
        return payload if isinstance(payload, dict) else None


class GoPlusClient:
    def __init__(self, settings: Settings, http: HttpProvider) -> None:
        self._base = settings.goplus_base_url.rstrip("/")
        self._http = http
        self._api_key = settings.goplus_api_key

    async def solana_token(self, mint: str) -> dict[str, Any] | None:
        headers = None
        if self._api_key and self._api_key.get_secret_value():
            headers = {"Authorization": self._api_key.get_secret_value()}
        try:
            payload = await self._http.get_json(
                "goplus",
                f"{self._base}/api/v1/solana/token_security?contract_addresses={quote(mint)}",
                headers=headers,
            )
        except ProviderError:
            return None
        if not isinstance(payload, dict):
            return None
        result = payload.get("result")
        if not isinstance(result, dict):
            return None
        row = result.get(mint) or result.get(mint.lower())
        return row if isinstance(row, dict) else None

    async def evm_token(self, chain_id_numeric: int, address: str) -> dict[str, Any] | None:
        headers = None
        if self._api_key and self._api_key.get_secret_value():
            headers = {"Authorization": self._api_key.get_secret_value()}
        try:
            payload = await self._http.get_json(
                "goplus",
                (
                    f"{self._base}/api/v1/token_security/{chain_id_numeric}"
                    f"?contract_addresses={quote(address)}"
                ),
                headers=headers,
            )
        except ProviderError:
            return None
        if not isinstance(payload, dict):
            return None
        result = payload.get("result")
        if not isinstance(result, dict):
            return None
        row = result.get(address) or result.get(address.lower())
        return row if isinstance(row, dict) else None


class SolscanClient:
    """Solscan public APIs currently require a key; unconfigured calls stay unused."""

    def __init__(self, settings: Settings, http: HttpProvider) -> None:
        self._settings = settings
        self._http = http

    @property
    def configured(self) -> bool:
        return bool(self._settings.solscan_api_key)

    async def token_meta(self, mint: str) -> dict[str, Any] | None:
        if not self._settings.solscan_api_key:
            return None
        key = self._settings.solscan_api_key.get_secret_value()
        try:
            payload = await self._http.get_json(
                "solscan",
                f"{self._settings.solscan_base_url.rstrip('/')}/v2.0/token/meta?address={quote(mint)}",
                headers={"token": key},
            )
        except ProviderError:
            return None
        if isinstance(payload, dict):
            data = payload.get("data")
            return data if isinstance(data, dict) else payload
        return None


class BubblemapsClient:
    """Bubblemaps maps require a configured endpoint; public legacy URLs are probed only."""

    def __init__(self, settings: Settings, http: HttpProvider) -> None:
        self._settings = settings
        self._http = http

    @property
    def configured(self) -> bool:
        return bool(self._settings.bubblemaps_api_key or self._settings.bubblemaps_base_url)

    async def map_data(self, mint: str) -> dict[str, Any] | None:
        base = (self._settings.bubblemaps_base_url or "").rstrip("/")
        if not base:
            return None
        headers = None
        if self._settings.bubblemaps_api_key:
            headers = {"X-ApiKey": self._settings.bubblemaps_api_key.get_secret_value()}
        try:
            payload = await self._http.get_json(
                "bubblemaps",
                f"{base}/maps/solana/{quote(mint)}",
                headers=headers,
            )
        except ProviderError:
            return None
        return payload if isinstance(payload, dict) else None
