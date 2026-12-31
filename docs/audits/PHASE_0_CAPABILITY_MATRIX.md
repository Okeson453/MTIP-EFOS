# Phase 0 — Capability matrix

Date: 2026-12-31  
Baseline: `main` at `c430c1704741250456fa525be33fa9248a66bb08`  
Rule: one status per capability. EXISTS requires implementation and tests. A name in docs or config is not enough.

Statuses:

- **EXISTS** — implementation and tests verified
- **NEEDS UPGRADE** — implementation exists and is incomplete
- **MISSING** — no implementation
- **BLOCKED** — requires an external dependency or authorization

## Existing engines

| Capability | Status | Current implementation | Paths | Functions / classes | Tests | Gaps | Required change | Dependencies | Priority |
|---|---|---|---|---|---|---|---|---|---|
| MCIE screening | NEEDS UPGRADE | Fail-closed Solana security reports | `mcie/` | `McieEngine.run_cycle`, `screen_token` | `test_mcie.py`, persist tests | Pump.fun `coin()` 404s; public RPC holder scans often unverified | Repair Pump metadata lookup; keep fail-closed | Pump.fun API, Solana RPC | P0 |
| HTIS reconstruction | NEEDS UPGRADE | Solana 90-day realized reconstruction | `htis/` | `HtisEngine`, `classify_wallet` | `test_htis.py` | No 7-day window; coverage limited by signature pages; EVM `wallet_history=false` | Add 7d/30d/90d windows for copy trading | RPC history | P1 |
| WIE clustering | NEEDS UPGRADE | Clusters, funding, graphs | `wie/` | `WieEngine` | `test_wie.py` | Independence is a later intel layer | Feed copy-trading independence | HTIS wallets | P1 |
| MSE scoring | NEEDS UPGRADE | Fail-closed scores, 7 strategy defs | `mse/` | `MseEngine`, `score_opportunity` | `test_mse.py`, phase 7/9 | Shorts blocked on spot; scores need verified evidence | Opportunity ranking for live selection | MCIE, market data | P1 |
| MAE six-agent handoff | NEEDS UPGRADE | One orchestrator, fallback, checker | `mae/` | `MaeOrchestrator.analyze_token` | `test_mae.py`, phase 10 | Live Grok unconfigured; fallback suspends proposals; Scout ignores LaunchHunter | Keep agents; feed Pump.fun facts; do not duplicate | xAI key for LLM path | P1 |
| Decision Checker | EXISTS | Deterministic challenge after Logger | `mae/decision_checker.py` | `challenge_handoff` | `test_eoiu_phase10.py` | `authorized`/`decision` not persisted; no audit-chain write | Persist full challenge record | MAE | P2 |
| RME authorization | NEEDS UPGRADE | Deterministic limits, reservations, emergency | `rme/` | `evaluate_pre_trade`, `reserve_proposal` | `test_rme.py` | Emergency sells skip most gates; live capital must be ledger | Keep independent RME; add copy/profit constraints | Capital ledger | P0 |
| HRE paper/shadow/replay | NEEDS UPGRADE | Paper fills, shadow follow, backtests | `hre/` | `run_shadow_cycle`, paper engine | `test_hre.py`, phase 14 | Shadow is not live copy; paper optimizer uses +20% partial | Non-blocking shadow vs live | Market bars | P1 |
| MLE execution | NEEDS UPGRADE | Jupiter Solana + EVM routers, gated broadcast | `mle/` | `MleEngine`, `evaluate_live_gate` | `test_mle.py` | Live fill price often unset; no Pump/PumpSwap builder | Persist verified fills; add Pump venues later | Signer, RPC, Jupiter | P0 |
| TAE PnL | NEEDS UPGRADE | Separate books, fail-closed live PnL | `tae/` | `TaeEngine`, `_verified_fill_price` | `test_tae.py` | Live realized PnL unavailable without fill price | Write verified live fill price/fees | MLE receipts | P0 |
| AAL monitoring | EXISTS | Alerts, audit verify, WS | `aal/` | `AalEngine` | `test_aal.py` | Telegram unconfigured | Keep | Optional Telegram tokens | P3 |
| Isolated signer | NEEDS UPGRADE | Fail-closed isolated signing | `signer/` | `validate_pre_sign`, `SignerEngine.sign` | `test_signer.py` | No instruction allowlist; EVM preparatory consume skip | Allowlist programs/routers | Live keys | P0 |

