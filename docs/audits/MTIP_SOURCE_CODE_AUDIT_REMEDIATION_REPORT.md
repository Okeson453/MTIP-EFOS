# MTIP source-code engineering audit remediation report

Date: 2026-12-25  
Repository: `Okeson453/mtip-trading-intelligence-platform`  
Constraint: paper mode remains the default. Live trading stays fail-closed. Missing prices, fills, and PnL are not fabricated. Sui, Aptos, TON, and Tron remain reachability-only.

This continuation started from `e170396153ac76fac2dc6426d2eccff01b6e4ddb`. The requested baseline `e29860b33063a283e03874d40571f8c597dbf6ab` is older than that commit. A re-audit of `e170396` found remaining checklist gaps. Those gaps are closed in this report.

Performance work after the original findings is recorded in [MTIP_PERFORMANCE_OPTIMIZATION_REPORT.md](MTIP_PERFORMANCE_OPTIMIZATION_REPORT.md).

## Verification summary

| Check | Result |
|---|---|
| `ruff check src tests` | passed |
| `ruff format --check src tests` | passed |
| `mypy src` | passed |
| Backend pytest before remediation | 177 passed, 2 skipped, 97.58s, coverage 49% (17,165 statements, 8,811 missed) |
| Backend pytest on `e170396` | 222 passed, 2 skipped, coverage 59% (18,185 statements, 7,541 missed) |
| Backend pytest after this continuation | 228 passed, 2 skipped, coverage 59% (18,278 statements, 7,552 missed). After the AAL advisory-lock fix, a full rerun passed 228, 2 skipped, 239.50s |
| Restart persistence | 1 passed as part of the full pytest run |
| Signer engine / signer app coverage | 84% / 97% (were 0% / 0% before the original remediation) |
| Frontend lint, typecheck, unit tests, build | passed; 15 unit tests |
| Playwright | 17 passed |
| Alembic | single head `0016_performance_indexes`; `downgrade -1` then `upgrade head` succeeded |
| `pip-audit` / `npm audit` / `scripts/dependency_scan.py` | no findings; `blocking_dependency_findings=0` |
| Secret scan | `scanned_files=517`, `secret_findings=0` |
| Markdown links | `checked_links=74`, `broken_links=0` |
| `GET /api/v1/rme/status` | unauthenticated 401; authenticated `mode=paper`, `new_entries_allowed=true` |

## SEC-01 — Signer authorization binding

- Severity: Critical
- Status: FIXED AND VERIFIED
- Root cause: a RiskAuthorization could be reused against a different proposal, chain, wallet, key, or unsigned payload. Simulation could accept a substitute payload. Authorization consumption was not atomic. After `e170396`, sign-time checks still did not require a matching persisted proposal, `chain_id`, side, or notional, the unsigned bytes were not rehashed immediately before signing, and the final transaction hash was not written into the audit trail after broadcast.
- Files: `backend/src/mtip/signer/canonical.py`, `validate.py`, `engine.py`, `simulation.py`, `app.py`, `backend/src/mtip/rme/persist.py`, `backend/src/mtip/mle/engine.py`, `backend/src/mtip/db/models/risk.py`, `backend/alembic/versions/0014_audit_remediation.py`
- Implementation: authorization is bound to `proposal_id`, `chain_id`, `wallet_address`, `key_reference`, `transaction_intent`, `side`, `max_notional_usd`, and the canonical unsigned-transaction SHA-256 `payload_hash`. Pre-sign validation now requires the persisted proposal, matching chain id, `swap` intent, matching side, and proposal size within `max_notional_usd`. The signer rehashes immediately before signing and rejects any mismatch with the approved hash. Simulation uses only those unsigned bytes and rejects `simulation_payload` substitutes. An active key must match chain, address, and an allowlisted `key_purpose`; `key_purpose=None` is rejected. The loaded keystore key is proven against `key_reference`. Consumption uses `SELECT FOR UPDATE` / `UPDATE ... WHERE consumed_at IS NULL`. After a successful broadcast, `record_broadcast_hash` writes proposal, authorization, key reference, payload hash, simulation result, and final transaction hash into the SHA-256 audit trail.
- Tests: `backend/tests/test_signer.py`, `backend/tests/test_audit_signer_runtime.py`, `backend/tests/test_audit_security.py`. Negative cases cover missing proposal, chain mismatch, side mismatch, unbound authorization, hash mismatch, and concurrent consume.
- Remaining risk: after a successful consume, a replay fails closed as `rme_authorization_not_issued` rather than `rme_authorization_already_consumed`. Both outcomes refuse the signature.

