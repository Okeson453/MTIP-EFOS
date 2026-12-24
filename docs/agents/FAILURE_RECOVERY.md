# Failure recovery

## Grok unavailable

- Missing key → `degraded_no_xai_key`
- Runtime client failure after configuration → `fallback_suspended`
- Fallback continues monitoring and suspends new proposals
- Fallback outputs are labelled `deterministic_fallback`

## Provider or integrity failure

If market data is unreliable, new entries stay blocked. MAE does not invent prices or security checks to keep a cycle moving.

## Persistence and restart

Agent executions, decisions, and heartbeats persist. After restart, workers resume from stored state. Stale heartbeats surface in AAL health.

## Dead letters

Deployment DLQ records failed event deliveries. Operators inspect `GET /api/v1/deployment/dlq` and replay only after the root cause is fixed.

## What recovery does not do

Recovery never fabricates a Grok response, a risk approval, a signature, or a fill.
