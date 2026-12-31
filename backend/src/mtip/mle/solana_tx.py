"""Solana transaction message extraction and signature insertion. No key material."""

from __future__ import annotations

import base64


def decode_shortvec(data: bytes, offset: int = 0) -> tuple[int, int]:
    value = 0
    shift = 0
    while True:
        if offset >= len(data):
            raise ValueError("truncated compact-u16")
        byte = data[offset]
        offset += 1
        value |= (byte & 0x7F) << shift
        if byte & 0x80 == 0:
            return value, offset
        shift += 7
        if shift > 21:
            raise ValueError("compact-u16 overflow")


def encode_shortvec(value: int) -> bytes:
    if value < 0:
        raise ValueError("compact-u16 must be non-negative")
    out = bytearray()
    remaining = value
    while True:
        byte = remaining & 0x7F
        remaining >>= 7
        if remaining:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def message_bytes(tx_bytes: bytes) -> bytes:
    count, offset = decode_shortvec(tx_bytes)
    start = offset + (64 * count)
    if start > len(tx_bytes):
        raise ValueError("transaction is shorter than its signature block")
    message = tx_bytes[start:]
    if not message:
        raise ValueError("transaction message is empty")
    return message


def insert_signature(tx_bytes: bytes, signature: bytes, *, index: int = 0) -> bytes:
    if len(signature) != 64:
        raise ValueError("Solana signature must be 64 bytes")
    count, offset = decode_shortvec(tx_bytes)
    if index < 0 or index >= count:
        raise ValueError("signature index is outside the transaction")
    start = offset + (64 * index)
    end = start + 64
    if end > len(tx_bytes):
        raise ValueError("transaction is shorter than its signature block")
    return tx_bytes[:start] + signature + tx_bytes[end:]


def decode_transaction(payload: str) -> bytes:
    try:
        return base64.b64decode(payload, validate=True)
    except Exception as exc:  # noqa: BLE001
        raise ValueError("unsigned Solana transaction must be base64") from exc


def encode_transaction(tx_bytes: bytes) -> str:
    return base64.b64encode(tx_bytes).decode("ascii")


_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58decode(value: str) -> bytes:
    if not value:
        raise ValueError("base58 value is empty")
    pad = 0
    for char in value:
        if char == "1":
            pad += 1
        else:
            break
    number = 0
    for char in value:
        index = _B58.find(char)
        if index < 0:
            raise ValueError("invalid base58 character")
        number = number * 58 + index
    raw = number.to_bytes((number.bit_length() + 7) // 8, "big") if number else b""
    return (b"\x00" * pad) + raw


def b58encode(data: bytes) -> str:
    value = int.from_bytes(data, "big")
    chars: list[str] = []
    while value:
        value, remainder = divmod(value, 58)
        chars.append(_B58[remainder])
    pad = 0
    for byte in data:
        if byte == 0:
            pad += 1
        else:
            break
    encoded = "".join(reversed(chars)) if chars else ""
    return ("1" * pad) + (encoded or ("" if pad else "1"))