## SEC-02 — Default-deny API and WebSocket authentication

- Severity: Critical
- Status: FIXED AND VERIFIED
- Root cause: private HTTP and dashboard/AAL WebSocket routes were reachable without a session. After `e170396`, JWT sessions were authenticated, but middleware did not enforce the route permission for JWT users, and trading GET routes were not mapped to `trading:read`.
- Files: `backend/src/mtip/api/auth_policy.py`, `middleware.py`, `deps.py`, `ws_auth.py`, frontend session, middleware, API, and Playwright auth helpers
- Implementation: default-deny authentication on private routes. Public allowlist is `/health`, `/ready`, `/metrics`, `/api/v1/auth/login`, `/api/v1/auth/refresh`, and `/api/v1/auth/mfa/verify`. OpenAPI stays available outside production. WebSockets authenticate before accept and close 1008 when the session is missing, expired, or revoked. JWT users are loaded with roles and rejected with 403 when the required permission is missing. GET paths under MLE, RME, ledger, TAE, portfolio, orders, and positions require `trading:read`. Object-level ownership applies to user-owned records such as HTIS watchlists. Book-scoped orders, positions, proposals, receipts, and assessments are gated by RBAC because they have no `owner_user_id`. The terminal stores a session cookie and sends the Bearer token on API and WebSocket calls.
- Tests: `backend/tests/test_audit_security.py`, `backend/tests/test_audit_authz.py`, `backend/tests/test_audit_integration.py`, authenticated integration and Playwright suites. Unauthenticated WebSocket disconnects assert close code 1008.
- Remaining risk: `/metrics` remains public so scrapers can collect process metrics. It does not expose secrets. Trading records remain book-scoped rather than per-user owned.

## SEC-03 — Production signer internal token

- Severity: High
- Status: FIXED AND VERIFIED
- Root cause: a missing, short, or known development `signer_internal_token` could be accepted, and the token could leak through logs or serialization.
- Files: `backend/src/mtip/signer/app.py`, `backend/src/mtip/config.py`
- Implementation: production rejects missing, short, low-entropy, or known-dev tokens, including an empty token. Comparison uses `hmac.compare_digest` after a length check. The token is not logged or serialized. `model_dump` of production settings does not contain the token.
- Tests: `backend/tests/test_audit_security.py` and signer runtime tests
- Remaining risk: development Compose still uses the documented development token. Production configuration must set a strong secret.

## AUTH-01 — MFA, lockout, API keys, and step-up

- Severity: Medium
- Status: FIXED AND VERIFIED
- Root cause: enrolled MFA was not required at login, API-key authentication was incomplete, and privileged actions lacked step-up.
- Files: `backend/src/mtip/api/routes/auth.py`, `backend/src/mtip/api/middleware.py`, `backend/src/mtip/security/mfa.py`, `apikeys.py`, `sessions.py`, `stepup.py`, `throttle.py`
- Implementation: enrolled users receive an MFA challenge at login. Failed login and MFA attempts are rate-limited with email and IP identities. TOTP replay is rejected. API keys use a constant-time hash, scopes, expiry, revocation, and `last_used_at`, which is now written on successful API-key authentication. Privileged actions require recent authentication or MFA step-up. MFA replay keys include user, credential, and counter so re-enrollment does not collide with a previous secret.
- Tests: `backend/tests/test_audit_authz.py` covers MFA login, TOTP replay, MFA lockout, login lockout, and stale-session step-up against `POST /api/v1/security/vault`. `backend/tests/test_audit_integration.py` covers API-key use, `last_used_at`, expiry, and revocation.
- Remaining risk: the development owner account is not MFA-enrolled, so local login still returns an access token. Production owners should enroll MFA.

