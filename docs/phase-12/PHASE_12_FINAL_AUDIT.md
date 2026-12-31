# Phase 12 final audit

Date: 2026-12-31  
Branch: `cursor/phase-12-production-readiness-3e7e`  
Stack parent: Phase 11 at `57d7622100af369e44845fe6d985f194db941c48`  
Alembic: `0036_phase10_security` is both head and current.

Phase 12 is a verification and remediation pass. MTIP is not declared production-ready.

Statuses used below:

- IMPLEMENTED AND VERIFIED
- PARTIALLY IMPLEMENTED
- NOT IMPLEMENTED
- BLOCKED
- NOT APPLICABLE, WITH REASON

IMPLEMENTED AND VERIFIED means source, named tests, and this run's checks agree. It does not mean live profitability.

## Runtime environment

Local services on this VM: Postgres 5432, Redis 6379, Redpanda 19092, API 8000, frontend 3000. Docker Compose is unavailable (`docker compose` is not installed). Workers were started as local processes. Paper mode stayed active. Live trading, signer, and live broadcast stayed disabled.

Final paper snapshot after remediation, observed 2026-12-31 23:41 WAT:

| Field | Value |
|---|---|
| Mode | paper |
| `risk_config.paper_capital_usd` | 10000 |
| Process `MTIP_PAPER_CAPITAL_USD` | 1000, overridden by the database value |
| Starting capital | 10000 |
| Paper cash | 11068.86929401 |
| Paper equity | 11068.86936443 |
| Paper realized PnL | 1018.86931686 |
| Paper unrealized PnL | 0.00007042 |
| Available trading capital | 11043.86929401 |
| Reserved capital | 0 |
| Paper reconciliation | true |
| Live balances | unavailable |
| Daily net return | unavailable, `starting_of_day_equity_unavailable` |
| Open paper positions | 1 |
| Paper trades | 100 |
| Live PnL | `insufficient_sample` |
| Shadow PnL | unavailable, labelled shadow |
| Copy trading | disabled, mode intelligent, `live_execution=false` |
| Audit chain | ok, 937 events |
| Deployment readiness | false |

Paper realized PnL is a paper-book figure. It is not live profit and it is not evidence of strategy quality.

## Phase classification

### Phase 0 — Repository audit

| Requirement | Status | Evidence |
|---|---|---|
| Baseline audit documents | IMPLEMENTED AND VERIFIED | `docs/audits/PHASE_0_*.md` |
| Reuse the existing engines | IMPLEMENTED AND VERIFIED | Later phases extend `mcie`, `mae`, `rme`, `mle`, `hre`, `signer` |
| Paper default and live fail-closed | IMPLEMENTED AND VERIFIED | `backend/src/mtip/config.py`; `tests/test_config.py` |
| Original Phase 0 live measurements | NOT APPLICABLE, WITH REASON | Those measurements belong to the Phase 0 baseline |

### Phase 1 — Pump.fun intelligence

| Requirement | Status | Evidence |
|---|---|---|
| Launch listener, decoder, curve, trades, PumpSwap | IMPLEMENTED AND VERIFIED | `backend/src/mtip/pumpfun/`; `tests/test_pumpfun.py`; `tests/test_pumpfun_persist.py` |
| Runtime discovery | PARTIALLY IMPLEMENTED | `/api/v1/pumpfun/status` heartbeat was fresh; public RPC and HTTP fallbacks remain |
| Graduation migrate instruction sample | PARTIALLY IMPLEMENTED | `pumpfun/graduation.py` |
| Live Pump.fun execution | BLOCKED | Paper default; live flags false |

### Phase 2 — Specialist intelligence

| Requirement | Status | Evidence |
|---|---|---|
| 15 specialists, `authorizes_trade=false` | IMPLEMENTED AND VERIFIED | `GET /api/v1/intelligence/specialists` returned 15 specialists and `authorizes_trade=false`; `tests/test_phase2_specialists.py` |
| Social engagement feed | BLOCKED | No account-level social feed |
| Live Grok MAE | BLOCKED | `MTIP_XAI_API_KEY` unset; dashboard agents `degraded_no_xai_key` |

### Phase 3 — Copy trading

| Requirement | Status | Evidence |
|---|---|---|
| Qualification, modes, stale signals, follower sizing | IMPLEMENTED AND VERIFIED | `tests/test_phase3_copytrade.py`, including `test_follower_sizing_never_copies_source_size` |
| Runtime copy book | PARTIALLY IMPLEMENTED | Copy disabled; 100 discovered wallets at one runtime sample; 0 copy orders |
| Live copy execution | BLOCKED | Approved live copies become `blocked_live` |
| Long-lived `logsSubscribe` | NOT IMPLEMENTED | Worker polls persisted Pump.fun trades |

### Phase 4 — Adaptive profit

| Requirement | Status | Evidence |
|---|---|---|
| Profit bands are evaluations | IMPLEMENTED AND VERIFIED | `tests/test_phase4_profit.py::test_profit_bands_are_evaluations_not_forced_exits` |
| Net PnL requires executable quotes and costs | IMPLEMENTED AND VERIFIED | `test_net_pnl_requires_executable_quote_and_costs` |
| Live exits | BLOCKED | `live_execution=false` |
| Failed sell recovery on chain | PARTIALLY IMPLEMENTED | Paper recorded failed sells; live recovery was not exercised |

