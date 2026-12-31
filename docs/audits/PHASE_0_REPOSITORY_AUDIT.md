# Phase 0 — Repository audit

Date: 2026-12-31  
Repository: [Okeson453/MTIP-EFOS](https://github.com/Okeson453/MTIP-EFOS)  
Baseline: `main` at `c430c1704741250456fa525be33fa9248a66bb08`  
Commit: `Fix EOIU Phase 6–10 re-verification defects and missing gates (#17)`  
Alembic head: `0026_eoiu_phase10_checker`  
Constraint: this phase inspects and documents. It does not implement Pump.fun trading, copy trading, or later-phase engines. Paper mode remains the default. Live signing and broadcast stay fail-closed.

This audit inspected source, migrations, workers, APIs, Compose files, tests, and live public provider endpoints. README text and earlier reports were used only as pointers. A capability is recorded as present only when implementation files show it.

Companion reports:

- [Capability matrix](PHASE_0_CAPABILITY_MATRIX.md)
- [Security report](PHASE_0_SECURITY_REPORT.md)
- [Performance report](PHASE_0_PERFORMANCE_REPORT.md)
- [Implementation plan](PHASE_0_IMPLEMENTATION_PLAN.md)

## 1. Repository structure

MTIP is a modular monolith.

| Surface | Location | Observed implementation |
|---|---|---|
| API | `backend/src/mtip/main.py`, `backend/src/mtip/api/` | FastAPI, 167 HTTP/WebSocket route handlers |
| Engines | `backend/src/mtip/{mcie,htis,wie,mse,mae,rme,hre,mle,tae,aal}/` | Ten registered subsystems in `core/subsystems.py` |
| Intelligence extensions | `backend/src/mtip/intel/` | Deterministic specialists, no dedicated worker |
| Workers | `backend/src/mtip/workers/` | 13 processes: ingestion, mcie, htis, wie, mse, mae, rme, hre, mle, tae, aal, deployment, signer |
| Chain adapters | `backend/src/mtip/chains/` | Solana, 7 EVM, 4 reachability-only |
| Providers | `backend/src/mtip/providers/` | HTTP, RPC, market, security |
| Isolated signer | `backend/src/mtip/signer/` | Separate FastAPI process |
| Schema | `backend/src/mtip/db/models/`, `backend/alembic/versions/` | 101 ORM tables, revisions `0001`–`0026` |
| Terminal | `frontend/src/app/` | Next.js 15 operator UI |
| Runtime | `docker-compose.yml`, `docker-compose.prod.yml` | TimescaleDB, Redis, Redpanda, API, workers, frontend |
| Tests | `backend/tests/` (52 files), `frontend/tests/` | pytest, Node unit tests, Playwright present but not in default CI |
| Docs | `docs/` | Architecture, agents, trading, API, audits, verification |

Default runtime from `.env.example`: `MTIP_TRADING_MODE=paper`, `MTIP_LIVE_TRADING_ENABLED=false`, `MTIP_SIGNER_ENABLED=false`.

This audit environment had no Docker daemon, no running Compose stack, and no `.env`. Public RPC and market endpoints were probed from this host. Application-internal latency was not measured here.

## 2. Six MAE agents

There are no `ScoutAgent` / `FilterAgent` classes. The six names are a handoff tuple executed inside `MaeOrchestrator` (`backend/src/mtip/mae/orchestrator.py`).

```93:100:backend/src/mtip/core/subsystems.py
AGENT_HANDOFF: tuple[str, ...] = (
    "scout",
    "filter",
    "analyst",
    "risk",
    "executor",
    "logger",
)
```

Shared machinery:

| Concern | Implementation |
|---|---|
| Loop | `MaeOrchestrator.run_cycle` → `analyze_token` |
| LLM path | `GrokClient.complete_agent` when `grok_configured` |
| Fallback | `fallback_decision` labelled `deterministic_fallback` |
| Gates | `apply_machine_gates` in `mae/fallback.py` |
| Checker | `challenge_handoff` in `mae/decision_checker.py` after Logger |
| Persistence | `agent_executions`, `agent_decisions`, `agent_heartbeats`, `grok_intelligence_cache`, `trade_proposals`, `decision_checker_reviews` |
| Worker | `workers/mae.py`, interval 60s, Kafka topics `mtip.mse` and `mtip.mcie` |
| API | `api/routes/mae.py` |
| UI | `/agents`, `/agents/[agentId]`, `/agents/decisions/[decisionId]` |

Agents do not subscribe to events. Communication is in-process `history` / `previous`. Worker consumes Kafka and runs the orchestrator. Publishes `mae.cycle.completed`, `mae.agent.decided`, `mae.proposal.created` / `mae.proposal.suspended`, `mae.handoff.completed`.

Permissions are labels asserted by `_assert_permissions`. Forbidden: `sign_transaction`, `hold_private_key`, `bypass_mcie`, `bypass_risk`.

Grok retries: `xai_max_retries=3` on HTTP 408/409/429/5xx. Timeout: 30s. No per-agent wall-clock timeout. Failed MAE executions are not written (`finish_execution` records success only). Logger does not write the SHA-256 audit chain; the orchestrator does.

Live Grok is **BLOCKED** in this environment: `MTIP_XAI_API_KEY` unset, `runtime_status()` returns `degraded_no_xai_key`. Fallback monitoring exists. Proposal creation requires `grok_available`, so new MAE proposals stay suspended without the key (`orchestrator.py` lines 223–229).

### Scout

- Location: name `"scout"` in the orchestrator loop; `ScoutOutput`; `AGENT_PROMPTS["scout"]`; fallback branch `agent == "scout"`.
- Responsibility: first hop. Fallback marks `discovered` if `token_id` and `mcie_verdict` exist, else `skip`. Does not query markets. Does not read `LaunchHuntCandidate`.
- Output: `discovered|watch|skip`. Fallback never emits `watch`.
- Classifier model when Grok is configured: `grok-3-mini`.
- Tests: `test_mae.py::test_handoff_order_and_permissions`, fallback loop.
- Gaps: no launch/whale/narrative inputs; no scout-specific timeout or failed-run record.

### Filter

- Location: `"filter"`; `FilterOutput`; fallback copies MCIE verdict.
- Responsibility: `pass|reject|quarantine`. Gates refuse Filter `pass` unless MCIE passed. Missing adversarial assessment (`adversarial_high_risk is not False`) quarantines.
- Tests: schema reject, MCIE gate, `test_eoiu_phase10.py::test_filter_gate_quarantines_adversarial_high_risk`.
- Gaps: LLM path untested; gated payload not re-validated against `FilterOutput`.

### Analyst

- Location: `"analyst"`; `AnalystOutput` adds `score`.
- Responsibility: interpret MSE opportunity. Fallback uses `opportunity_score` only when Filter passed and status is `scored`. Gates re-band the decision: `<0.60 reject`, `<0.75 watchlist`, `<0.85 trade_candidate`, else `high_conviction`.
- Tests: `test_analyst_bands`.
- Gaps: Analyst LLM decision is overwritten by deterministic banding.

### Risk

- Location: `"risk"`; `RiskOutput` adds `recommendation`.
- Responsibility: advisory `approve|reject|suspend`. Fallback always `suspend` without Grok. Gates downgrade; they do not force approve. Does not call RME. RME later consumes `mae.proposal.created`.
- Tests: fallback asserts `risk.decision == "suspend"`.
- Gaps: no unit test of a Grok `approve` surviving gates; `recommendation` unused by proposal creation.

### Executor

- Location: `"executor"`; `ExecutorOutput` adds `side`, `size_usd`.
- Responsibility: structured proposal only. Never signs. Fallback always `suspend`. When Grok is available and Risk approved, gates force `propose`, default `side="buy"`, and `size_usd=None`.
- Proposal write is orchestrator-side: Grok available, not emergency, executor `propose`, filter `pass`, risk `approve`, checker `allow`. `MaeStore.create_proposal` stores buy, null size, `pending_risk`.
- Tests: `test_executor_cannot_propose_without_risk_approval`.
- Gaps: no sizing; sell is not produced by gates.

### Logger

- Location: `"logger"`; `LoggerOutput` adds `classification`, `summary`.
- Responsibility: record the handoff. Fallback classification is `rejection` or `suspension` only. Permission `write_audit` is declared; Logger does not call `record_audit_event`.
- Reassess skip keys off a succeeded logger execution with the same `input_hash` within 600s.
- Gaps: fallback classifications incomplete; no independent audit narrative.

### Decision Checker

Deterministic `challenge_handoff`. Never signs or authorizes. Proposal requires `allow`. Checks MCIE, adversarial, scored opportunity, selected families, trade eligibility, risk approval, consensus auto-trade, and predictive live influence. Persistence stores `allow` and `reasons`; return fields `decision` and `authorized` are not stored. No audit-chain write for checker rows.

## 3. Specialist intelligence

All ten `intel/` modules are deterministic services. None import `GrokClient`.

| Specialist | File | Runner | Status |
|---|---|---|---|
| LaunchHunter | `intel/launch_hunter.py` | MCIE cycle | NEEDS UPGRADE |
| SmartMoneyMapper | `intel/smart_money.py` | HTIS + WIE | NEEDS UPGRADE |
| WhaleTracker | `intel/whale_tracker.py` | MCIE | NEEDS UPGRADE |
| NarrativeHunter | `intel/narrative.py` | MCIE | NEEDS UPGRADE |
| SocialAuthenticity | `intel/social.py` | ingestion + narrative | NEEDS UPGRADE |
| Predictive / EarlyMomentum / TokenLifecycle / WalletReliability | `intel/predictive.py` | MSE + HTIS | NEEDS UPGRADE |
| CrossChainIntel / OpportunityRanker | `intel/cross_chain.py` | MCIE + MSE | NEEDS UPGRADE |
| AdversarialDetector | `intel/adversarial.py` | MCIE | EXISTS with remaining gaps |
| Consensus | `intel/consensus.py` | SmartMoneyMapper | EXISTS, investigate-only |
| Independence | `intel/independence.py` | SmartMoneyMapper | NEEDS UPGRADE |
| MEVGuardian | used by MLE | MLE cycle | NEEDS UPGRADE |
| ExitOptimizer | `rme/exit_optimizer.py` | paper path | NEEDS UPGRADE |
| StrategyTournament | `mse/tournament.py` | MSE | NEEDS UPGRADE |
| CapitalEfficiency | `rme/capital.py` | RME | NEEDS UPGRADE |

LaunchHunter ranks persisted `TokenLaunch` rows. It is not a live hunter and is not fed into Scout facts. NarrativeHunter uses a small keyword map. Social engagement stays unavailable. Predictive `influence_live` is always false. Consensus of 3+ independent qualified buyers sets `action: investigate` and never auto-trades.

## 4. Existing MTIP modules

| Module | Entry | Worker | Actual responsibility | Status |
|---|---|---|---|---|
| MCIE | `McieEngine.run_cycle` | mcie | Discovery, launch monitoring, fail-closed security, intel fan-in | NEEDS UPGRADE |
| HTIS | `HtisEngine.run_cycle` | htis | Solana reconstruction, realized rankings, smart-money labels | NEEDS UPGRADE |
| WIE | `WieEngine.run_cycle` | wie | Clusters, funding paths, graphs, identity attribution false | NEEDS UPGRADE |
| MSE | `MseEngine.run_cycle` | mse | Seven strategy definitions, regime, fail-closed scores, tournament | NEEDS UPGRADE |
| MAE | `MaeOrchestrator.run_cycle` | mae | Six-agent handoff plus checker | NEEDS UPGRADE |
| RME | `RmeEngine.run_cycle` | rme | Limits, reservations, stops, emergency, authorizations | NEEDS UPGRADE |
| HRE | `HreEngine.run_cycle` | hre | Replay, backtest, paper, shadow | NEEDS UPGRADE |
| MLE | `MleEngine.run_cycle` | mle | Quotes, simulation, gated sign/broadcast/confirm | NEEDS UPGRADE |
| TAE | `TaeEngine.run_cycle` | tae | Separate live/paper/shadow/simulated books | NEEDS UPGRADE |
| AAL | `AalEngine.run_cycle` | aal | Alerts, audit verify, monitoring, optional Telegram | EXISTS; Telegram unconfigured |
| intel | library `run_cycle`s | none | Deterministic specialists | NEEDS UPGRADE |
| deployment | `collect_readiness` | deployment | Live ceremony, DLQ, reconciliation | EXISTS; live activation gated |
| signer | `SignerEngine.sign` | signer | Isolated keys and signing | EXISTS in code; disabled by default |
| ingestion | `IngestionPipeline.run_cycle` | ingestion | Poll adapters and persist | NEEDS UPGRADE |
| providers | HTTP/RPC clients | used by workers | Cache, circuit, rate limit | NEEDS UPGRADE |
| dashboard | `collect_dashboard_snapshot` | API/WS | Terminal snapshot | EXISTS |

`core/subsystems.py` marks the ten engines `active`. That registry status is not evidence of live broadcast or complete Pump.fun trading.

Additional discovered components: `intel`, `deployment`, `signer`, `ingestion`, `providers`, `validation` (paper-only helper), `dashboard`, isolated Grok client.

## 5. API and frontend

Default HTTP policy is deny unless the path is public (`api/auth_policy.py`, `api/middleware.py`). Public: `/health`, `/ready`, `/metrics`, login, refresh, MFA verify. Auth is Bearer JWT with live `auth_sessions.jti`, or `X-API-Key`. WebSockets `/api/v1/dashboard/ws` and `/api/v1/aal/ws` authenticate before accept (`api/ws_auth.py`).

Route groups (handler counts from decorators):

| Group | Handlers |
|---|---|
| health | 3 |
| auth | 8 |
| system | 3 |
| chains | 1 |
| market | 6 |
| ingestion | 4 |
| intelligence | 10 |
| mcie | 8 |
| htis | 14 |
| wie | 8 |
| mse | 13 |
| mae | 10 |
| rme | 16 |
| hre | 10 |
| mle | 11 |
| tae | 7 |
| aal | 11 |
| ledger | 8 |
| dashboard | 2 |
| deployment | 9 |
| security | 5 |
| **Total** | **167** |

There is no copy-trading API and no Pump.fun lifecycle API beyond launches, MCIE, and intelligence listings.

Frontend nav covers overview, alerts, scanner, directory, launches, whales, narratives, predictive, adversarial, MCIE security, pairs, wallets, opportunities, agents, strategies, backtesting, paper trading, execution, portfolio, risk, chains, health, audit, settings. There is no copy-trading screen, no profit-capture ladder screen, and no PumpSwap migration screen. Controls that exist call backend APIs. Dashboard metrics are not fabricated in the honesty copy; live PnL stays unavailable when fill evidence is missing.

## 6. Trading infrastructure

Live probes from this host on 2026-12-31 21:25 WAT:

| Endpoint | Result |
|---|---|
| Solana `getHealth` public mainnet | HTTP 200 |
| Solana publicnode `getHealth` | HTTP 200 |
| Pump.fun `GET /coins/currently-live` | HTTP 200, list payload with `mint`, `bonding_curve`, `complete` |
| Pump.fun `GET /coins?sort=created_timestamp` (`PumpFunClient.newest`) | HTTP 404 `Cannot GET /coins?...` |
| Pump.fun `GET /coins/search-unrestricted` (`PumpFunClient.search` / `coin`) | HTTP 404 |
| Pump.fun `GET /coins/{mint}` | HTTP 404 |
| DEX Screener token lookup | HTTP 200 |
| DEX Screener latest profiles | mixed 200 and 429 |
| Jupiter `/swap/v1/quote` SOL→USDC | HTTP 200 with `outAmount` |
| Jupiter `/tokens/v2/recent` | mixed 200 and 429 |
| Raydium pool list | HTTP 200 |
| RugCheck USDC report | HTTP 200 |

`PumpFunClient.currently_live` is the only Pump.fun method that succeeded in this probe. Ingestion still calls `newest`. MCIE calls `pumpfun.coin(mint)`, which uses the 404 search path and then returns `None`. Bonding-curve LP screening therefore loses Pump metadata unless another source supplies it.

| Integration | Code | Runtime evidence | Status |
|---|---|---|---|
| Solana JSON-RPC | `JsonRpcClient`, `SolanaAdapter` | Public endpoints answered | EXISTS |
| Solana websocket | `observe_slot_ws` slotSubscribe only | Not used as ingest | NEEDS UPGRADE |
| Pump.fun HTTP | `PumpFunClient` | Live list works; newest/search/coin 404 | NEEDS UPGRADE |
| Pump.fun program / curve trading | none | No instruction builder | MISSING |
| PumpSwap | no symbol in repo | No client or program ID | MISSING |
| Jupiter quotes/swaps | `JupiterClient`, `SolanaExecutionAdapter` | Quote succeeded; swap tx not exercised | EXISTS for quotes; live swap BLOCKED by gates |
| Helius | RPC URL helper only | Key unset | NEEDS UPGRADE |
| Birdeye | `BirdeyeClient` defined, never imported by workers | Dead client | MISSING as runtime integration |
| DEX Screener | ingestion + MCIE | Public HTTP 200 | EXISTS |
| Raydium / Bonk / Orca / Meteora | HTTP listing | Raydium 200 | EXISTS as discovery |
| Isolated signer | `signer/` | Disabled by default | BLOCKED until keys and live gates |
| Copy trading engine | none | Shadow follow only | MISSING |

Solana execution venue is Jupiter only (`mle/engine.py` `venue="jupiter"`). EVM execution builds local Uniswap V2/V3, Pancake, QuickSwap, and Trader Joe calldata. Sui, Aptos, TON, and Tron are reachability-only (`chains/capabilities.py`).

Wallet monitoring is periodic RPC polling: ingestion samples `MTIP_INGESTION_TX_LIMIT=4` pool signatures and `MTIP_INGESTION_WALLET_LIMIT=3` deployer balances. HTIS reconstructs from signatures. There is no `logsSubscribe` copy-trade trigger.

Live fill quantity comes from quote `out_amount` / `filled_token_qty`. TAE `_verified_fill_price` looks for `fill_price_usd` / `price_usd` / `executed_price_usd` on the order route or receipt. MLE stores size and token quantity, so live TAE realized PnL can remain unavailable after a confirmed fill. `_entry_price` can still derive `size_usd / quantity` for the position row.

## 7. Database and events

ORM defines **101** tables. `docs/database/DATABASE_SCHEMA.md` still names Alembic head `0013_phase15_deployment` and is stale relative to `0026`.

Authoritative inventory is `backend/src/mtip/db/models/*.py`. Hypertables: transactions, historical_balances, token_performance, strategy_signals, portfolio_balances, stop/trailing events, audit_events, market_regime_snapshots, opportunity_score_history, tae_snapshots, aal_events.

Gaps recorded from models:

- Duplicate/overlapping: `token_holders` vs `token_holder_snapshots`; opportunity score stored on reports, history, and rankings; `wallet_performance` vs `wallet_reliability_scores`; paper/shadow/live books plus TAE rollups.
- Missing indexes: `positions.token_id`, `orders.token_id` / `tx_hash`, `trade_proposals.status`, `transactions.to_wallet_id`.
- Missing constraints: one open position per `(token_id, mode, wallet_id)`; `token_holder_snapshots` unique observation; slug FKs on checkpoint/health tables.
- Inconsistent identifiers: UUID `chains.id` vs string `chain_slug` on several execution tables.
- `positions` has quantity and average entry, no PnL/fee columns. Live open path does not require `wallet_id` / `strategy_id` / `chain_id`.
- `wallet_performance.window` allows `30d`, `90d`, `lifetime` only. No 7-day window.
- `token_lifecycle_assessments` is unique per token, so stage history is not kept.
- No Pump.fun lifecycle table. No copy-trading tables.
- `transactions` lack first-class transfer, amount, and token columns; those live in `raw`.
- `outbox_events` exists; runtime does not insert outbox rows. Deployment only reads failed outbox rows.

Redis is a cache, lock, heartbeat, rate-limit, and DLQ mirror store. There is no Redis work queue. Kafka producer uses `acks=all` and idempotence. MAE and RME are the only Kafka consumers, with `enable_auto_commit=True` and `auto_offset_reset=latest`. Guarantees are at-least-once at best, with a downtime-loss risk from `latest`. Worker concurrency is one process per Compose service.

Alembic `0001` calls `Base.metadata.create_all` from **current** models, so a fresh database materializes later tables at revision 0001. Later revisions use `checkfirst` guards.

## 8. Risk, capital, paper, shadow

RME reservations use row locks, unique `proposal_id`, and a 300s TTL (`rme/reservations.py`). Sizing caps by `max_position_pct`, 2% liquidity, gas reserve, and strategy caps (`rme/capital.py`). Live entries require ledger-derived capital (`rme/checks.py`). Emergency sells skip MCIE, liquidity, daily loss, and integrity.

Paper trading reconstructs cash from fills. Shadow follows HTIS-qualified wallets without risking capital (`hre/shadow.py`). Neither path copies a source wallet's size into a live order.

ExitOptimizer partial-takes at **+20%**, selling 50% (`PARTIAL_TAKE_PCT`). Trailing activation default is **+15%**. There is no +5% / +10% / +15% adaptive profit ladder.

## 9. Tests and CI baseline

Latest `main` CI run [53031904238](https://github.com/Okeson453/MTIP-EFOS/actions/runs/53031904238) on `c430c17`, completed 2026-12-31 21:21 WAT:

- Backend: **261 passed, 5 skipped**, 1 warning, 147.60s
- Frontend unit: **15 passed, 0 failed**
- Ruff, mypy, Alembic single head, Compose config, markdown links, secret scan: success
- Backend pip-audit: no findings; blocking dependency findings 0
- Frontend npm audit: moderate `@isaacs/nonrecursive-glob-match` and `minimatch`, both with non-major fixes; blocking findings 0
- Live provider tests skipped unless `MTIP_LIVE_PROVIDER_TESTS=1`
- Playwright e2e is not part of default CI
- CI Timescale warned that retention policy jobs failed to launch: `out of background workers`

This audit did not re-run pytest locally because Docker, Postgres, Redis, and Redpanda were unavailable on this host.

## 10. Duplicate and stale documentation

- `docs/database/DATABASE_SCHEMA.md` still cites Alembic `0013`.
- `docs/audits/eoiu-capability-gap-matrix.md` is a pre-EOIU-implementation snapshot at `b1b6ad5` and still says Decision Checker is missing. Current source has `mae/decision_checker.py`.
- `docs/agents/AGENT_CATALOG.md` describes agent classes; source uses names inside one orchestrator.
- Frontend legacy `/tokens/[address]` and `/pairs/[address]` redirect into `/market/...`.

## 11. What to reuse, upgrade, add, or leave

Reuse: six-agent handoff, MCIE fail-closed screening, HTIS realized rankings, WIE graphs, RME reservations, isolated signer, paper/shadow books, Jupiter quote/swap path, DEX Screener ingest, AAL audit chain.

Upgrade: Pump.fun HTTP client against the current API, Helius beyond RPC alias, MAE fallback/gates, live fill accounting, event consumption guarantees, schema docs, specialist coverage.

Add: Pump.fun program listener and curve decoder, PumpSwap migration monitor, copy-trading engine, 5/10/15 adaptive profit capture, momentum continuation manager, capital recycle after confirmed close, copy-trading and Pump.fun dashboard sections.

Leave fail-closed: live broadcast, signer isolation, short strategies on spot venues, Telegram until credentials exist, Sui/Aptos/TON/Tron execution.

No application functionality was modified in this phase.
