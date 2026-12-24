# Error codes

MTIP uses HTTP status codes plus FastAPI `detail` strings. Domain exceptions in `backend/src/mtip/core/errors.py` carry machine codes when raised internally.

## HTTP statuses

| Status | Typical meaning |
|---|---|
| 400 | Invalid payload, unsupported kind, or malformed decimal |
| 401 | Missing or invalid bearer token, bad login, invalid MFA code |
| 403 | Authenticated but missing permission, non-owner action, or agent sign/broadcast attempt |
| 404 | Token, pair, strategy, backtest, decision, alert, or report not found |
| 409 | Conflict: live gate closed, MFA replay, emergency/live transition refused, signer disabled |
| 429 | Rate limit exceeded |
| 500 | Unexpected worker or analytics failure |
| 502 | Isolated signer returned an invalid payload |
| 503 | Isolated signer unreachable or dependency unavailable |

## Domain codes

| Code | Meaning |
|---|---|
| `configuration_error` | Invalid runtime configuration |
| `authorization_error` | Caller is not authorized |
| `authentication_error` | Authentication required or failed |
| `dependency_unavailable` | Database, Redis, or bus unavailable |
| `signing_isolation_error` | Signing isolation rule violated |
| `event_contract_error` | Event envelope rejected |

## Fail-closed payload states

These are successful responses with honest unavailability, not transport errors: `unavailable`, `unverified`, `unconfigured`, `incomplete`, `blocked`, `not_ready`, `insufficient_sample`, `insufficient_coverage`, `degraded_no_xai_key`, `fallback_suspended`.
