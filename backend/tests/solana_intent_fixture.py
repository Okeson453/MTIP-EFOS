"""Minimal Solana swap transactions for signer intent tests. No key material."""

from __future__ import annotations

import base64
import os

from mtip.mle.solana_tx import b58encode, encode_shortvec
from mtip.pumpfun.codec import b58decode

JUPITER = "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4"


def random_mint() -> str:
    return b58encode(os.urandom(32))


def legacy_jupiter_swap(wallet: str, mint: str, *, program: str = JUPITER) -> str:
    wallet_key = b58decode(wallet)
    mint_key = b58decode(mint)
    program_key = b58decode(program)
    header = bytes([1, 0, 2])
    accounts = wallet_key + mint_key + program_key
    blockhash = b"\x03" * 32
    instruction = bytes([2]) + encode_shortvec(2) + bytes([0, 1]) + encode_shortvec(1) + b"\x01"
    message = header + encode_shortvec(3) + accounts + blockhash + encode_shortvec(1) + instruction
    raw = encode_shortvec(1) + (b"\x00" * 64) + message
    return base64.b64encode(raw).decode()
