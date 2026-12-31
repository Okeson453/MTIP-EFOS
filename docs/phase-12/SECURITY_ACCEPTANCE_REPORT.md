# Phase 12 security acceptance report

Date: 2026-12-31  
Scope: defensive verification of the MTIP platform. No exploit procedure is included.

Security acceptance is conditional. Live signing was not exercised.

## Verified controls

| Control | Result | Evidence |
|---|---|---|
| Unauthenticated private API | Pass | Capital status without a token and with a bad token returned 401 |
| Unauthenticated websocket | Pass | `/api/v1/dashboard/ws` without credentials returned HTTP 403 |
| Authenticated websocket | Pass | Subprotocol `mtip.<token>` delivered a paper dashboard snapshot |
| Live execute gate | Pass | Execute stayed blocked with broadcast false |
| Live activation gate | Pass | Activation returned 409 while MFA was not enrolled |
| Emergency stop | Pass | Owner emergency set `emergency_suspension`; reset returned paper |
| Signer isolation defaults | Pass | Signer disabled and not ready; deployment reported `keys_exposed=false` |
| Audit chain | Pass | Verification ok after runtime writes |
| Secret scan | Pass | `scripts/secret_scan.py`: 728 files, 0 findings |
| MFA replay | Pass | Enrollment test waits for a fresh TOTP code; full suite passed |
| MFA browser cookie | Remediated in source | `/api/session/mfa` sets HttpOnly `mtip_session`; final browser login did not require MFA |

## Findings

| ID | Severity | Status | Finding |
|---|---|---|---|
| S1 | High | Open | Kafka/Redpanda remains PLAINTEXT in development and production Compose |
| S2 | High | Open | Access tokens remain readable from `sessionStorage` |
| S3 | High | Open | Development Redis is unauthenticated and published on 6379 |
| S4 | Medium | Open | Production Redis password is required by Compose, not by application settings |
| S5 | Medium | Open | Signer internal token remains a shared service secret |
| S6 | Medium | Open | Legacy plaintext authorization rows remain valid until consumed or expired |
| S7 | Medium | Accepted residual | Emergency sells still skip entry-only liquidity and concentration gates |
| S8 | Medium | Open | MEVGuardian is heuristic and reports no private routing |
| S9 | Low | Open | `/metrics` is unauthenticated |
| S10 | Info | Closed in this phase | MFA login previously wrote a script-readable cookie |

No unresolved CRITICAL signing defect was found in source review. That review is not a live mainnet signing test.

## Dependency scan

A clean virtualenv install of `backend` plus `pip-audit` reported vulnerabilities only in the virtualenv bootstrap `pip==24.0`. The local `mtip` package was skipped because it is not on PyPI. The VM interpreter scan also reported unrelated system packages such as ansible and an older urllib3; those are not the clean application audit.

Frontend `npm audit` reported 2 moderate findings, `@isaacs/nonrecursive-glob-match` and `minimatch`, both with fixes available. Production `npm audit --omit=dev` reported 0 vulnerabilities.

## Database and Redis interruption

Stopping Redis made `/ready` return 503 with Redis down. After Redis restart, `/ready` returned 200 and worker heartbeats returned.

Stopping Postgres made `/ready` return 503 with database down. After Postgres restart, `/ready` returned 200, paper cash and mode survived, and workers stayed up.

Kafka interruption was not executed. The Redpanda process could not be stopped by this user.

## Acceptance

Security is acceptable for continued paper-mode operation. It is not accepted for production live execution while Kafka authentication, browser token storage, and development Redis exposure remain open.
