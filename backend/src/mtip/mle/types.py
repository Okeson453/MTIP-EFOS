"""MLE constants and result labels. Simulated fills are never live executions."""

from __future__ import annotations

RESULT_LIVE = "live"
RESULT_PAPER = "paper"
RESULT_BLOCKED = "blocked"

EVM_CHAINS: tuple[str, ...] = (
    "ethereum",
    "bnb",
    "base",
    "arbitrum",
    "polygon",
    "avalanche",
    "optimism",
)
NON_EVM_CHAINS: tuple[str, ...] = ("solana", "sui", "aptos", "ton", "tron")
ALL_CHAINS: tuple[str, ...] = (*NON_EVM_CHAINS, *EVM_CHAINS)

SOLANA_WSOL = "So11111111111111111111111111111111111111112"
SOLANA_USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
PREVIEW_LAMPORTS = 1_000_000

LIVE_NOTE = (
    "Live on-chain broadcasting stays blocked unless Mode 2 is explicitly activated, "
    "MTIP_LIVE_TRADING_ENABLED is true, and the isolated signer is ready. "
    "Paper, simulated, and blocked attempts are never shown as live fills."
)
UNSUPPORTED_NOTE = (
    "This chain reports reachability only. Swap execution is not implemented here "
    "and is never fabricated."
)
