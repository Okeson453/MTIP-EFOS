"""Solana base58 and Pump.fun account/event decoding. Missing bytes stay undecoded."""

from __future__ import annotations

import base64
import struct
from typing import Any

from mtip.pumpfun.constants import (
    CREATE_EVENT_DISCRIMINATOR,
    CURVE_DISCRIMINATOR,
    PUMPSWAP_POOL_DISCRIMINATOR,
    TRADE_EVENT_DISCRIMINATOR,
)

_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_ALPHABET_INDEX = {char: index for index, char in enumerate(_ALPHABET)}


def b58encode(data: bytes) -> str:
    pad = 0
    for byte in data:
        if byte == 0:
            pad += 1
        else:
            break
    number = int.from_bytes(data, "big")
    encoded = ""
    while number:
        number, remainder = divmod(number, 58)
        encoded = _ALPHABET[remainder] + encoded
    return ("1" * pad) + encoded


def b58decode(value: str) -> bytes:
    if not value or any(char not in _ALPHABET_INDEX for char in value):
        raise ValueError("invalid base58")
    pad = 0
    for char in value:
        if char == "1":
            pad += 1
        else:
            break
    number = 0
    for char in value:
        number = number * 58 + _ALPHABET_INDEX[char]
    raw = number.to_bytes((number.bit_length() + 7) // 8, "big") if number else b""
    return (b"\x00" * pad) + raw


def is_solana_address(value: object) -> bool:
    if not isinstance(value, str) or not value:
        return False
    try:
        decoded = b58decode(value)
    except ValueError:
        return False
    return len(decoded) == 32


def decode_account_data(data: object) -> bytes | None:
    if isinstance(data, list) and data and isinstance(data[0], str):
        try:
            return base64.b64decode(data[0])
        except (ValueError, TypeError):
            return None
    if isinstance(data, str):
        try:
            return base64.b64decode(data)
        except (ValueError, TypeError):
            return None
    return None


def _read_string(buf: bytes, offset: int) -> tuple[str, int]:
    if offset + 4 > len(buf):
        raise ValueError("string length missing")
    size = struct.unpack_from("<I", buf, offset)[0]
    offset += 4
    if size > 512 or offset + size > len(buf):
        raise ValueError("string payload truncated")
    text = buf[offset : offset + size].decode("utf-8")
    return text, offset + size


def decode_bonding_curve(raw: bytes, *, owner: str | None = None) -> dict[str, Any] | None:
    """Decode a Pump.fun bonding-curve account. Returns None when bytes are incomplete."""
    if len(raw) < 49 or raw[:8] != CURVE_DISCRIMINATOR:
        return None
    virtual_token, virtual_sol, real_token, real_sol, supply = struct.unpack_from("<QQQQQ", raw, 8)
    complete = bool(raw[48])
    creator = b58encode(raw[49:81]) if len(raw) >= 81 else None
    return {
        "virtual_token_reserves": virtual_token,
        "virtual_sol_reserves": virtual_sol,
        "real_token_reserves": real_token,
        "real_sol_reserves": real_sol,
        "token_total_supply": supply,
        "complete": complete,
        "creator": creator,
        "owner": owner,
        "account_len": len(raw),
        "source": "solana-rpc",
    }


def decode_create_event(raw: bytes) -> dict[str, Any] | None:
    if len(raw) < 8 or raw[:8] != CREATE_EVENT_DISCRIMINATOR:
        return None
    try:
        offset = 8
        name, offset = _read_string(raw, offset)
        symbol, offset = _read_string(raw, offset)
        uri, offset = _read_string(raw, offset)
        if offset + 128 + 8 > len(raw):
            return None
        mint = b58encode(raw[offset : offset + 32])
        curve = b58encode(raw[offset + 32 : offset + 64])
        user = b58encode(raw[offset + 64 : offset + 96])
        creator = b58encode(raw[offset + 96 : offset + 128])
        timestamp = struct.unpack_from("<q", raw, offset + 128)[0]
        offset += 136
        reserves: dict[str, int] = {}
        names = (
            "virtual_token_reserves",
            "virtual_sol_reserves",
            "real_token_reserves",
            "token_total_supply",
        )
        for field in names:
            if offset + 8 > len(raw):
                break
            reserves[field] = struct.unpack_from("<Q", raw, offset)[0]
            offset += 8
    except (ValueError, UnicodeDecodeError, struct.error):
        return None
    return {
        "event": "create",
        "name": name or None,
        "symbol": symbol or None,
        "metadata_uri": uri or None,
        "mint": mint,
        "bonding_curve": curve,
        "user": user,
        "creator": creator,
        "timestamp": timestamp,
        **reserves,
        "source": "pumpfun-program-log",
    }


def decode_trade_event(raw: bytes) -> dict[str, Any] | None:
    if len(raw) < 129 or raw[:8] != TRADE_EVENT_DISCRIMINATOR:
        return None
    try:
        mint = b58encode(raw[8:40])
        sol_amount = struct.unpack_from("<Q", raw, 40)[0]
        token_amount = struct.unpack_from("<Q", raw, 48)[0]
        is_buy = bool(raw[56])
        user = b58encode(raw[57:89])
        timestamp = struct.unpack_from("<q", raw, 89)[0]
        virtual_sol, virtual_token, real_sol, real_token = struct.unpack_from("<QQQQ", raw, 97)
    except (ValueError, struct.error):
        return None
    return {
        "event": "buy" if is_buy else "sell",
        "mint": mint,
        "sol_amount_lamports": sol_amount,
        "token_amount": token_amount,
        "is_buy": is_buy,
        "wallet": user,
        "timestamp": timestamp,
        "virtual_sol_reserves": virtual_sol,
        "virtual_token_reserves": virtual_token,
        "real_sol_reserves": real_sol,
        "real_token_reserves": real_token,
        "source": "pumpfun-program-log",
    }


def decode_pumpswap_pool(raw: bytes, *, owner: str | None = None) -> dict[str, Any] | None:
    # Observed PumpSwap pool layout: discriminator, bump, index, then seven pubkeys.
    if len(raw) < 11 + (7 * 32) or raw[:8] != PUMPSWAP_POOL_DISCRIMINATOR:
        return None
    offset = 11
    names = (
        "creator",
        "base_mint",
        "quote_mint",
        "lp_mint",
        "pool_base_token_account",
        "pool_quote_token_account",
        "coin_creator",
    )
    decoded: dict[str, Any] = {
        "pool_bump": raw[8],
        "pool_index": struct.unpack_from("<H", raw, 9)[0],
        "owner": owner,
        "account_len": len(raw),
        "source": "solana-rpc",
    }
    for name in names:
        decoded[name] = b58encode(raw[offset : offset + 32])
        offset += 32
    if offset + 8 <= len(raw):
        decoded["lp_supply"] = struct.unpack_from("<Q", raw, offset)[0]
    return decoded


def program_data_blobs(log_messages: list[str]) -> list[bytes]:
    blobs: list[bytes] = []
    for line in log_messages:
        if not line.startswith("Program data: "):
            continue
        encoded = line.split(" ", 2)[2]
        try:
            blobs.append(base64.b64decode(encoded))
        except (ValueError, TypeError):
            continue
    return blobs
