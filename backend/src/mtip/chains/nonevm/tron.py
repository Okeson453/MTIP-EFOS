"""Tron adapter over TronGrid HTTP API."""

from __future__ import annotations

from typing import Any

from mtip.chains.base import ChainFamily
from mtip.config import Settings
from mtip.providers.errors import ProviderError
from mtip.providers.http import HttpProvider

USDT_TRC20 = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"


class TronAdapter:
    slug = "tron"
    family = ChainFamily.TRON

    def __init__(self, settings: Settings, http: HttpProvider) -> None:
        self._base = settings.tron_rpc_url.rstrip("/")
        self._http = http
        self._headers: dict[str, str] = {}
        if settings.tron_api_key and settings.tron_api_key.get_secret_value():
            self._headers["TRON-PRO-API-KEY"] = settings.tron_api_key.get_secret_value()

    async def _post(self, path: str, payload: dict[str, Any]) -> Any:
        return await self._http.post_json(
            "tron-rpc",
            f"{self._base}/{path.lstrip('/')}",
            payload,
            headers=self._headers or None,
            use_cache=False,
        )

    async def ping(self) -> bool:
        try:
            block = await self._post("wallet/getnowblock", {})
            return isinstance(block, dict) and "block_header" in block
        except ProviderError:
            return False

    async def get_latest_block(self) -> dict[str, Any]:
        block = await self._post("wallet/getnowblock", {})
        if not isinstance(block, dict):
            raise ProviderError("tron getnowblock returned a non-object", provider="tron-rpc")
        header = block.get("block_header")
        raw = header.get("raw_data") if isinstance(header, dict) else None
        return {
            "chain": self.slug,
            "block_number": raw.get("number") if isinstance(raw, dict) else None,
            "timestamp": raw.get("timestamp") if isinstance(raw, dict) else None,
            "block_id": block.get("blockID"),
        }

    async def get_transaction(self, tx_hash: str) -> dict[str, Any] | None:
        payload = await self._post("wallet/gettransactionbyid", {"value": tx_hash})
        if not isinstance(payload, dict) or not payload:
            return None
        ret = payload.get("ret")
        status = "confirmed"
        if isinstance(ret, list) and ret and isinstance(ret[0], dict):
            contract_ret = ret[0].get("contractRet")
            if contract_ret and contract_ret != "SUCCESS":
                status = "failed"
        return {
            "tx_hash": payload.get("txID") or tx_hash,
            "status": status,
            "raw": payload,
        }

    async def get_token_metadata(self, address: str) -> dict[str, Any] | None:
        # Constant calls need a hex contract; accept well-known base58 via wallet/getcontract.
        contract = await self._post("wallet/getcontract", {"value": address, "visible": True})
        if not isinstance(contract, dict) or not contract:
            return None
        decimals = await self._trc20_uint(address, "decimals()")
        symbol = await self._trc20_string(address, "symbol()")
        name = await self._trc20_string(address, "name()")
        return {
            "address": address,
            "name": name or contract.get("name"),
            "symbol": symbol,
            "decimals": decimals,
            "token_standard": "trc-20",
            "mint_authority_revoked": None,
            "freeze_authority_revoked": None,
        }

    async def _trc20_uint(self, address: str, selector: str) -> int | None:
        payload = await self._post(
            "wallet/triggerconstantcontract",
            {
                "owner_address": address,
                "contract_address": address,
                "function_selector": selector,
                "visible": True,
            },
        )
        results = payload.get("constant_result") if isinstance(payload, dict) else None
        if not isinstance(results, list) or not results or not isinstance(results[0], str):
            return None
        try:
            return int(results[0], 16)
        except ValueError:
            return None

    async def _trc20_string(self, address: str, selector: str) -> str | None:
        payload = await self._post(
            "wallet/triggerconstantcontract",
            {
                "owner_address": address,
                "contract_address": address,
                "function_selector": selector,
                "visible": True,
            },
        )
        results = payload.get("constant_result") if isinstance(payload, dict) else None
        if not isinstance(results, list) or not results or not isinstance(results[0], str):
            return None
        raw = bytes.fromhex(results[0])
        if len(raw) < 64:
            text = raw.rstrip(b"\x00").decode("utf-8", errors="ignore").strip()
            return text or None
        length = int.from_bytes(raw[32:64], "big")
        text = raw[64 : 64 + length].decode("utf-8", errors="ignore").strip()
        return text or None

    async def get_native_balance(self, address: str) -> dict[str, Any] | None:
        payload = await self._post("wallet/getaccount", {"address": address, "visible": True})
        if not isinstance(payload, dict):
            return None
        return {
            "address": address,
            "balance_sun": payload.get("balance", 0),
            "symbol": "TRX",
        }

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
                "Tron uses its own account and TRC-20 model.",
                "Resource/energy mechanics are not mapped onto EVM gas or Solana fees.",
            ],
        }