## RISK-01 — Atomic exposure reservations

- Severity: High
- Status: FIXED AND VERIFIED
- Root cause: concurrent approvals could claim the last exposure slot because reservations were not persisted and serialized. After `e170396`, cancelled or failed orders did not always release the reservation.
- Files: `backend/src/mtip/rme/reservations.py`, `engine.py`, `exposure.py`, `persist.py`
- Implementation: buy proposals create persistent `RiskReservation` rows. Active reservations count toward exposure, notional, and concurrent-position limits. Risk decisions lock the risk book so claim and reservation are atomic. Reservations release on reject, expiry, cancel, failed order, or failed execution, convert on confirmed execution, and reconcile when abandoned.
- Tests: `backend/tests/test_audit_risk_exec.py`, including last-slot concurrency
- Remaining risk: sell proposals do not reserve buy-side exposure. That matches the current buy-reservation design.

## RISK-02 — Live daily realized PnL

- Severity: High
- Status: FIXED AND VERIFIED
- Root cause: daily loss could not be trusted from reconciled live fills and closed FIFO lots, and paper results could be mixed in.
- Files: `backend/src/mtip/rme/exposure.py`, `persist.py`
- Implementation: live daily realized PnL uses reconciled live fills and closed FIFO lots only, includes fees, uses the UTC day boundary, and accounts for partial fills, exits, corrections, and reverted transactions. Missing or stale live accounting fails closed with `realized_pnl_unavailable`. Paper books stay separate.
- Tests: deterministic cases in `backend/tests/test_audit_risk_exec.py` cover stale ledger, dropped receipt, zero-quantity partial fill, fees, UTC day boundary, and fail-closed unavailable accounting.
- Remaining risk: an empty live ledger reports unavailable or empty-ledger sources rather than a fabricated profit.

## RISK-03 — Peak-to-trough drawdown

- Severity: Medium
- Status: FIXED AND VERIFIED
- Root cause: drawdown was not reconstructed from a persisted high-water mark per book.
- Files: `backend/src/mtip/rme/exposure.py`, `backend/src/mtip/db/models/risk.py`
- Implementation: timestamped equity snapshots, or ledger reconstruction, maintain a high-water mark per book. Drawdown is peak-to-trough from that high-water mark to current equity.
- Tests: deterministic drawdown cases in `backend/tests/test_audit_risk_exec.py`
- Remaining risk: a book with no equity history reports drawdown from the available snapshot source and does not invent a peak.

## EXEC-01 — Concurrency-safe nonce reservation

- Severity: Medium-High
- Status: FIXED AND VERIFIED
- Root cause: concurrent workers could reserve the same chain nonce, and dropped or replacement transactions were not reconciled before reuse.
- Files: `backend/src/mtip/mle/persist.py`, `engine.py`, `backend/src/mtip/db/models/execution.py`, `backend/alembic/versions/0015_nonce_reservation_indexes.py`
- Implementation: nonce reservation uses a row lock and a unique active `(chain, account, nonce)` partial index. Reservation is idempotent per proposal. Pending nonces are reconciled before a new reservation. Released or dropped proposal keys can be reused. The first `ChainNonce` insert uses PostgreSQL `ON CONFLICT DO NOTHING`.
- Tests: `backend/tests/test_audit_risk_exec.py` reserves eight nonces concurrently across sessions and requires eight unique values.
- Remaining risk: public RPC confirmation delay can leave a nonce submitted until reconciliation observes the receipt.

## CHAIN-01 — Explicit chain capability flags

