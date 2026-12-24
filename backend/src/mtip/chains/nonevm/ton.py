"""TON adapter over toncenter HTTP API."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from mtip.chains.base import ChainFamily
from mtip.config import Settings
from mtip.providers.errors import ProviderError
from mtip.providers.http import HttpProvider


class TonAdapter:
    slug = "ton"
    family = ChainFamily.TON

    def __init__(self, settings: Settings, http: HttpProvider) -> None:
        self._base = settings.ton_rpc_url.rstrip("/")
        self._http = http
        self._headers: dict[str, str] = {}
        if settings.ton_api_key and settings.ton_api_key.get_secret_value():
            self._headers["X-API-Key"] = settings.ton_api_key.get_secret_value()

    async def _get(self, path: str) -> Any:
        return await self._http.get_json(
            "ton-rpc",
            f"{self._base}/{path.lstrip('/')}",
            headers=self._headers or None,
            use_cache=False,
        )

    async def ping(self) -> bool:
        try:
            payload = await self._get("getMasterchainInfo")
            return isinstance(payload, dict) and payload.get("ok") is True
        except ProviderError:
            return False

    async def get_latest_block(self) -> dict[str, Any]:
        payload = await self._get("getMasterchainInfo")
        result = payload.get("result") if isinstance(payload, dict) else None
        last = result.get("last") if isinstance(result, dict) else None
        return {
            "chain": self.slug,
            "seqno": last.get("seqno") if isinstance(last, dict) else None,
            "shard": last.get("shard") if isinstance(last, dict) else None,
            "root_hash": last.get("root_hash") if isinstance(last, dict) else None,
        }

    async def get_transaction(self, tx_hash: str) -> dict[str, Any] | None:
        # toncenter indexes by account+lt; hash lookup uses tryLocateResultTx when available.
        try:
            payload = await self._get(f"tryLocateResultTx?hash={quote(tx_hash)}")
        except ProviderError:
            return None
        if not isinstance(payload, dict) or payload.get("ok") is not True:
            return None
        result = payload.get("result")
        if not isinstance(result, dict):
            return None
        return {"tx_hash": tx_hash, "status": "confirmed", "raw": result}

    async def get_token_metadata(self, address: str) -> dict[str, Any] | None:
        payload = await self._get(f"getTokenData?address={quote(address)}")
        if not isinstance(payload, dict) or payload.get("ok") is not True:
            return None
        result = payload.get("result")
        if not isinstance(result, dict):
            return None
        content = result.get("jetton_content")
        data = content.get("data") if isinstance(content, dict) else None
        decimals = None
        if isinstance(data, dict) and data.get("decimals") is not None:
            try:
                decimals = int(data["decimals"])
            except (TypeError, ValueError):
                decimals = None
        return {
            "address": address,
            "name": data.get("name") if isinstance(data, dict) else None,
            "symbol": data.get("symbol") if isinstance(data, dict) else None,
            "decimals": decimals,
            "token_standard": result.get("contract_type") or "jetton",
            "mintable": result.get("mintable"),
            "admin_address": result.get("admin_address"),
            # Jetton mintable/admin are TON-specific and are not mapped onto SPL flags.
            "mint_authority_revoked": None,
            "freeze_authority_revoked": None,
        }

    async def get_native_balance(self, address: str) -> dict[str, Any] | None:
        payload = await self._get(f"getAddressBalance?address={quote(address)}")
        if not isinstance(payload, dict) or payload.get("ok") is not True:
            return None
        return {"address": address, "nanoton": payload.get("result"), "symbol": "TON"}

    async def health(self) -> dict[str, Any]:
        ok = await self.ping()
        latest = None
        if ok:
            try:
                latest = await self.get_latest_block()
            except ProviderError:
                ok = False
        return {
            "slug": self.slug,
            "family": self.family.value,
            "status": "up" if ok else "down",
            "latest": latest,
            "notes": [
                "TON uses masterchain seqno, not EVM block numbers or Solana slots.",
                "Jetton mintable/admin fields stay on the TON metadata record.",
            ],
        }
