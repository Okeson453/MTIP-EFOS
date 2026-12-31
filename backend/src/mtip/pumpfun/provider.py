"""Pump.fun provider facade over HTTP metadata and Solana RPC. Keys stay server-side."""

from __future__ import annotations

from typing import Any

from mtip.chains.solana.adapter import SolanaAdapter
from mtip.config import Settings
from mtip.providers.errors import ProviderError
from mtip.providers.market import PumpFunClient
from mtip.pumpfun.codec import decode_account_data, decode_bonding_curve
from mtip.pumpfun.constants import PUMPFUN_PROGRAM


class PumpFunProvider:
    def __init__(
        self,
        settings: Settings,
        adapter: SolanaAdapter,
        http_client: PumpFunClient,
    ) -> None:
        self.settings = settings
        self.adapter = adapter
        self.http = http_client

    async def health(self) -> dict[str, Any]:
        rpc_ok = await self.adapter.ping()
        http_ok = False
        live_count = 0
        http_error = None
        try:
            rows = await self.http.currently_live(limit=1)
            http_ok = True
            live_count = len(rows)
        except ProviderError as exc:
            http_error = str(exc)
        helius = bool(self.settings.helius_api_key or self.settings.helius_rpc_url)
        return {
            "rpc": "up" if rpc_ok else "down",
            "http_currently_live": "up" if http_ok else "down",
            "http_error": http_error,
            "live_sample": live_count,
            "helius_configured": helius,
            "program": PUMPFUN_PROGRAM,
        }

    async def live_coins(self, *, limit: int = 50) -> list[dict[str, Any]]:
        return await self.http.currently_live(limit=limit)

    async def program_signatures(
        self, *, limit: int = 25, before: str | None = None
    ) -> list[dict[str, Any]]:
        return await self.adapter.get_signatures_for_address(
            PUMPFUN_PROGRAM, limit=limit, before=before
        )

    async def transaction(self, signature: str) -> dict[str, Any] | None:
        raw = await self.adapter.get_transaction(signature)
        if raw is None:
            return None
        raw["signature"] = signature
        return raw

    async def curve_state(self, address: str) -> dict[str, Any] | None:
        account = await self.adapter.get_parsed_account_raw(address)
        if not isinstance(account, dict):
            return None
        raw = decode_account_data(account.get("data"))
        if raw is None:
            return None
        decoded = decode_bonding_curve(raw, owner=str(account.get("owner") or "") or None)
        if decoded is None:
            return None
        decoded["address"] = address
        decoded["lamports"] = account.get("lamports")
        return decoded

    async def account(self, address: str) -> dict[str, Any] | None:
        return await self.adapter.get_parsed_account_raw(address)