- Severity: Medium
- Status: FIXED AND VERIFIED
- Root cause: adapters did not publish a uniform capability matrix, so unsupported actions could look available. After `e170396`, live execution and some API actions still did not fail explicitly for unsupported quote, simulation, signing, broadcast, discovery, screening, or wallet history.
- Files: `backend/src/mtip/chains/capabilities.py`, `backend/src/mtip/mle/engine.py`, `backend/src/mtip/api/routes/mcie.py`, `backend/src/mtip/api/routes/htis.py`, chain API and dashboard payloads, frontend chains page
- Implementation: every adapter exposes boolean flags for discovery, market data, wallet history, security screening, quote, simulation, signing, broadcast, and reconciliation. Solana enables the full set. EVM execution chains set `wallet_history` false. Sui, Aptos, TON, and Tron remain reachability-only with all execution flags false. Live execution requires quote, simulation, signing, and broadcast. Scanner requests for unsupported discovery or screening, and HTIS wallet registration for unsupported wallet history, return 409. Capability attachment does not overwrite adapter methods such as `quote()`.
- Tests: `backend/tests/test_audit_security.py` checks built adapters and the twelve-chain matrix. `backend/tests/test_audit_integration.py` asserts `scanner?chain=sui` and HTIS wallet registration with `chain=ethereum` return 409.
- Remaining risk: reachability-only chains still cannot discover, quote, sign, or broadcast. HTIS wallet history remains Solana-only.

## TEST-01 — Behavioral coverage

- Severity: High
- Status: FIXED AND VERIFIED
- Root cause: signer, engine, worker, and authorization paths lacked negative, concurrency, and failure-recovery tests. Baseline coverage was 49%, with signer engine and app at 0%.
- Files: `backend/tests/test_audit_*.py`, `backend/tests/authutil.py`, `backend/tests/test_signer.py`, `backend/tests/test_integration.py`, updated integration and Playwright suites
- Implementation: added behavioral, negative, concurrency, and failure-recovery tests for the signer engine and HTTP app, MLE, RME, TAE, HTIS, WIE, MSE, MAE, and workers. Private tests authenticate. This continuation added signer binding cases, TOTP replay and step-up cases, API-key `last_used_at` and expiry, live PnL fail-closed cases, concurrent nonce reservation, capability contract checks, opportunity-detail lookup, and concurrent AAL notification dedupe.
- Tests: full pytest with coverage, listed above. Measured coverage after this continuation is 59%. Signer engine is 84%. Signer app is 97%.
- Remaining risk: worker modules and some live-provider paths remain partially covered because they depend on process loops or external networks. Live broadcast stayed disabled. `src/mtip/workers/signer.py` remains at 0% because the signer process entry point is not imported by the unit suite; signer engine and HTTP app behavior are covered separately.

## DEP-01 — Dependencies, migrations, and repository verification

- Severity: High
- Status: FIXED AND VERIFIED
- Root cause: unpatched `orjson` 3.13.0 and Next.js nested `postcss` 8.4.31 were present. Verification also required a single Alembic head, secret scan, and the full lint/test/build set.
- Files: `backend/pyproject.toml`, JSON import sites, `frontend/package.json`, `frontend/package-lock.json`, `SECURITY.md`
- Implementation: runtime JSON uses `meteorjson` 3.13.0, the API-compatible maintained replacement for unpatched `orjson`. Next.js 15.5.31 keeps patched `postcss` 8.5.35 through `overrides.next.postcss`. Next.js 16 was not taken because that advertised fix is a major upgrade. Lockfiles were regenerated. Migrations `0014` through `0016` keep a single head. This continuation also made opportunity detail load by token id instead of the latest 200-row board, and made concurrent AAL alert inserts idempotent. Each raise takes a transaction-scoped advisory lock on the dedupe key, then inserts or reuses the existing notification, so a unique `dedupe_key` race cannot 500 an alert cycle.
- Tests and scans: ruff, mypy, pytest with coverage, frontend lint/typecheck/test/build, Playwright, dependency scan, secret scan, markdown link check, Alembic upgrade/downgrade
- Remaining risk: `pip-audit` skips the local `mtip` package because it is not published on PyPI. Next.js 16 remains an optional future major upgrade.

## Performance follow-on

The mandatory performance phase ran only after the original findings. Measured before/after numbers, including unchanged RME p50 and the official RME p95 tail, are in the companion performance report. Signer, authentication, reservation, nonce, and live fail-closed controls were not relaxed.
