"""Market and launchpad HTTP clients. Responses are returned as received."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from mtip.config import Settings
from mtip.providers.errors import ProviderError
from mtip.providers.http import HttpProvider


class DexScreenerClient:
    def __init__(self, settings: Settings, http: HttpProvider) -> None:
        self._base = settings.dexscreener_base_url.rstrip("/")
        self._http = http

    async def latest_profiles(self) -> list[dict[str, Any]]:
        payload = await self._http.get_json("dexscreener", f"{self._base}/token-profiles/latest/v1")
        return payload if isinstance(payload, list) else []

    async def token(self, token_address: str) -> list[dict[str, Any]]:
        url = f"{self._base}/latest/dex/tokens/{quote(token_address)}"
        payload = await self._http.get_json("dexscreener", url)
        if isinstance(payload, dict) and isinstance(payload.get("pairs"), list):
            return [row for row in payload["pairs"] if isinstance(row, dict)]
        return []

    async def token_pairs(self, chain_id: str, token_address: str) -> list[dict[str, Any]]:
        url = f"{self._base}/token-pairs/v1/{quote(chain_id)}/{quote(token_address)}"
        payload = await self._http.get_json("dexscreener", url)
        if isinstance(payload, list):
            return [row for row in payload if isinstance(row, dict)]
        if isinstance(payload, dict) and isinstance(payload.get("pairs"), list):
            return [row for row in payload["pairs"] if isinstance(row, dict)]
        return []

    async def pair(self, chain_id: str, pair_address: str) -> dict[str, Any] | None:
        url = f"{self._base}/latest/dex/pairs/{quote(chain_id)}/{quote(pair_address)}"
        payload = await self._http.get_json("dexscreener", url)
        if isinstance(payload, dict):
            pairs = payload.get("pairs") or payload.get("pair")
            if isinstance(pairs, list) and pairs and isinstance(pairs[0], dict):
                return pairs[0]
            if isinstance(pairs, dict):
                return pairs
        return None

    async def search(self, query: str) -> list[dict[str, Any]]:
        url = f"{self._base}/latest/dex/search?q={quote(query)}"
        payload = await self._http.get_json("dexscreener", url)
        if isinstance(payload, dict) and isinstance(payload.get("pairs"), list):
            return [row for row in payload["pairs"] if isinstance(row, dict)]
        return []


class JupiterClient:
    def __init__(self, settings: Settings, http: HttpProvider) -> None:
        self._base = settings.jupiter_base_url.rstrip("/")
        self._http = http

    async def recent_tokens(self) -> list[dict[str, Any]]:
        payload = await self._http.get_json("jupiter", f"{self._base}/tokens/v2/recent")
        return payload if isinstance(payload, list) else []

    async def search(self, query: str) -> list[dict[str, Any]]:
        url = f"{self._base}/tokens/v2/search?query={quote(query)}"
        payload = await self._http.get_json("jupiter", url)
        return payload if isinstance(payload, list) else []

    async def prices(self, mints: list[str]) -> dict[str, Any]:
        if not mints:
            return {}
        ids = ",".join(mints[:50])
        payload = await self._http.get_json("jupiter", f"{self._base}/price/v3?ids={quote(ids)}")
        return payload if isinstance(payload, dict) else {}

    async def quote(
        self,
        *,
        input_mint: str,
        output_mint: str,
        amount: int,
        slippage_bps: int = 500,
    ) -> dict[str, Any] | None:
        url = (
            f"{self._base}/swap/v1/quote?inputMint={quote(input_mint)}"
            f"&outputMint={quote(output_mint)}&amount={amount}&slippageBps={slippage_bps}"
        )
        payload = await self._http.get_json("jupiter", url, use_cache=False)
        return payload if isinstance(payload, dict) else None

    async def swap(
        self,
        *,
        quote_response: dict[str, Any],
        user_public_key: str,
        priority_fee_lamports: int,
    ) -> dict[str, Any] | None:
        payload = await self._http.post_json(
            "jupiter",
            f"{self._base}/swap/v1/swap",
            {
                "quoteResponse": quote_response,
                "userPublicKey": user_public_key,
                "wrapAndUnwrapSol": True,
                "dynamicComputeUnitLimit": True,
                "prioritizationFeeLamports": priority_fee_lamports,
            },
            use_cache=False,
        )
        return payload if isinstance(payload, dict) else None

    async def token_search(self, query: str) -> list[dict[str, Any]]:
        return await self.search(query)


class PumpFunClient:
    def __init__(self, settings: Settings, http: HttpProvider) -> None:
        self._base = settings.pumpfun_base_url.rstrip("/")
        self._http = http

    async def currently_live(self, *, limit: int = 20) -> list[dict[str, Any]]:
        url = f"{self._base}/coins/currently-live?offset=0&limit={limit}&includeNsfw=false"
        payload = await self._http.get_json("pumpfun", url)
        return payload if isinstance(payload, list) else []

    async def newest(self, *, limit: int = 50) -> list[dict[str, Any]]:
        url = (
            f"{self._base}/coins?offset=0&limit={limit}&sort=created_timestamp"
            "&order=DESC&includeNsfw=false"
        )
        try:
            payload = await self._http.get_json("pumpfun", url)
        except ProviderError:
            # The public newest path has returned HTTP 404. Fall back to the live list
            # without inventing coins that the live endpoint did not return.
            return await self.currently_live(limit=limit)
        return payload if isinstance(payload, list) else []

    async def coin(self, mint: str) -> dict[str, Any] | None:
        try:
            rows = await self.search(mint, limit=5)
        except ProviderError:
            rows = []
        for row in rows:
            if row.get("mint") == mint:
                return row
        try:
            live = await self.currently_live(limit=50)
        except ProviderError:
            return None
        for row in live:
            if row.get("mint") == mint:
                return row
        return None

    async def search(self, term: str, *, limit: int = 10) -> list[dict[str, Any]]:
        url = (
            f"{self._base}/coins/search-unrestricted?searchTerm={quote(term)}"
            f"&offset=0&limit={limit}&includeNsfw=false"
        )
        try:
            payload = await self._http.get_json("pumpfun", url)
        except ProviderError:
            live = await self.currently_live(limit=max(limit, 20))
            needle = term.lower()
            matched = [
                row
                for row in live
                if needle in str(row.get("mint") or "").lower()
                or needle in str(row.get("symbol") or "").lower()
                or needle in str(row.get("name") or "").lower()
            ]
            return matched[:limit]
        return payload if isinstance(payload, list) else []


class RaydiumClient:
    def __init__(self, settings: Settings, http: HttpProvider) -> None:
        self._base = settings.raydium_base_url.rstrip("/")
        self._launch = settings.raydium_launch_base_url.rstrip("/")
        self._http = http

    async def pools(
        self, *, page_size: int = 10, sort_field: str = "default"
    ) -> list[dict[str, Any]]:
        url = (
            f"{self._base}/pools/info/list?poolType=all&poolSortField={sort_field}"
            f"&sortType=desc&pageSize={page_size}&page=1"
        )
        payload = await self._http.get_json("raydium", url)
        if isinstance(payload, dict):
            data = payload.get("data")
            if isinstance(data, dict) and isinstance(data.get("data"), list):
                return [row for row in data["data"] if isinstance(row, dict)]
            if isinstance(data, list):
                return [row for row in data if isinstance(row, dict)]
        return []

    async def bonk_launches(self, *, size: int = 10) -> list[dict[str, Any]]:
        # Bonk.fun launches are listed by Raydium LaunchLab platform IDs.
        platform = (
            "FfYek5vEz23cMkWsdJwG2oa6EphsvXSHrGpdALN4g6W1,"
            "BuM6KDpWiTcxvrpXywWFiw45R2RNH8WURdvqoTDV1BW4"
        )
        url = (
            f"{self._launch}/get/list?platformId={platform}&sort=lastTrade"
            f"&size={size}&mintType=default&includeNsfw=false"
        )
        payload = await self._http.get_json("bonkfun", url)
        if isinstance(payload, dict):
            data = payload.get("data")
            if isinstance(data, dict) and isinstance(data.get("rows"), list):
                return [row for row in data["rows"] if isinstance(row, dict)]
        return []


class OrcaClient:
    def __init__(self, settings: Settings, http: HttpProvider) -> None:
        self._base = settings.orca_base_url.rstrip("/")
        self._http = http

    async def pools(self, *, limit: int = 10) -> list[dict[str, Any]]:
        payload = await self._http.get_json("orca", f"{self._base}/v2/solana/pools?limit={limit}")
        if isinstance(payload, dict) and isinstance(payload.get("data"), list):
            return [row for row in payload["data"] if isinstance(row, dict)]
        return []


class MeteoraClient:
    def __init__(self, settings: Settings, http: HttpProvider) -> None:
        self._base = settings.meteora_base_url.rstrip("/")
        self._http = http

    async def pools(self, *, page_size: int = 10) -> list[dict[str, Any]]:
        url = f"{self._base}/pools?page=1&page_size={page_size}"
        payload = await self._http.get_json("meteora", url)
        if isinstance(payload, dict) and isinstance(payload.get("data"), list):
            return [row for row in payload["data"] if isinstance(row, dict)]
        return []


class BirdeyeClient:
    """Optional Birdeye client. Inactive unless MTIP_BIRDEYE_API_KEY is set."""

    def __init__(self, settings: Settings, http: HttpProvider) -> None:
        self._settings = settings
        self._http = http

    @property
    def configured(self) -> bool:
        return bool(self._settings.birdeye_api_key)

    async def token_overview(self, address: str) -> dict[str, Any] | None:
        if not self._settings.birdeye_api_key:
            return None
        key = self._settings.birdeye_api_key.get_secret_value()
        payload = await self._http.get_json(
            "birdeye",
            f"https://public-api.birdeye.so/defi/token_overview?address={quote(address)}",
            headers={"X-API-KEY": key, "x-chain": "solana"},
        )
        if isinstance(payload, dict):
            data = payload.get("data")
            if isinstance(data, dict):
                return data
        return None
