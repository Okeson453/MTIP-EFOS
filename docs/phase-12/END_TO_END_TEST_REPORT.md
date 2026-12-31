# Phase 12 end-to-end test report

Date: 2026-12-31  
Environment: local API, frontend, Postgres, Redis, Redpanda, and local worker processes.  
No live transaction was submitted.

## Automated results

| Suite | Result |
|---|---|
| Backend `ruff check`, `ruff format --check`, `mypy src` | Passed |
| Backend `pytest -q` after remediation | 343 passed, 4 skipped, 0 failed |
| Skipped backend tests | Compose restart persistence; concurrent reservation test skipped while an open paper position made correlation unverified; two additional integration skips already present in the suite |
| Frontend lint, typecheck, unit tests, production build | Passed, 15 frontend unit tests |
| Earlier full suite before remediation | 339 passed, 4 skipped, 2 failed: MFA TOTP replay and Compose restart |

The concurrent reservation unit path was also exercised over HTTP. Two simultaneous `POST /api/v1/capital/reservations` requests for 600 each produced one success and one `409 insufficient_unreserved_capital`. Replaying the successful idempotency key returned the same reservation. A 2000 request was rejected. Reservations were released afterward.

## Pipeline stages

| Stage | Result | Evidence |
|---|---|---|
| Market ingestion | Observed | Ingestion heartbeat fresh; `/api/v1/ingestion/status` 200 |
| Pump.fun discovery | Observed | Pump.fun worker heartbeat fresh; browser `/market/pumpfun` showed persisted tokens |
| Token validation | Partial | MCIE scanner persisted checks; PASS without checks failed the e2e test until diagnostic fixtures were removed |
| Wallet, whale, smart-money | Partial | HTIS and WIE heartbeats fresh; social feed remains absent |
| Adversarial and ranking | Partial | Engines and APIs respond; missing evidence stays fail-closed |
| Momentum and lifecycle | Implemented, not live-proven | Status APIs 200; live influence remains false |
| Strategy selection | Partial | 7 enabled strategies, all `insufficient_sample` |
| RME authorization | Observed fail-closed | A paper buy was rejected with `correlated_exposure_unverified` while a paper position was open |
| Capital reservation | Verified | Concurrent reservation test above |
| Transaction construction and signer | Blocked | Signer disabled; execute returned `paper_mode_does_not_broadcast`, `live_trading_disabled`, `isolated_signer_disabled`, `isolated_signer_not_ready` |
| Submission and confirmation | Blocked | No live broadcast |
| Position management | Observed paper only | Paper positions opened and closed on the paper book |
| Partial and full exits | Partial | Paper profit states included `PARTIAL_EXIT` and `EMERGENCY_REVIEW`; executable exit quotes were unavailable |
| Reconciliation | Paper only | Final paper reconciliation true; live balances unavailable |
| Realized net PnL | Paper only | Final paper realized PnL 1018.86931686; live PnL `insufficient_sample` |
| Capital release and compounding | Partial | Paper releases recorded; compounding did not treat deposits as profit |
| Audit persistence | Verified | `GET /api/v1/aal/audit/verify` ok |

## Copy trading

Direct, Intelligent, and Consensus rules are covered by `tests/test_phase3_copytrade.py`. Runtime copy trading stayed disabled. Follower sizing tests assert `copies_source_size` is false. Live copy execution was not run. Source versus follower closed PnL was not observed because no copy order completed.

## Adaptive profit

Unit tests cover +5/+10/+15 evaluation, continuation, trailing protection, executable-quote net PnL, and exits that are not tied to 20 minutes. Runtime paper positions showed profit states, including emergency review when quotes were unavailable. Holds beyond 20 minutes and live adverse-condition exits were not production-verified. Thresholds remain decision points in the engine tests; they were not converted into automatic sells.

## Strategy tournament

Registry, shadow labels, and LIVE promotion block are present. Backtest and shadow results remain labelled separately from live PnL. No live strategy activation was authorized.

## Isolation

| Check | Result |
|---|---|
| Paper label | `result_label=paper`, `live_realized_pnl=false` |
| Shadow label | `result_label=shadow`, `live_realized_pnl=false`, simulated PnL unavailable |
| TAE live book | `live_realized_pnl=false` |
| Live activation | `POST /api/v1/rme/mode/live` returned 409 because MFA is not enrolled |
| Execute | 409, broadcast false |

## Browser verification

Desktop 1440, tablet 768, and mobile 390 routes loaded. Evidence:

- `docs/phase-12/evidence/t13-overview-desktop.png`
- `docs/phase-12/evidence/t13-overview-mobile.png`
- `docs/phase-12/evidence/t13-portfolio-desktop.png`
- `docs/phase-12/evidence/t13-risk-desktop.png`
- `docs/phase-12/evidence/t12-positions-desktop.png`
- `docs/phase-12/evidence/t12-health-desktop.png`

The later browser pass matched the then-current backend equity, reserve, paper positions, and live PnL state. The paper book continued to change while workers ran, so screenshot figures are a point-in-time match, not a frozen ledger. Remaining display limits are listed in `KNOWN_LIMITATIONS.md`.

## What this report does not prove

Mock and paper tests do not prove live execution. Paper fills do not prove profitability. No chain was authorized for live trading.