## Six MAE agents

| Capability | Status | Current implementation | Paths | Tests | Gaps | Priority |
|---|---|---|---|---|---|---|
| Scout | NEEDS UPGRADE | Fallback discovery from persisted MCIE facts | `mae/orchestrator.py`, `fallback.py`, `schemas.py` | handoff/fallback tests | No live hunter input; LLM BLOCKED without key | P1 |
| Filter | EXISTS | MCIE + adversarial fail-closed verdict | `mae/fallback.py` | filter gate tests | LLM path untested | P2 |
| Analyst | NEEDS UPGRADE | Bands MSE score | `analyst_band` | `test_analyst_bands` | Gate overwrites LLM decision | P2 |
| Risk (MAE) | NEEDS UPGRADE | Advisory only; fallback suspends | `fallback_decision` risk branch | fallback test | Does not call RME; cannot approve without Grok | P1 |
| Executor | NEEDS UPGRADE | Propose only; size always null | `apply_machine_gates` executor | executor gate test | No independent sizing; sells not gated in | P1 |
| Logger | NEEDS UPGRADE | Records handoff | `LoggerOutput` | fallback loop | Does not write audit chain | P2 |
| Live Grok six-agent calls | BLOCKED | Client exists | `integrations/grok/client.py` | unavailable-without-key tests | `MTIP_XAI_API_KEY` unset | P2 |

## Trading integrations

