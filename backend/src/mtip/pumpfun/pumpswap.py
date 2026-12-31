"""PumpSwap pool verification. Unverified accounts stay unavailable."""

from __future__ import annotations

from typing import Any

from mtip.pumpfun.codec import decode_account_data, decode_pumpswap_pool
from mtip.pumpfun.constants import PUMPSWAP_PROGRAM, WRAPPED_SOL


def inspect_pumpswap_pool(
    *,
    mint: str,
    pool_address: str | None,
    account: dict[str, Any] | None,
) -> dict[str, Any]:
    if not pool_address:
        return {
            "mint": mint,
            "pool_address": None,
            "verified": False,
            "reason": "pumpswap_pool_unobserved",
        }
    if not isinstance(account, dict):
        return {
            "mint": mint,
            "pool_address": pool_address,
            "verified": False,
            "reason": "pumpswap_account_unavailable",
        }
    owner = account.get("owner")
    raw = decode_account_data(account.get("data"))
    decoded = decode_pumpswap_pool(raw, owner=str(owner) if owner else None) if raw else None
    verified = owner == PUMPSWAP_PROGRAM and decoded is not None
    quote = decoded.get("quote_mint") if decoded else None
    base = decoded.get("base_mint") if decoded else None
    mint_match = mint in {base, quote} if decoded else False
    return {
        "mint": mint,
        "pool_address": pool_address,
        "owner_program": owner,
        "quote_mint": quote if quote else WRAPPED_SOL,
        "base_mint": base,
        "verified": bool(verified and mint_match),
        "decoded": decoded,
        "reason": None if verified and mint_match else "pumpswap_pool_unverified",
        "liquidity_note": "reserves_unverified" if decoded else "pool_account_undecoded",
    }
