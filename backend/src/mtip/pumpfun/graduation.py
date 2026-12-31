"""Graduation detection from on-chain curve completion and verified destination pools."""

from __future__ import annotations

from typing import Any

from mtip.pumpfun.constants import PUMPSWAP_PROGRAM


def detect_graduation(
    *,
    mint: str,
    curve: dict[str, Any] | None,
    pool_account: dict[str, Any] | None,
    pool_address: str | None,
    migrate_signature: str | None = None,
    migrate_time: object = None,
) -> dict[str, Any]:
    curve_complete = bool(curve and curve.get("complete") is True)
    real_token = curve.get("real_token_reserves") if curve else None
    reserves_drained = isinstance(real_token, int) and real_token == 0
    pool_owner = None
    if isinstance(pool_account, dict):
        pool_owner = pool_account.get("owner")
    pumpswap_verified = bool(pool_address and pool_owner == PUMPSWAP_PROGRAM)
    if not curve_complete and not reserves_drained:
        return {
            "mint": mint,
            "status": "not_graduated",
            "signature": None,
            "destination_pool": None,
            "pumpswap_available": False,
            "evidence": {
                "curve_complete": curve_complete,
                "real_token_reserves": real_token,
                "note": "Graduation is recorded only after on-chain completion evidence.",
            },
        }
    status = "pumpswap" if pumpswap_verified else "graduated"
    return {
        "mint": mint,
        "status": status,
        "signature": migrate_signature,
        "graduated_at": migrate_time,
        "destination_pool": pool_address if pumpswap_verified else None,
        "pumpswap_available": pumpswap_verified,
        "evidence": {
            "curve_complete": curve_complete,
            "real_token_reserves": real_token,
            "pool_owner": pool_owner,
            "pool_verified": pumpswap_verified,
            "migrate_signature": migrate_signature,
        },
    }
