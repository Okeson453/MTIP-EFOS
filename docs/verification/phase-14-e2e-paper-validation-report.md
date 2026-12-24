# MTIP Phase 14 end-to-end and paper-trading validation report

Validation date: 2026-12-24  
Specs: `docs/specs/mtip-master-build-prompt.txt` Sections 8, 9, 10, and 11  
Baseline: Phase 13 dashboard integration on `main`  
Hard gate: Phase 15 live autonomous deployment was not started.

This report maps live Compose evidence, automated tests, and browser journeys to the Section 11 acceptance criteria. Paper and local results are separated from items that still require live keys, live capital, and owner activation in Phase 15.

Live snapshot after Phase 14 validation, captured 2026-12-24 20:12 UTC. Counts move because ingestion is continuous.

| Surface | Observed |
|---|---|
| System phase / version | 14 / 0.14.0 |
| Trading mode | paper, live trading disabled |
| Tokens / pairs / launches | 10878 / 492 / 5112 |
| Wallets / clusters / relationships | 7110 / 44 / 1542 |
| MCIE verdicts | 682 reject, 2 quarantine, 0 pass |
| MAE runtime | `degraded_no_xai_key`, six-agent handoff intact |
| HRE coverage | sufficient, `synthetic_candles=false`, 19870 priced rows |
| Paper capital | 10000 USD, `owner_configured_paper_capital` |
| Paper realized PnL | -3.28461857, labelled paper, never live profit |
| Live orders / live positions | 0 / 0 |
| MLE broadcast | blocked: `paper_mode_does_not_broadcast`, `live_trading_disabled`, `isolated_signer_disabled`, `isolated_signer_not_ready` |
| AAL health | ok, no stale required workers |
| Audit chain | intact, 1936 / 1936 events |
| Alembic head | `0012_phase12_aal` |

## 1. Section 11 acceptance criteria

| # | Criterion | Paper / local result | Phase 15 remainder |
|---|---|---|---|
| 1 | Successful discovery of real tokens and trading pairs | Verified. Live `/api/v1/tokens`, `/pairs`, and `/mcie/launches` return ingested records. Scanner → token detail works in the browser. | None for discovery. |
| 2 | Reliable blockchain data ingestion | Verified in local Compose. Ingestion integrity is live; missing provider values stay unverified. | Broader multi-RPC production soak remains operational work. |
| 3 | Real token security verification | Verified fail-closed. Current live set has 0 PASS. PASS still requires persisted security checks. | A live PASS token is not required to prove fail-closed screening. |
| 4 | Historical wallet performance reconstruction | Verified. HTIS status reports reconstructed wallets and performance rows from persisted history. | Longer history windows can continue to accumulate. |
| 5 | Profitable-wallet identification using defensible metrics | Verified fail-closed. Smart-money rows require complete realized reconstruction. Unrealized-only wallets do not qualify. | More complete wallet histories may qualify additional wallets later. |
| 6 | Wallet relationship and cluster detection | Verified. WIE graph and clusters are live; `identity_attribution=false`. | None for local detection. |
| 7 | Quantitative opportunity scoring | Verified fail-closed. Blocked opportunities keep a null score. Regime classification is live. | Scored opportunities require MCIE PASS plus verified market inputs. |
| 8 | Successful six-agent handoffs | Verified. Scout → Filter → Analyst → Risk → Executor → Logger. With `XAI_API_KEY` unset, runtime is `degraded_no_xai_key` and decisions stay deterministic fallback. | Live Grok handoff requires a configured xAI key. |
| 9 | Independent risk authorization | Verified. RME checks stay deterministic and independent of agents. Exposure PnL stays unavailable. | Live capital authorization is Phase 15. |
| 10 | Realistic historical backtesting | Verified. Coverage is sufficient, synthetic candles are false, and 14 persisted backtests remain labelled simulated. | None for local replay. |
| 11 | Functional paper trading | Verified. Isolated paper validation filled open, merge, and close from later persisted bars with fees, slippage, and delay. Stop-loss and trailing-stop triggered. Paper realized PnL is available and labelled paper. | None for Mode 1. |
| 12 | Real transaction signing and broadcasting | Not executed. Paper mode keeps broadcast blocked and the isolated signer disabled / not ready. | Requires owner live activation, `MTIP_LIVE_TRADING_ENABLED`, and a ready isolated signer. |
| 13 | Verified on-chain execution | Not executed. No live orders or receipts exist. Paper fills are never presented as on-chain trades. | Requires a confirmed live fill and receipt. |
| 14 | Automated position management | Verified for paper. Paper stop and trailing exits close paper positions from observed prices. Live position management has no live book to manage. | Live automated exits require live positions. |
| 15 | Correct PnL accounting | Verified for paper and fail-closed live books. TAE keeps live, paper, shadow, and simulated books separate. Live realized PnL stays unavailable. | Live PnL requires verified live fills and capital. |
| 16 | Multi-chain adapter functionality | Verified for local adapters. 12 chains are registered; unsupported execution stays explicit. Live quote preview remains `broadcast=false`. | Live multi-chain broadcasts remain Phase 15. |
| 17 | Persistent state across restarts | Verified. `tests/test_restart_persistence.py` restarted API and workers; token/pair/wallet counts, paper trades, audit chain, and heartbeats survived. | None for local persistence. |
| 18 | Functional emergency suspension | Verified. Emergency mode blocks new paper entries, preserves records, raises an owner alert, and can be reset to paper. Browser journey confirmed the same path. | Live flatten broadcasts remain gated. |
| 19 | Complete audit history | Verified. Owner unlock of Audit Logs shows an intact SHA-256 chain. | None for local audit. |
| 20 | Operational 24/7 monitoring | Verified locally. Worker heartbeats recovered after restart; AAL health is ok. | Production overnight soak with live keys is Phase 15. |