| Capability | Status | Current implementation | Paths | Tests | Gaps | Required change | Dependencies | Priority |
|---|---|---|---|---|---|---|---|---|
| Solana RPC | EXISTS | Multi-URL JSON-RPC failover | `chains/solana/adapter.py`, `providers/rpc.py` | live ping when enabled | Public rate limits; WS is slot-only | Optional paid RPC | Network | P1 |
| Pump.fun HTTP discovery | NEEDS UPGRADE | `currently_live` works; `newest`/`search`/`coin` 404 | `providers/market.py` `PumpFunClient` | live list test only | Newest ingest and MCIE coin lookup fail against current API | Repair endpoints; add retries | Pump.fun public API | P0 |
| Pump.fun program listener | MISSING | No program ID, decoder, or websocket launch feed | — | none | HTTP poll only | Implement launch/trade decoder | Solana RPC / indexer | P0 |
| Bonding curve monitor | NEEDS UPGRADE | MCIE reads `bonding_curve` if Pump metadata present | `mcie/engine.py` `_lp_check` | bonding-curve LP test | Metadata lookup 404; no curve-state pricing | On-chain curve account monitor | Working Pump metadata or RPC | P0 |
| Pump.fun graduation detector | NEEDS UPGRADE | Infers migration from `complete` or later DEX venue | `mcie/discovery.py` `migration_status` | discovery rules | No graduation event subscription | Persist graduation events | Curve monitor | P0 |
| PumpSwap | MISSING | No client, program, or route | repo search: no matches | none | Post-graduation venue unknown | Add PumpSwap pool/swap support | Pump.fun graduation | P0 |
| Jupiter | EXISTS | Quotes, prices, swap tx construction | `JupiterClient`, `mle/adapters/solana.py` | live quote optional; unit gates | Swap/broadcast not default-tested; lite API 429s observed | Keep as aggregator; add verified fills | Jupiter API | P1 |
| Helius | NEEDS UPGRADE | Optional RPC URL only | `config.solana_rpc_endpoints` | dashboard flag test | No DAS, webhooks, parsed swaps | Use only if key provided | `MTIP_HELIUS_API_KEY` | P2 |
| Birdeye | MISSING | Client class unused | `providers/market.py` `BirdeyeClient` | none | Never constructed | Wire or remove dead client | API key | P3 |
| DEX Screener | EXISTS | Profiles, pairs, social URLs | `DexScreenerClient` | live optional | HTTP poll; 429s observed | Backoff already in HTTP provider | Public API | P2 |
| Token discovery | EXISTS | Poll Jupiter, Pump live, Bonk, DEX, Raydium, Orca, Meteora | `ingestion/pipeline.py` | discovery helpers | Cap ~40 mints/cycle; Pump newest 404 | Repair Pump newest; raise coverage | Providers | P1 |
| Token security checks | EXISTS | Mint/freeze, holders, LP, RugCheck/GoPlus, sell quote | `mcie/inspect.py`, `screening.py` | `test_mcie.py` | Unverified stays quarantine | Keep fail-closed | RPC + security APIs | P0 |
| Market-data ingestion | EXISTS | Persist tokens/pairs/prices/pools | `ingestion/` | publisher tests | Poll interval 30s; no Birdeye | Checkpoint/recovery already present | RPC + feeds | P1 |
| Wallet tx monitoring | NEEDS UPGRADE | Periodic signature poll | ingestion, HTIS | HTIS tests | No realtime subscribe; not a copy trigger | Real-time monitor for copy trading | RPC/Helius | P0 |
| Tx construction | NEEDS UPGRADE | Jupiter swap tx; EVM router calldata | `mle/adapters/` | EVM calldata tests | No Pump/PumpSwap builder | Add venue builders after decode | Jupiter / programs | P1 |
| Tx signing | BLOCKED | Isolated signer implemented, disabled | `signer/` | signer tests | Keys unset; signer disabled | Owner authorization + keys | Live ceremony | P0 |
| Tx broadcasting | BLOCKED | Implemented, live gate closed | `mle/gates.py`, adapters | live-gate tests | Default paper + live flag false | Keep gated | Live flags, signer ready | P0 |
| Tx confirmation | NEEDS UPGRADE | Signature status / receipt poll | `SolanaExecutionAdapter.confirm` | limited | Fill qty from quote, not post-trade balances | Reconcile chain balances | RPC | P0 |
| Position tracking | NEEDS UPGRADE | `positions` open/close | `mle/persist.py`, paper | paper/MLE tests | Live rows can omit wallet/strategy/chain; no unique open position | Complete live position identity | Schema | P1 |
| PnL accounting | NEEDS UPGRADE | Paper/shadow exist; live fail-closed | `tae/`, `rme/exposure.py` | `test_tae.py` | Live fill price often missing | Persist verified fill price and fees | Confirmation | P0 |
| Capital reservation | EXISTS | Atomic 300s reservations, row locks | `rme/reservations.py` | reservation concurrency tests | Recycle after close is implicit | Explicit post-confirm recycle | Positions | P1 |
| Copy trading | MISSING | Shadow follow and wallet-follow backtests only | `hre/shadow.py`, `hre/backtest.py` | shadow tests | No live copy modes | New engine on existing HTIS/WIE/RME/MLE | Wallet monitor | P0 |

## Copy trading, profit, momentum, capital

| Capability | Status | Evidence | Priority |
|---|---|---|---|
| Direct copy mode | MISSING | No copy module or tables | P0 |
| Intelligent copy mode | MISSING | Shadow follow is not live and does not manage independent exits | P0 |
| Consensus copy mode | MISSING | Consensus is investigate-only (`intel/consensus.py`) | P1 |
| Independent follower sizing | NEEDS UPGRADE | Strategy sizing says `never_copy_full_wallet_size`; no follower path | P0 |
| Stale copy-signal rejection | MISSING | No copy signals | P0 |
| Adaptive +5/+10/+15 profit capture | MISSING | ExitOptimizer partial is +20% / 50% on paper | P0 |
| Executable exit quote for sells | NEEDS UPGRADE | Jupiter quote path exists; live sells gated | P0 |
| Momentum continuation hold/add | MISSING | MSE breakout is an entry signal | P1 |
| Capital recycle after close | NEEDS UPGRADE | Reservations release; no explicit recycle loop | P1 |
| Concurrent capital protection | EXISTS | Reservations + risk-book lock | P1 |
| Daily +250% objective tracking | MISSING | Daily loss exists; no aspirational daily net objective | P2 |
| Live-first non-blocking shadow | NEEDS UPGRADE | Separate HRE/MLE workers; live still blocked | P1 |