### Phase 5 — Momentum continuation

| Requirement | Status | Evidence |
|---|---|---|
| Interval honesty, pressure, exit capacity, 20-minute independence | IMPLEMENTED AND VERIFIED | `tests/test_phase5_momentum.py` |
| 15-second candles and USD Pump volume | BLOCKED | Source bars and native lamports |
| Live exits | BLOCKED | Engine returns `live_execution=false` |

### Phase 6 — Momentum and lifecycle prediction

| Requirement | Status | Evidence |
|---|---|---|
| Scores, lifecycle stages, fail-closed recommendations | IMPLEMENTED AND VERIFIED | `tests/test_phase6_predict.py` |
| Holder growth and live model influence | BLOCKED | Holder snapshots missing; `influence_live=false` |

### Phase 7 — Strategy tournament

| Requirement | Status | Evidence |
|---|---|---|
| Registry, versioning, promotion gates, LIVE blocked | IMPLEMENTED AND VERIFIED | `tests/test_phase7_tournament.py`; `GET /api/v1/tournament/status` `authorizes_trade=false` |
| Populated historical replay | BLOCKED | No production-quality historical set was validated as live performance |
| Live strategy activation | BLOCKED | `promotion_decision` keeps LIVE blocked |

### Phase 8 — Cross-chain intelligence

| Requirement | Status | Evidence |
|---|---|---|
| Chain identity, normalization, fail-closed readiness | IMPLEMENTED AND VERIFIED | `tests/test_phase8_multichain.py`; runtime `live_execution_authorized=false` |
| EVM wallet history and transfer logs | NOT IMPLEMENTED | `wallet_history_unsupported` |
| Per-chain production readiness | BLOCKED | See `CHAIN_READINESS_MATRIX.md` |

### Phase 9 — Daily performance and compounding

| Requirement | Status | Evidence |
|---|---|---|
| Deposits excluded from trading profit | IMPLEMENTED AND VERIFIED | `tests/test_phase9_capital.py`; runtime cashflow 50, `deposits_counted_as_profit=false` |
| Reservation overspend protection | IMPLEMENTED AND VERIFIED | Concurrent 600+600 requests: one 200, one 409; oversize 2000 returned 409 |
| Paper cash reconciliation | IMPLEMENTED AND VERIFIED | After remediation, paper cash matched reconstructed cash |
| Daily return after a capital-basis change | PARTIALLY IMPLEMENTED | Stale start-of-day equity 1050 produced 9.54178030; the engine now returns unavailable instead |
| Live wallet reconciliation | BLOCKED | Live fills unavailable |

### Phase 10 — Security, risk, and execution

| Requirement | Status | Evidence |
|---|---|---|
| Signer intent allowlist and consume-once | IMPLEMENTED AND VERIFIED | `tests/test_phase10_security.py`; `tests/test_audit_signer_runtime.py` |
| Emergency stop and reset | IMPLEMENTED AND VERIFIED | Runtime emergency set `emergency_suspension` and `new_entries_allowed=false`, then reset to paper |
| Kafka authentication | NOT IMPLEMENTED | Compose and client remain PLAINTEXT |
| Session token only in HttpOnly cookies | PARTIALLY IMPLEMENTED | Access token remains in `sessionStorage` |
| MFA login cookie bridge | IMPLEMENTED AND VERIFIED | Added `/api/session/mfa`; MFA was not enrolled during the final browser pass |

### Phase 11 — Frontend and control center

| Requirement | Status | Evidence |
|---|---|---|
| Control-center routes and backend reads | IMPLEMENTED AND VERIFIED | Browser pass on overview, Pump.fun, copy, positions, profit, strategies, multichain, portfolio, alerts, health, risk |
| Overview figures match backend | IMPLEMENTED AND VERIFIED | After fixes, overview equity, reserve, realized PnL, and live PnL matched the capital and dashboard APIs at the screenshot time |
| Weekly and monthly performance | NOT IMPLEMENTED | Backend fields remain null |
| Accessibility scanner | NOT IMPLEMENTED | No automated a11y tool was run |

## Remediation in this phase

- `backend/src/mtip/rme/persist.py`: null database paper capital falls back to `MTIP_PAPER_CAPITAL_USD`.
- `backend/src/mtip/capital/engine.py`: accounting uses the same paper-capital source as RME; deposits no longer become unrealized PnL; capital status reports live reserved capital; a start-of-day baseline below the current capital basis is not reported as daily return.
- `backend/src/mtip/hre/paper.py`: paper cash includes non-trading cashflows.
- `backend/src/mtip/rme/exposure.py` and `persist.py`: paper drawdown uses paper-account equity and a separate high-water series.
- `backend/src/mtip/api/routes/hre.py`: empty paper text no longer claims capital is unconfigured when it is configured.
- `frontend/src/app/api/session/mfa/route.ts` and `LoginForm.tsx`: MFA completion sets an HttpOnly terminal cookie.
- `frontend/src/app/page.tsx`, `portfolio/page.tsx`, `risk/page.tsx`: money and drawdown formatting.
- Tests: MFA replay wait, Compose skip, paper-capital fallback, reservation restore.

## Final decision

MTIP is not ready for authorized live operation. Paper and shadow books are usable for continued paper observation. Live execution, multi-chain production readiness, and several security residuals remain open. See `PRODUCTION_READINESS_MATRIX.md`.
