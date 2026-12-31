# Phase 0 — Security report

Date: 2026-12-31  
Baseline: `main` at `c430c1704741250456fa525be33fa9248a66bb08`  
Scope: source inspection of auth, signer, MLE/RME gates, Compose, logging, and frontend session handling.  
This report names no secret values.

Paper mode is the default. Live broadcast stays fail-closed until live flags, signer readiness, and owner activation all pass. Capital-loss findings below apply after live mode is enabled, or if those gates are bypassed.

## Critical findings

### C1. Signer does not validate transaction instructions — Critical

`signer/validate.py` binds hashes, RME authorization, keys, mode, nonce, and simulation success. It does not decode Solana instructions or EVM `to` / `data` / `value` against an allowlist.

- Solana signing hashes the message and signs it (`signer/engine.py`, `mle/solana_tx.py`).
- `signer/canonical.py` requires a non-empty payload. It does not interpret instructions.
- Solana unsigned payload is Jupiter `swapTransaction`. A swapped aggregator response can still simulate.
- `POST /sign` on the isolated signer will sign any payload that passes hash, authorization, and simulation checks.

After live activation, MLE broadcasts without per-trade manual approval.

### C2. EVM approve/wrap can skip authorization consume — Critical

`is_preparatory_evm_payload` treats selector `095ea7b3` (approve) or `d0e30db0` (WETH deposit) as preparatory (`mle/adapters/evm.py`). The signer then does not consume the RME authorization (`signer/engine.py`). The check does not bind spender, token, or amount. Combined with C1, a preparatory approve can grant a third-party spender.

MLE itself approves the exact amount to the configured router. The hole is the signer HTTP boundary.

### C3. Redis and Kafka have no authentication — High

`docker-compose.yml` and `docker-compose.prod.yml` run Redis without `requirepass` and Redpanda with `PLAINTEXT`. Live activation reads Redis keys `mtip:signer:ready` and worker heartbeats. Rate limits, login lockout, and MFA replay also live in Redis.

Dev Compose publishes Redis `6379` and Kafka `19092`. A process that can write Redis can forge signer readiness or clear lockouts.

### C4. Shared signer token on the internal network — High

The signer binds `0.0.0.0:8010`. Compose does not publish 8010. Backend and MLE receive `MTIP_SIGNER_INTERNAL_TOKEN`. Compromise of the API or MLE container yields that token and database access to authorization tokens stored in `risk_authorizations.token`.

### C5. Session token readable by JavaScript — High

`frontend/src/lib/session.tsx` stores the access token in `sessionStorage` and sets `document.cookie = mtip_session=...` without `HttpOnly` or `Secure`. XSS can steal the owner session. Owner is the role that can sign, execute, change risk, and trigger emergency.

### C6. Emergency sells skip most RME gates — High

`evaluate_pre_trade` approves emergency sells immediately, skipping MCIE, liquidity, daily loss, and integrity. Instruction allowlisting is still absent, so a bad exit payload can still be signed if live trading and the signer are ready.

### C7. RPC URLs can reach logs — Medium

`Settings.solana_rpc_endpoints` can embed a Helius key in the query string. `providers/rpc.py` logs `endpoint=url` on failover. `logging.py` has no redaction processor.

## Checklist

| Item | Status | Evidence |
|---|---|---|
| Private-key handling | NEEDS UPGRADE | Keys load only in `signer/keystore.py` from signer env. API facade refuses key material. Keys are env-resident, no HSM. Signer shares DB/Redis with the stack. |
| Secret management | NEEDS UPGRADE | `.env` gitignored. Production rejects weak secrets. `scripts/secret_scan.py` is a small regex set. No external secret manager. |
| API authentication | NEEDS UPGRADE | Default-deny middleware, JWT `jti` sessions, HMAC API keys, Argon2id. HS256. Cookie not HttpOnly. |
| WebSocket authentication | NEEDS UPGRADE | Handshake checks query token, Bearer, or cookie. Query tokens can leak via logs. |
| Authorization boundaries | EXISTS | RBAC owner/operator/viewer/agent/signer. Agents cannot sign. Owner required for live, emergency, sign, execute. |
| Signer permissions | NEEDS UPGRADE | Purpose, chain, wallet, authorization, payload hash. No instruction allowlist. |
| Transaction instruction validation | MISSING | Simulation only. |
| Input validation | EXISTS | Pydantic on API and signer. Not a substitute for allowlisting. |
| Rate limiting | NEEDS UPGRADE | Redis per-IP window, fail-closed on Redis error. IP-only. |
| Replay protection | EXISTS | MFA TOTP replay, signer nonce replay, JWT `jti` revoke. |
| Idempotency | EXISTS | Unique signing/order/authorization keys, Redis publish lock, Kafka producer idempotence. |
| Dependency vulnerabilities | NEEDS UPGRADE | CI pip-audit and npm audit. Latest main: backend none; frontend moderate minimatch findings, blocking count 0. Backend has no lockfile. |
| Sensitive information in logs | NEEDS UPGRADE | JSON logs, no redaction. `/metrics` public. `/ready` can include dependency exception strings. |
| Production configuration | NEEDS UPGRADE | Prod Compose requires secrets, paper default. Redis/Kafka unauthenticated. API 8000 and frontend 3000 published. No TLS in Compose. |
| Instruction allowlisting | MISSING | No Solana program or EVM router allowlist in the signer. |
| Emergency stop | EXISTS | Owner + step-up. Reset returns to paper, never auto-live. |
| Strategy bypass of risk | EXISTS | MAE forbids `bypass_risk`. RME still assesses proposals. Residual: emergency sells. |
| Frontend private keys | EXISTS | Wallet import accepts addresses only. No frontend key material found. |

## What already prevents unauthorized paper-mode trades

- Paper default; live requires explicit flags, owner MFA, readiness, signer.
- API process does not load chain private keys.
- Agents cannot sign or broadcast.
- Withdrawals and treasury signing are rejected.
- RME authorizations are short-lived, proposal-bound, and consumed on non-preparatory signs.
- Emergency reset cannot restore live automatically.
- Default-deny HTTP auth, session revoke, MFA replay protection, audit hash chain.
- Missing market, fill, and security data stay unavailable.

## Tests covering security

`test_security.py`, `test_signer.py`, `test_audit_security.py`, `test_audit_authz.py`, `test_audit_signer_runtime.py`, `test_mle.py`, `test_rme.py`, `test_totp.py`, `test_config.py`, `test_eoiu_phase1.py`.

Not covered, because the controls do not exist: signer instruction allowlisting, preparatory approve spender binding, Redis auth, HttpOnly cookies, RPC URL redaction.

## Required security work before unrestricted live execution

1. Decode and allowlist Solana programs/accounts and EVM routers/selectors/spenders in the signer.
2. Bind EVM preparatory steps to the authorized swap and consume or separately authorize them.
3. Authenticate Redis and Kafka; stop publishing those ports.
4. Move session cookies to HttpOnly/Secure and stop putting JWTs in WebSocket query strings.
5. Redact provider URLs and secrets from logs.
6. Keep live activation fail-closed until the owner authorizes it.

No production secrets were read or written during this audit.
