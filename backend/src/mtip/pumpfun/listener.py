"""Launch listener helpers: HTTP live coins plus program signatures."""

from __future__ import annotations

from typing import Any

from mtip.pumpfun.codec import is_solana_address
from mtip.pumpfun.provider import PumpFunProvider


def normalize_http_coin(row: dict[str, Any]) -> dict[str, Any] | None:
    mint = row.get("mint")
    if not is_solana_address(mint):
        return None
    creator = row.get("creator") if is_solana_address(row.get("creator")) else None
    curve = row.get("bonding_curve") if is_solana_address(row.get("bonding_curve")) else None
    associated = (
        row.get("associated_bonding_curve")
        if is_solana_address(row.get("associated_bonding_curve"))
        else None
    )
    complete = row.get("complete") if isinstance(row.get("complete"), bool) else None
    lifecycle = (
        "pumpswap" if row.get("pump_swap_pool") else ("graduated" if complete else "bonding_curve")
    )
    return {
        "mint": mint,
        "creator_wallet": creator,
        "name": row.get("name") if isinstance(row.get("name"), str) else None,
        "symbol": row.get("symbol") if isinstance(row.get("symbol"), str) else None,
        "metadata_uri": row.get("metadata_uri")
        if isinstance(row.get("metadata_uri"), str)
        else None,
        "create_signature": row.get("create_tx") if isinstance(row.get("create_tx"), str) else None,
        "bonding_curve": curve,
        "associated_bonding_curve": associated,
        "complete": complete,
        "lifecycle": lifecycle,
        "pumpswap_pool": row.get("pump_swap_pool")
        if is_solana_address(row.get("pump_swap_pool"))
        else None,
        "timestamp": row.get("created_timestamp"),
        "http_virtual_sol_reserves": row.get("virtual_sol_reserves"),
        "http_virtual_token_reserves": row.get("virtual_token_reserves"),
        "provenance": {"source": "pumpfun-http-currently-live"},
    }


class PumpFunLaunchListener:
    def __init__(self, provider: PumpFunProvider) -> None:
        self.provider = provider

    async def discover(
        self, *, http_limit: int, signature_limit: int, before: str | None
    ) -> dict[str, Any]:
        coins: list[dict[str, Any]] = []
        http_error = None
        try:
            for row in await self.provider.live_coins(limit=http_limit):
                normalized = normalize_http_coin(row)
                if normalized is not None:
                    coins.append(normalized)
        except Exception as exc:  # noqa: BLE001
            http_error = str(exc)
        signatures = await self.provider.program_signatures(limit=signature_limit, before=before)
        return {
            "http_coins": coins,
            "http_error": http_error,
            "signatures": signatures,
        }
