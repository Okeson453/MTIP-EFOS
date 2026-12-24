# Transaction lifecycle

## Observed chain transactions

Ingestion persists confirmed and failed hashes with slots and timestamps in `transactions`. Failed transactions remain visible. They are not rewritten as successes.

## Paper lifecycle

1. MSE/MAE/RME produce or block a paper candidate.
2. HRE waits for a later persisted price after the configured delay.
3. The fill applies fees and slippage and writes `paper_trades`.
4. Stop-loss or trailing-stop can close the paper position.
5. TAE reconstructs paper cash and realized PnL from the filled ledger.

Paper transactions never create live `orders` or on-chain receipts.

## Live lifecycle

Live execution is implemented as a gated path and is currently blocked:

1. Owner activates live mode after readiness and MFA.
2. RME issues a short-lived authorization.
3. MLE quotes and simulates.
4. The isolated signer signs only if enabled, ready, and keyed.
5. Broadcast and receipt confirmation persist to `orders` and `transaction_receipts`.

The current environment has 0 live orders and 0 receipts. Missing signatures are never fabricated.

## Idempotency

`processed_events`, `transaction_ledger_keys`, and execution attempt records prevent duplicate processing. Replay of a completed paper or live action does not invent a second fill.
