# Execution recovery

## Idempotency

Orders use `mle.order:{proposal.id}`. Signing attempts use a proposal-scoped idempotency key. A repeated signer request with the same key and payload returns the prior result. A repeated key with a different payload is rejected.

## Uncertain submission

If broadcast raises before a definitive accept or reject, MLE marks the order `broadcast_status_uncertain` and does not release the reservation as a completed failure. Later cycles skip that proposal when a successful sign attempt exists and no transaction hash is recorded. The system does not sign or submit again until an operator or confirmation path resolves the state.

If a transaction hash is known, confirmation monitoring continues. A confirmed failure is recorded without automatic resubmission.

## Provider failover and circuit breaking

RPC clients try configured endpoints in order. HTTP providers use bounded retries and circuit breakers (`circuit_failure_threshold`, `circuit_reset_seconds`). An open circuit fails the call instead of retrying without limit.

## Restart recovery

Submitted orders remain in the database. On the next MLE cycle, confirmation resumes from stored transaction hashes. Pending orders with an uncertain broadcast stay pending rather than being rebuilt.

## Dead-letter and workers

Event consumption retains the existing retry budget and `mtip.dlq` topic. Worker heartbeats and idempotent event keys remain the restart controls.

## Reconciliation

Chain balance observation and paper ledger reconstruction remain separate. Live fill quantity is applied only after confirmation reports a verified quantity. Missing fill quantity leaves the order unfilled rather than inventing proceeds.

## MEV and quotes

MEVGuardian still requires simulation, verified slippage, liquidity evidence, and a priority-fee bound. Phase 10 records that this is not private routing. Stale quotes remain rejected by quote-age checks.
