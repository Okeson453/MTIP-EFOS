"""Shared HTIS constants and classification labels."""

from __future__ import annotations

CLASSIFICATIONS: tuple[str, ...] = (
    "smart_money",
    "consistently_profitable",
    "early_buyer",
    "momentum_trader",
    "swing_trader",
    "high_frequency_trader",
    "insider_associated",
    "sniper",
    "market_maker",
    "suspected_coordinated",
    "high_risk",
)

QUOTE_MINTS = frozenset(
    {
        "So11111111111111111111111111111111111111112",
        "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
        "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",
    }
)

WINDOWS = ("7d", "30d", "90d", "lifetime")
