"""TAE constants. Missing capital or fills never become numeric PnL."""

from __future__ import annotations

BOOKS: tuple[str, ...] = ("live", "paper", "shadow", "simulated")
DIMENSIONS: tuple[str, ...] = ("strategy", "wallet", "chain", "agent")
RESULT_LABELS: dict[str, str] = {
    "live": "live",
    "paper": "paper",
    "shadow": "shadow",
    "simulated": "simulated",
}
TAE_NOTE = (
    "Live, paper, shadow, and simulated analytics stay on separate books. "
    "Missing capital, fills, prices, or sample size stay unavailable, unconfigured, "
    "or insufficient_sample. Simulated, paper, and shadow figures are never live realized profit."
)
MIN_CLOSED_TRADES = 1
