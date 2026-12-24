"""Chain adapter protocol. Each network gets an independent adapter."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Protocol


class ChainFamily(StrEnum):
    EVM = "evm"
    SOLANA = "solana"
    MOVE = "move"
    TON = "ton"
    TRON = "tron"


class ChainAdapter(Protocol):
    """Independent per-network adapter. Do not assume identical semantics."""

    slug: str
    family: ChainFamily

    async def ping(self) -> bool:
        """Return True when the adapter can reach a healthy RPC."""

    async def get_latest_block(self) -> dict[str, Any]:
        """Return the latest confirmed block/slot metadata."""

    async def get_transaction(self, tx_hash: str) -> dict[str, Any] | None:
        """Fetch a canonical transaction by hash/signature."""

    async def get_token_metadata(self, address: str) -> dict[str, Any] | None:
        """Fetch token/mint metadata from chain state."""

    async def get_native_balance(self, address: str) -> dict[str, Any] | None:
        """Fetch the native-asset balance for an account."""

    async def health(self) -> dict[str, Any]:
        """Return a structured health snapshot for API and worker reporting."""
