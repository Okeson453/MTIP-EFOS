# EOIU Phase 1 — Security findings and accounting remediation plan

Date: 2026-12-31

## Critical and high findings

### SEC-P1-01 Authorization payload rebinding

- Severity: Critical
- Files: `backend/src/mtip/rme/persist.py`, `backend/src/mtip/mle/engine.py`
- Finding: `bind_authorization_payload` overwrote `payload_hash` without requiring an issued, unconsumed authorization.
- Remediation: refuse bind unless status is `issued` and `consumed_at` is null; allow idempotent rebind of the same hash; allow a new hash only while the authorization remains unconsumed so legitimate EVM approve/wrap steps can proceed; refuse any bind after consume.

### SEC-P1-02 Preparatory EVM consume skip

- Severity: Critical
- Files: `backend/src/mtip/mle/adapters/evm.py`, `backend/src/mtip/signer/engine.py`
- Finding: preparatory detection searched for selectors anywhere in the unsigned hex. `2e1a7d4d` (WETH withdraw) moves value and skipped consume.
- Remediation: decode calldata and match the selector prefix only. Preparatory selectors are ERC-20 `approve` (`095ea7b3`) and WETH `deposit` (`d0e30db0`). Withdraw and swaps consume the authorization.

### SEC-P1-03 Production placeholder secrets

- Severity: High
- Files: `backend/src/mtip/config.py`, `docker-compose.prod.yml`
- Finding: production accepted `CHANGE_ME*` JWT secrets and owner passwords. Production Compose defaulted to development secrets.
- Remediation: reject `CHANGE_ME` and other known placeholders in production. Production Compose requires secrets instead of substituting development defaults.

### SEC-P1-04 Session revocation and privileged routes

- Severity: High
- Files: `backend/src/mtip/security/tokens.py`, `backend/src/mtip/api/middleware.py`, `backend/src/mtip/api/routes/auth.py`, `rme.py`, `mle.py`
- Finding: tokens without `jti` skipped session checks. Any `config:write` principal could mint API keys. Sign and execute lacked step-up.
- Remediation: require `jti`; restrict API-key creation to the owner; require step-up on sign and execute.

### ACC-P1-01 Reservation TTL and remaining capital

- Severity: High
- Files: `backend/src/mtip/rme/reservations.py`, `checks.py`, `hre/paper.py`
- Finding: reservations expired after 300 seconds even if the proposal or order was still in flight. Sizing did not check remaining capital. Paper trading did not lock the risk book.
- Remediation: extend in-flight reservations; reject buys that exceed remaining deployable capital; lock the paper allocator; count open plus pending positions.

### ACC-P1-02 Drawdown and fill honesty

- Severity: High
- Files: `backend/src/mtip/rme/exposure.py`, `backend/src/mtip/tae/engine.py`, `backend/src/mtip/mle/engine.py`
- Finding: drawdown equity used only today’s realized PnL. Live fill price could be derived from requested notional. TAE ignored skipped FIFO fills.
- Remediation: use lifetime realized PnL for drawdown; keep daily loss on the UTC day; refuse derived fill prices; mark TAE realized PnL unavailable when FIFO skips fills; confirm live fills only from persisted token quantity.

### ACC-P1-03 Experiment book

- Severity: Medium
- Finding: the `$20` experimental configuration was absent.
- Remediation: optional `MTIP_EXPERIMENT_PROFILE=usd20` enforces `$12` maximum deployable capital and an `$8` protected reserve. It is not a universal default.

## Phase 1 verification

- Alembic upgraded to `0017_eoiu_phase1_integrity`
- Backend pytest: 230 passed, 5 skipped
- Ruff and mypy passed
- Production Compose config validated with `.env.production.example`

## Residual risks

- Live signing and broadcast remain blocked by configuration.
- EVM wallet history and MCIE screening remain unimplemented.
- `/metrics` stays public for scrapers and does not expose secrets.
- Development Compose keeps documented development defaults.
- Production owners should enroll MFA. Unenrolled development login remains password-only.
