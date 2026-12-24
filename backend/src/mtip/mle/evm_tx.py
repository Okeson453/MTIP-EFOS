"""Minimal RLP and EIP-1559 transaction assembly. Signing stays in the isolated signer."""

from __future__ import annotations


def rlp_encode(item: int | bytes | list[object] | object) -> bytes:
    if isinstance(item, int):
        if item < 0:
            raise ValueError("RLP integers must be non-negative")
        if item == 0:
            return b"\x80"
        raw = item.to_bytes((item.bit_length() + 7) // 8, "big")
        return _encode_bytes(raw)
    if isinstance(item, bytes):
        return _encode_bytes(item)
    if isinstance(item, list):
        payload = b"".join(rlp_encode(part) for part in item)
        if len(payload) < 56:
            return bytes([0xC0 + len(payload)]) + payload
        length = _length_bytes(len(payload))
        return bytes([0xF7 + len(length)]) + length + payload
    raise TypeError("RLP item must be an int, bytes, or list")


def _encode_bytes(raw: bytes) -> bytes:
    if len(raw) == 1 and raw[0] < 0x80:
        return raw
    if len(raw) < 56:
        return bytes([0x80 + len(raw)]) + raw
    length = _length_bytes(len(raw))
    return bytes([0xB7 + len(length)]) + length + raw


def _length_bytes(length: int) -> bytes:
    return length.to_bytes((length.bit_length() + 7) // 8, "big")


def address_bytes(address: str) -> bytes:
    text = address[2:] if address.startswith("0x") else address
    raw = bytes.fromhex(text)
    if len(raw) != 20:
        raise ValueError("EVM address must be 20 bytes")
    return raw


def unsigned_eip1559(
    *,
    chain_id: int,
    nonce: int,
    max_priority_fee: int,
    max_fee: int,
    gas_limit: int,
    to: str,
    value: int,
    data: bytes,
) -> bytes:
    body = rlp_encode(
        [
            chain_id,
            nonce,
            max_priority_fee,
            max_fee,
            gas_limit,
            address_bytes(to),
            value,
            data,
            [],
        ]
    )
    return b"\x02" + body


def signed_eip1559(unsigned: bytes, raw_signature: bytes) -> bytes:
    if not unsigned.startswith(b"\x02"):
        raise ValueError("unsigned payload is not an EIP-1559 transaction")
    if len(raw_signature) != 65:
        raise ValueError("raw EVM signature must be 65 bytes")
    fields = _decode_list(unsigned[1:])
    if len(fields) != 9:
        raise ValueError("unsigned EIP-1559 payload has an unexpected field count")
    y_parity = raw_signature[64]
    r_value = int.from_bytes(raw_signature[:32], "big")
    s_value = int.from_bytes(raw_signature[32:64], "big")
    signed = list(fields) + [y_parity, r_value, s_value]
    return b"\x02" + rlp_encode(signed)


def _decode_list(payload: bytes) -> list[object]:
    if not payload:
        raise ValueError("empty RLP payload")
    prefix = payload[0]
    if prefix < 0xC0:
        raise ValueError("RLP payload is not a list")
    if prefix < 0xF8:
        body = payload[1 : 1 + (prefix - 0xC0)]
    else:
        length_size = prefix - 0xF7
        length = int.from_bytes(payload[1 : 1 + length_size], "big")
        body = payload[1 + length_size : 1 + length_size + length]
    items: list[object] = []
    offset = 0
    while offset < len(body):
        item, consumed = _decode_item(body[offset:])
        items.append(item)
        offset += consumed
    return items


def _decode_item(payload: bytes) -> tuple[object, int]:
    prefix = payload[0]
    if prefix < 0x80:
        return prefix, 1
    if prefix < 0xB8:
        length = prefix - 0x80
        raw = payload[1 : 1 + length]
        if length == 0:
            return b"", 1
        if length == 1 and raw[0] < 0x80:
            return raw[0], 2
        return raw, 1 + length
    if prefix < 0xC0:
        length_size = prefix - 0xB7
        length = int.from_bytes(payload[1 : 1 + length_size], "big")
        start = 1 + length_size
        raw = payload[start : start + length]
        return raw, start + length
    if prefix < 0xF8:
        length = prefix - 0xC0
        nested = _decode_list(payload[: 1 + length])
        return nested, 1 + length
    length_size = prefix - 0xF7
    length = int.from_bytes(payload[1 : 1 + length_size], "big")
    total = 1 + length_size + length
    nested = _decode_list(payload[:total])
    return nested, total
