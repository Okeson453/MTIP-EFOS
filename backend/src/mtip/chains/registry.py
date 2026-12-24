"""Supported chain families and adapter placeholders for Phase 2."""

from __future__ import annotations

from mtip.chains.base import ChainFamily

# Solana is the production priority. Other networks have adapter slots only.
CHAIN_ADAPTER_FAMILIES: dict[str, ChainFamily] = {
    "solana": ChainFamily.SOLANA,
    "ethereum": ChainFamily.EVM,
    "bnb": ChainFamily.EVM,
    "base": ChainFamily.EVM,
    "arbitrum": ChainFamily.EVM,
    "polygon": ChainFamily.EVM,
    "avalanche": ChainFamily.EVM,
    "optimism": ChainFamily.EVM,
    "sui": ChainFamily.MOVE,
    "aptos": ChainFamily.MOVE,
    "ton": ChainFamily.TON,
    "tron": ChainFamily.TRON,
}


def supported_chain_slugs() -> tuple[str, ...]:
    return tuple(CHAIN_ADAPTER_FAMILIES)
