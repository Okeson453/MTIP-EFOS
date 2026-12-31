# Phase 10 security audit

Date: 2026-12-31  
Scope: authentication, signer, transaction construction, APIs, WebSockets, data stores, workers, secrets, frontend session handling, logging, and deployment configuration.

Paper mode remains the default. Live signing stays fail-closed unless the owner activates live mode and the isolated signer is enabled. Findings below describe the repository as inspected before remediation, then the Phase 10 disposition.

Severity reflects impact on the trading or signing path if live execution is enabled.

## CRITICAL

### C1. Signer did not validate transaction instructions

Evidence: `backend/src/mtip/signer/validate.py` bound chain, wallet, key, side, notional, payload hash, nonce, and simulation, then returned success without decoding Solana instructions or EVM destination, calldata, spender, value, nonce, or gas.

Impact: an authorized payload hash could be replaced with an unrelated serialized transaction if the binder accepted the new hash. The signer would sign bytes it had not interpreted.

Remediation: `backend/src/mtip/signer/intent.py` decodes the unsigned payload before signing. Solana transactions must be signed by the authorized wallet, include the authorized mint, use only allowlisted programs, include a Jupiter swap program, and reject unconstrained system transfers, token approvals, and unknown programs. EVM transactions must match the chain ID, configured router or token, allowlisted selectors, finite approvals, and bounded gas. Undecodable payloads are rejected.

Status: remediated. Covered by `backend/tests/test_phase10_security.py` and the signer runtime fixture.

### C2. EVM approve and wrap skipped authorization consumption and were selector-only

Evidence: `backend/src/mtip/signer/engine.py` treated selectors `095ea7b3` and `d0e30db0` as preparatory and skipped consume. `evm_calldata_selector` inspected only the first four bytes.

Impact: an approve could target an arbitrary spender or unlimited amount while leaving the authorization reusable.

Remediation: preparatory payloads are still not the final consume step, but they must bind token, router spender, finite amount, zero approve value, wrap destination, chain ID, and gas. The authorization records `payload_step=preparatory`. A later non-preparatory signature consumes the authorization.

Status: remediated.

## HIGH

### H1. Authorization payload hash could be rebound arbitrarily

Evidence: `bind_authorization_payload` replaced `payload_hash` whenever the authorization was still issued.

Remediation: rebind is rejected after a swap hash is bound. Rebind remains available only while moving through a preparatory EVM step into the swap, and the signer independently rejects payloads that do not match the authorized intent.

Status: remediated.

### H2. Redis and Kafka lacked authentication

Evidence: development Compose published Redis and Redpanda without passwords. Production Compose previously ran Redis without `requirepass`.

Remediation: production Compose now requires `REDIS_PASSWORD` and authenticated Redis URLs. Production Redis is not published on a host port.

Remaining risk: development and CI still use unauthenticated Redis and Kafka on the local or job network. Production Kafka remains PLAINTEXT inside the Compose network. Treat those networks as trusted until SASL is added.

### H3. Signer internal token is shared, and authorization tokens were stored in plaintext

Evidence: `MTIP_SIGNER_INTERNAL_TOKEN` authenticates MLE to the signer. `risk_authorizations.token` stored the bearer secret.

Remediation: new authorizations store an HMAC digest and a Fernet ciphertext. MLE reveals the token only inside the execution process. Lookup still accepts legacy plaintext rows so existing records remain usable until they expire.

Remaining risk: the signer internal token remains a shared service secret. Rotate it out of band. Legacy plaintext authorization rows remain until consumed or expired.

### H4. Session cookie was script-readable and WebSocket tokens were placed in the query string

Evidence: the frontend wrote `mtip_session` from JavaScript. `wsUrl` appended `?token=`.

Remediation: login, MFA verification, and refresh set an HttpOnly cookie. The frontend no longer writes the session cookie. Browser sockets authenticate with the `mtip.<token>` subprotocol. Production rejects query-string WebSocket tokens. Development still accepts a query token for local tooling.

Remaining risk: the access token remains in `sessionStorage` for API `Authorization` headers.

### H5. Emergency sells skipped most pre-trade gates

Evidence: `evaluate_pre_trade` approved emergency sells immediately.

Remediation: emergency sells still proceed as protective exits, but they now require reliable market data and a positive exit size. The signer still binds wallet, chain, mint, and instructions. New entries remain blocked.

Remaining risk: emergency exits still skip liquidity, concentration, and strategy-promotion gates so a protective sell is not trapped by an entry check.

### H6. Operator `config:write` covered live-adjacent controls

Evidence: capital writes and strategy live promotion required only `config:write`, which operators hold.

Remediation: capital mutations and live promotion now require `risk:override`. Live promotion also requires the owner role.

### H7. API-key middleware skipped user and role checks

Evidence: middleware verified key hash and scopes, then continued without loading the owning user.

Remediation: API-key requests now require an active owning user, and the user's roles must grant the route permission in addition to the key scope.

## MEDIUM

### M1. No log redaction processor

Evidence: structlog emitted event dictionaries unchanged.

Remediation: log keys containing secret markers are replaced with `[redacted]`.

### M2. JWT algorithm was configurable

Remediation: settings reject any algorithm other than HS256.

### M3. Request bodies had no explicit size cap

Remediation: middleware rejects `Content-Length` above `MTIP_API_MAX_BODY_BYTES` (default 1,000,000).

### M4. Cookie-authenticated mutations lacked an Origin check

Remediation: cookie-only mutating requests with an Origin outside the CORS allowlist are rejected.

### M5. Broadcast exceptions could be retried while submission status was unknown

Remediation: a broadcast exception marks the order `broadcast_status_uncertain` and later cycles do not sign or submit that proposal again until the state is resolved. A successful prior sign attempt with no transaction hash is treated the same way.

## LOW

### L1. Development WebSocket query tokens remain accepted

Non-production environments still accept `?token=` so existing local clients keep working. Production rejects that path.

### L2. Signing-key rotation revokes the public reference

`POST /api/v1/security/signing-keys/revoke` and `/rotate` mark the key reference revoked. Replacement private material must be installed in the isolated signer environment. The API never returns key material.

## INFORMATIONAL

### I1. MEVGuardian is a heuristic gate

Assessments now record `protected_routing=false` and state that a configured router is not MEV protection. Outcome quality still depends on later fill observation.

### I2. Live execution remains disabled by default

`MTIP_TRADING_MODE=paper`, `MTIP_LIVE_TRADING_ENABLED=false`, and `MTIP_SIGNER_ENABLED=false` remain the safe defaults.

### I3. Agents cannot sign

The agent role has no `signing:sign` permission. Signer payloads that contain key-material field names are rejected.

## Dependency and secret scans

CI runs `scripts/dependency_scan.py` and `scripts/secret_scan.py`. Phase 10 local results are recorded in `ACCEPTANCE_TEST_REPORT.md`.
