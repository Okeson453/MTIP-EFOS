"""Scoped emergency suspension checks. Protective exits stay separately authorized."""

from __future__ import annotations

from typing import Any

from mtip.db.models.risk import OperationalModeState

DEFAULT_SCOPE = {
    "global": True,
    "chains": [],
    "wallets": [],
    "strategies": [],
    "copy_trading": True,
    "new_entries": True,
}


def normalize_scope(raw: dict[str, Any] | None) -> dict[str, Any]:
    scope = dict(DEFAULT_SCOPE)
    if not raw:
        return scope
    scope["global"] = bool(raw.get("global", True))
    scope["chains"] = [str(item) for item in raw.get("chains") or []]
    scope["wallets"] = [str(item).lower() for item in raw.get("wallets") or []]
    scope["strategies"] = [str(item) for item in raw.get("strategies") or []]
    scope["copy_trading"] = bool(raw.get("copy_trading", True))
    scope["new_entries"] = bool(raw.get("new_entries", True))
    return scope


def emergency_blocks_entry(
    mode: OperationalModeState,
    *,
    side: str,
    chain_slug: str | None = None,
    wallet_address: str | None = None,
    strategy_id: str | None = None,
) -> str | None:
    if mode.mode != "emergency_suspension":
        return None
    if side == "sell":
        return None
    scope = normalize_scope(getattr(mode, "emergency_scope", None))
    if scope["global"] or scope["new_entries"]:
        return "emergency_suspension_blocks_new_entries"
    if chain_slug and chain_slug in scope["chains"]:
        return "emergency_chain_suspension_blocks_new_entries"
    if wallet_address and wallet_address.lower() in scope["wallets"]:
        return "emergency_wallet_suspension_blocks_new_entries"
    if strategy_id and strategy_id in scope["strategies"]:
        return "emergency_strategy_suspension_blocks_new_entries"
    return None


def copy_trading_suspended(mode: OperationalModeState | None) -> bool:
    if mode is None or mode.mode != "emergency_suspension":
        return False
    scope = normalize_scope(getattr(mode, "emergency_scope", None))
    return bool(scope["global"] or scope["copy_trading"])
