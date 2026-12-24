"""Aptos adapter over the public fullnode REST API."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from mtip.chains.base import ChainFamily
from mtip.providers.errors import ProviderError
from mtip.providers.http import HttpProvider

APTOS_COIN = "0x1::aptos_coin::AptosCoin"


class AptosAdapter:
    slug = "aptos"
    family = ChainFamily.MOVE

    def __init__(self, base_url: str, http: HttpProvider) -> None:
        self._base = base_url.rstrip("/")
        self._http = http

    async def ping(self) -> bool:
        try:
            ledger = await self._http.get_json("aptos-rpc", self._base, use_cache=False)
            return isinstance(ledger, dict) and "ledger_version" in ledger
        except ProviderError:
            return False

    async def get_latest_block(self) -> dict[str, Any]:
        ledger = await self._http.get_json("aptos-rpc", self._base, use_cache=False)
        if not isinstance(ledger, dict):
            raise ProviderError("aptos ledger response was not an object", provider="aptos-rpc")
        return {
            "chain": self.slug,
            "ledger_version": ledger.get("ledger_version"),
            "block_height": ledger.get("block_height"),
            "ledger_timestamp": ledger.get("ledger_timestamp"),
            "chain_id": ledger.get("chain_id"),
        }

    async def get_transaction(self, tx_hash: str) -> dict[str, Any] | None:
        try:
            payload = await self._http.get_json(
                "aptos-rpc",
                f"{self._base}/transactions/by_hash/{quote(tx_hash)}",
                use_cache=False,
            )
        except ProviderError as exc:
            if exc.status_code == 404:
                return None
            raise
        if not isinstance(payload, dict):
            return None
        success = payload.get("success")
        status = "confirmed" if success is True else "failed" if success is False else "pending"
        return {
            "tx_hash": payload.get("hash") or tx_hash,
            "version": payload.get("version"),
            "status": status,
            "raw": payload,
        }

    async def get_token_metadata(self, address: str) -> dict[str, Any] | None:
        coin_type = (
            address if "::" in address else APTOS_COIN if address in {"0x1", "0xa"} else address
        )
        if "::" in coin_type:
            resource = quote(f"0x1::coin::CoinInfo<{coin_type}>", safe="")
            account = coin_type.split("::", 1)[0]
            try:
                payload = await self._http.get_json(
                    "aptos-rpc",
                    f"{self._base}/accounts/{account}/resource/{resource}",
                )
            except ProviderError as exc:
                if exc.status_code == 404:
                    payload = None
                else:
                    raise
            if isinstance(payload, dict) and isinstance(payload.get("data"), dict):
                data = payload["data"]
                return {
                    "address": coin_type,
                    "name": data.get("name"),
                    "symbol": data.get("symbol"),
                    "decimals": data.get("decimals"),
                    "token_standard": "aptos-coin",
                    "mint_authority_revoked": None,
                    "freeze_authority_revoked": None,
                }
        try:
            fa = await self._http.get_json(
                "aptos-rpc",
                f"{self._base}/fungible_asset_metadata/{quote(address)}",
            )
        except ProviderError as exc:
            if exc.status_code == 404:
                return None
            raise
        if not isinstance(fa, dict):
            return None
        return {
            "address": address,
            "name": fa.get("name"),
            "symbol": fa.get("symbol"),
            "decimals": fa.get("decimals"),
            "token_standard": "aptos-fungible-asset",
            "mint_authority_revoked": None,
            "freeze_authority_revoked": None,
        }

    async def get_native_balance(self, address: str) -> dict[str, Any] | None:
        resource = quote(f"0x1::coin::CoinStore<{APTOS_COIN}>", safe="")
        try:
            payload = await self._http.get_json(
                "aptos-rpc",
                f"{self._base}/accounts/{quote(address)}/resource/{resource}",
            )
        except ProviderError as exc:
            if exc.status_code == 404:
                return {"address": address, "amount": "0", "symbol": "APT"}
            raise
        data = payload.get("data") if isinstance(payload, dict) else None
        coin = data.get("coin") if isinstance(data, dict) else None
        amount = coin.get("value") if isinstance(coin, dict) else None
        return {"address": address, "amount": amount, "symbol": "APT"}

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
                "Aptos assets may be Coin or Fungible Asset types.",
                "Move resource metadata is not interchangeable with ERC-20 or SPL mints.",
            ],
        }
