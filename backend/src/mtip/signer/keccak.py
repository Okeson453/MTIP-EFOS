"""Keccak-256 used by EVM signing. Distinct from NIST SHA3-256."""

from __future__ import annotations

_ROUND_CONSTANTS = (
    0x0000000000000001,
    0x0000000000008082,
    0x800000000000808A,
    0x8000000080008000,
    0x000000000000808B,
    0x0000000080000001,
    0x8000000080008081,
    0x8000000000008009,
    0x000000000000008A,
    0x0000000000000088,
    0x0000000080008009,
    0x000000008000000A,
    0x000000008000808B,
    0x800000000000008B,
    0x8000000000008089,
    0x8000000000008003,
    0x8000000000008002,
    0x8000000000000080,
    0x000000000000800A,
    0x800000008000000A,
    0x8000000080008081,
    0x8000000000008080,
    0x0000000080000001,
    0x8000000080008008,
)
_ROTATION = (
    (0, 36, 3, 41, 18),
    (1, 44, 10, 45, 2),
    (62, 6, 43, 15, 61),
    (28, 55, 25, 21, 56),
    (27, 20, 39, 8, 14),
)
_MASK = 0xFFFFFFFFFFFFFFFF


def keccak256(data: bytes) -> bytes:
    state = [[0] * 5 for _ in range(5)]
    rate = 136
    padded = bytearray(data)
    padded.append(0x01)
    while len(padded) % rate != rate - 1:
        padded.append(0x00)
    padded.append(0x80)
    for offset in range(0, len(padded), rate):
        block = padded[offset : offset + rate]
        for index in range(rate // 8):
            lane = int.from_bytes(block[index * 8 : (index + 1) * 8], "little")
            state[index % 5][index // 5] ^= lane
        _keccak_f(state)
    output = bytearray()
    index = 0
    while len(output) < 32:
        output.extend(state[index % 5][index // 5].to_bytes(8, "little"))
        index += 1
        if index == rate // 8 and len(output) < 32:
            _keccak_f(state)
            index = 0
    return bytes(output[:32])


def _keccak_f(state: list[list[int]]) -> None:
    for round_index in range(24):
        parity = [
            state[x][0] ^ state[x][1] ^ state[x][2] ^ state[x][3] ^ state[x][4] for x in range(5)
        ]
        mix = [parity[(x - 1) % 5] ^ _rot(parity[(x + 1) % 5], 1) for x in range(5)]
        for x in range(5):
            for y in range(5):
                state[x][y] ^= mix[x]
        x, y = 1, 0
        current = state[x][y]
        for _step in range(24):
            next_x, next_y = y, (2 * x + 3 * y) % 5
            current, state[next_x][next_y] = (
                state[next_x][next_y],
                _rot(current, _ROTATION[x][y]),
            )
            x, y = next_x, next_y
        for y in range(5):
            row = [state[x][y] for x in range(5)]
            for x in range(5):
                state[x][y] = row[x] ^ ((~row[(x + 1) % 5]) & row[(x + 2) % 5] & _MASK)
        state[0][0] ^= _ROUND_CONSTANTS[round_index]


def _rot(value: int, shift: int) -> int:
    shift %= 64
    if shift == 0:
        return value & _MASK
    return ((value << shift) | (value >> (64 - shift))) & _MASK