## Specialist capabilities from the master prompt

| Capability | Status | Overlap | Gap | Priority |
|---|---|---|---|---|
| LaunchHunter | NEEDS UPGRADE | `intel/launch_hunter.py` | Ranks persisted launches, not a live Pump listener | P1 |
| SmartMoneyMapper | NEEDS UPGRADE | HTIS+WIE+intel | No live copy qualification loop | P1 |
| WhaleTracker | NEEDS UPGRADE | holder snapshots | Two-observation deltas | P2 |
| NarrativeHunter | NEEDS UPGRADE | keyword tags | No social firehose | P2 |
| SocialAuthenticity | NEEDS UPGRADE | DexScreener URLs | Engagement unavailable | P2 |
| EarlyMomentum | NEEDS UPGRADE | walk-forward direction | Uncalibrated; `influence_live=false` | P2 |
| TokenLifecycle | NEEDS UPGRADE | latest stage only | No Pump bonding/graduation stages | P1 |
| WalletReliability | NEEDS UPGRADE | HTIS metrics | No 7d window; regime not conditioned | P1 |
| CrossChainIntel | NEEDS UPGRADE | symbol correlation | EVM history blocked | P2 |
| OpportunityRanker | NEEDS UPGRADE | copies MSE scores | `probability_of_profit` null | P1 |
| MEVGuardian | NEEDS UPGRADE | MLE pre-sign | Heuristic, not bundle protection | P1 |
| ExitOptimizer | NEEDS UPGRADE | paper +20% partial | Not live 5/15 ladder | P1 |
| AdversarialDetector | EXISTS | wash/sybil heuristics | MSE treats missing assessment as not high-risk | P1 |
| StrategyTournament | NEEDS UPGRADE | walk-forward follow-through | Live promotion gated; shorts blocked | P2 |
| CapitalEfficiency | NEEDS UPGRADE | sizing/reserve | No compounding policy | P1 |

## Frontend control center

| Capability | Status | Evidence | Priority |
|---|---|---|---|
| Existing operator terminal | EXISTS | `frontend/src/lib/nav.ts` routes | P2 |
| Pump.fun intelligence screens | NEEDS UPGRADE | `/market/launches` lists persisted launches | P1 |
| Copy trading screens | MISSING | no nav item | P1 |
| Active positions with executable exit | NEEDS UPGRADE | `/execution`, `/portfolio` | P1 |
| Profit capture screen | MISSING | no threshold/partial history UI | P1 |
| Shadow intelligence | NEEDS UPGRADE | paper/backtest pages; no missed-opportunity board | P2 |
| System health | EXISTS | `/infrastructure/health` | P2 |

## Security and operations

| Capability | Status | Priority |
|---|---|---|
| Private keys isolated to signer | EXISTS | P0 |
| API default-deny auth | EXISTS | P0 |
| WebSocket auth | EXISTS | P0 |
| Instruction allowlisting | MISSING | P0 |
| Rate limiting | EXISTS | P1 |
| Replay / idempotency | EXISTS | P1 |
| Redis/Kafka authentication | MISSING | P0 |
| Secret log redaction | NEEDS UPGRADE | P1 |
| Production TLS in Compose | MISSING | P1 |
| Live trading enablement | BLOCKED | P0 |

## Counts

| Status | Capabilities in this matrix |
|---|---|
| EXISTS | 20 |
| NEEDS UPGRADE | 47 |
| MISSING | 17 |
| BLOCKED | 5 |

These counts cover the rows above. They are an inventory, not a claim that later phases are complete.
