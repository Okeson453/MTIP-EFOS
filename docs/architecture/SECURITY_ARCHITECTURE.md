# Security architecture

## Authentication and RBAC

`POST /api/v1/auth/login` issues a JWT. Protected routes require `Authorization: Bearer`. Roles and permissions are defined in `backend/src/mtip/security/rbac.py`:

| Role | Permissions |
|---|---|
| owner | all permissions, including `risk:override` and `signing:sign` |
| operator | system read, audit read, trading read, config write |
| viewer | system read, audit read, trading read |
| agent | system read, trading read, agent invoke |
| signer | `signing:sign` only |

`agent_may_sign()` is false. Agents cannot sign transactions.

## Signing isolation

Private keys and seed phrases belong only in the signer process (`MTIP_SIGNER_SOLANA_KEY`, `MTIP_SIGNER_EVM_KEY`). The API reports signer status without exposing keys (`keys_exposed=false`).

## MFA, vault, and treasury

Phase 15 adds TOTP MFA, encrypted secrets, rotation events, withdrawal restrictions, and treasury separation. Live activation requires owner authentication, a current MFA code, and `ACTIVATE LIVE TRADING`.

## Audit chain

`record_audit_event` serializes writers with `pg_advisory_xact_lock(1347269001)` and stores `prev_hash` plus `event_hash`. `GET /api/v1/audit/verify` and `GET /api/v1/aal/audit/verify` walk the chain.

## Transport and abuse controls

- Correlation ID header `X-Correlation-ID`
- Redis rate limit, default 600 requests per minute
- Production rejects default `MTIP_SECRET_KEY` and owner password values

## Reporting

See [`SECURITY.md`](../../SECURITY.md).
