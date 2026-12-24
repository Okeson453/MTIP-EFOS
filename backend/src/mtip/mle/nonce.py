"""EVM nonce reservation. A nonce is never reused for a different order."""

from __future__ import annotations


def next_nonce(*, stored_next: int | None, observed_pending: int) -> int:
    if observed_pending < 0:
        raise ValueError("observed nonce must be non-negative")
    if stored_next is None:
        return observed_pending
    return max(stored_next, observed_pending)


def release_unsubmitted(*, reserved: int, next_nonce: int, submitted: bool) -> int:
    if submitted:
        return next_nonce
    if next_nonce == reserved + 1:
        return reserved
    return next_nonce
