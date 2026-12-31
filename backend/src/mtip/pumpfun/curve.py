"""Bonding-curve derived metrics from verified reserve inputs."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from mtip.pumpfun.constants import (
    INITIAL_REAL_TOKEN_RESERVES,
    LAMPORTS_PER_SOL,
    TOKEN_DECIMALS,
)

PROGRESS_FORMULA = (
    "progress = (INITIAL_REAL_TOKEN_RESERVES - real_token_reserves) / "
    "INITIAL_REAL_TOKEN_RESERVES; complete curves report 1. "
    "INITIAL_REAL_TOKEN_RESERVES is the observed Pump.fun launch reserve 793100000000000."
)
PRICE_FORMULA = (
    "price_sol = (virtual_sol_reserves / 1e9) / (virtual_token_reserves / 1e6). "
    "Missing or zero virtual reserves leave price unavailable."
)


def curve_progress(state: dict[str, Any] | None) -> dict[str, Any]:
    if not state:
        return {
            "progress": None,
            "status": "unavailable",
            "reason": "bonding_curve_state_missing",
            "formula": PROGRESS_FORMULA,
        }
    if state.get("complete") is True:
        return {
            "progress": "1",
            "status": "complete",
            "reason": None,
            "formula": PROGRESS_FORMULA,
        }
    real_token = state.get("real_token_reserves")
    if not isinstance(real_token, int) or real_token < 0:
        return {
            "progress": None,
            "status": "unavailable",
            "reason": "real_token_reserves_unverified",
            "formula": PROGRESS_FORMULA,
        }
    if real_token > INITIAL_REAL_TOKEN_RESERVES:
        return {
            "progress": None,
            "status": "inconsistent",
            "reason": "real_token_reserves_exceed_initial",
            "formula": PROGRESS_FORMULA,
        }
    sold = INITIAL_REAL_TOKEN_RESERVES - real_token
    progress = (Decimal(sold) / Decimal(INITIAL_REAL_TOKEN_RESERVES)).quantize(
        Decimal("0.00000001")
    )
    return {
        "progress": str(progress),
        "status": "observed",
        "reason": None,
        "formula": PROGRESS_FORMULA,
    }


def curve_price_sol(state: dict[str, Any] | None) -> dict[str, Any]:
    if not state:
        return {
            "price_sol": None,
            "reason": "bonding_curve_state_missing",
            "formula": PRICE_FORMULA,
        }
    virtual_sol = state.get("virtual_sol_reserves")
    virtual_token = state.get("virtual_token_reserves")
    if not isinstance(virtual_sol, int) or not isinstance(virtual_token, int):
        return {
            "price_sol": None,
            "reason": "virtual_reserves_unverified",
            "formula": PRICE_FORMULA,
        }
    if virtual_sol <= 0 or virtual_token <= 0:
        return {"price_sol": None, "reason": "virtual_reserves_zero", "formula": PRICE_FORMULA}
    price = (Decimal(virtual_sol) / Decimal(LAMPORTS_PER_SOL)) / (
        Decimal(virtual_token) / Decimal(10**TOKEN_DECIMALS)
    )
    return {"price_sol": str(price), "reason": None, "formula": PRICE_FORMULA}


def curve_is_stale(observed_at_unix: int | None, *, now_unix: int, max_age_seconds: int) -> bool:
    if observed_at_unix is None:
        return True
    return (now_unix - observed_at_unix) > max_age_seconds
