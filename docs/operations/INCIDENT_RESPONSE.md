# Incident response

## First checks

1. `GET /health` and `GET /ready`
2. `docker compose ps`
3. `GET /api/v1/aal/health`
4. `GET /api/v1/integrity`
5. `GET /api/v1/aal/audit/verify`

## Containment

If trading behavior is unsafe, trigger emergency suspension. See [`EMERGENCY_SUSPENSION.md`](EMERGENCY_SUSPENSION.md). If signing must stop, disable the signer and live flag after suspension.

## Evidence

Preserve logs, audit events, DLQ records, and ledger rows. Do not delete fills or rewrite history to make a dashboard look healthy.

## Recovery

Fix the root cause, replay DLQ records only when safe, reconcile deployment state, and confirm paper mode unless live readiness still passes.

## Communication

Telegram alerts send only when configured. Missing credentials never produce a sent receipt.
