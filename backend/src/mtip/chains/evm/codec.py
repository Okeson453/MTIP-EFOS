"""Minimal ABI helpers for ERC-20 metadata. Not a general-purpose decoder."""

from __future__ import annotations


def decode_abi_string(payload: str | None) -> str | None:
    if not payload or payload in {"0x", "0x0"}:
        return None
    try:
        raw = bytes.fromhex(payload[2:] if payload.startswith("0x") else payload)
    except ValueError:
        return None
    if len(raw) == 32:
        text = raw.rstrip(b"\x00").decode("utf-8", errors="ignore").strip()
        return text or None
    if len(raw) < 64:
        return None
    offset = int.from_bytes(raw[0:32], "big")
    if offset + 32 > len(raw):
        return None
    length = int.from_bytes(raw[offset : offset + 32], "big")
    start = offset + 32
    end = start + length
    if end > len(raw):
        return None
    text = raw[start:end].decode("utf-8", errors="ignore").strip()
    return text or None


def decode_abi_uint(payload: str | None) -> int | None:
    if not payload or payload in {"0x", "0x0"}:
        return None
    try:
        return int(payload, 16)
    except ValueError:
        return None


def hex_to_int(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(value, 16)
    except ValueError:
        return None
