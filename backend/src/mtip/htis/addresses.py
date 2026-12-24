"""Public wallet address validation. Invalid addresses are rejected, never rewritten."""

from __future__ import annotations

_BASE58 = frozenset("123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz")


def is_solana_address(value: str) -> bool:
    if not isinstance(value, str):
        return False
    address = value.strip()
    return 32 <= len(address) <= 44 and all(char in _BASE58 for char in address)


def normalize_solana_address(value: str) -> str | None:
    address = value.strip()
    if not is_solana_address(address):
        return None
    return address