## 2. End-to-end pipeline evidence

`backend/tests/test_e2e_phase14.py` exercises the live database through the ASGI app:

- Discovery and MCIE scanner / security reads
- HTIS wallets, rankings, and smart-money fail-closed qualification
- WIE graph and clusters without identity attribution
- MSE opportunities and regime
- MAE six-agent status and deterministic fallback when Grok is unset
- RME exposure with `pnl_available=false`
- HRE coverage, paper, and shadow labels
- MLE quote preview with broadcast blocked
- TAE live / paper / shadow / simulated book separation
- AAL alerts and SHA-256 audit verification
- Redis idempotency: first acquire succeeds, duplicate acquire fails
- Replay / blocked execute paths never create live orders
- Emergency suspension blocks paper entries, preserves audit integrity, and restores paper mode
- AAL WebSocket `/api/v1/aal/ws` pushes an `aal.snapshot`

## 3. Paper-trading validation evidence

Owner-authenticated `POST /api/v1/hre/paper/validation` ran against persisted observations only.

Verified:

- Paper capital is explicit and isolated from the live book
- Open fill used a later Dexscreener observation, 30 bps-class fees, observed slippage, and execution delay
- A second buy merged into the paper position
- Close fills used later observed bars and respected the 2% liquidity cap, including partial exits
- Stop-loss and trailing-stop validation used real peak / retracement prices
- Paper account realized PnL is available and labelled paper
- TAE paper realized PnL is available; live realized PnL stays unavailable
- Live orders and live positions remained empty
- `broadcast_allowed=false` throughout paper mode

Paper fills, paper positions, and paper PnL are never labelled as live or on-chain.

## 4. Browser journeys

Playwright suite: `frontend/e2e/phase14.spec.mjs`  
Result: 8 passed.

Covered journeys:

- Overview and dashboard WebSocket state
- Scanner → token detail
- Paper Trading labels and isolated paper PnL
- Autonomous Trading paper-mode broadcast block
- Risk Management emergency trigger and reset
- Portfolio / Performance Analytics book separation
- Alerts Center plus AAL WebSocket snapshot
- Audit Log unlock and SHA-256 chain verification
- System Configuration masked secrets and paper mode

Screenshots:

- `/opt/cursor/artifacts/phase14_paper_trading.png`
- `/opt/cursor/artifacts/phase14_risk_emergency.png`
- `/opt/cursor/artifacts/phase14_performance_analytics.png`
- `/opt/cursor/artifacts/phase14_audit_log.png`

## 5. QA gate

| Check | Result |
|---|---|
| `ruff check src tests` | passed |
| `ruff format --check src tests` | passed |
| `mypy src` | passed |
| `pytest -q` | 170 passed, 2 skipped live-provider tests |
| `npm run lint` | passed |
| `npm run typecheck` | passed |
| `npm run test` | 13 passed |
| `npm run test:e2e` | 8 passed |
| `npm run build` | passed |
| `docker compose config` | passed |
| Alembic current / heads | `0012_phase12_aal` |
| Container restart persistence | passed |
| Live Compose health | all services healthy, `/ready` ready |

`alembic check` still reports pre-existing Timescale hypertable index drift that is outside Phase 14 schema work. No Phase 14 migration was required. The PaperTrade model now matches the existing `pending|filled|failed` constraint.

## 6. Defects fixed during validation

- Paper stop-loss and trailing-stop now queue paper exits from observed prices
- Paper exits respect the observed liquidity cap and can close in partial fills
- `open_paper_positions()` includes `closing` positions so emergency flatten can finish
- Paper validation fills only from later bars with sufficient observed liquidity
- Close fills occur after the latest paper buy so paper lot matching and realized PnL stay consistent

## 7. Phase 15 boundary

Phase 14 proves the local pipeline and Mode 1 paper trading. The following remain Phase 15 and were not claimed complete:

- Live owner activation
- Isolated signer enablement and live key configuration
- Real transaction signing and broadcasting
- Verified on-chain execution and receipts
- Live realized PnL from confirmed live fills
- Live Grok decisions with `XAI_API_KEY` configured
