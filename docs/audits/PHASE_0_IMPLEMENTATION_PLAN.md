# Phase 0 — Implementation plan

Date: 2026-12-31  
Baseline: `main` at `c430c1704741250456fa525be33fa9248a66bb08`  
Rule: reuse existing MTIP modules and the six MAE agents. Do not create a second trading ecosystem. Do not start Phase 1 until this audit is reviewed.

This plan follows the master prompt phases:

- Phase 1: Pump.fun native intelligence
- Phase 2: specialist intelligence capabilities

Later master-prompt phases (copy trading, profit capture, momentum, recycle, live/shadow, ranking, compounding, security, frontend, acceptance) are listed only as follow-on requirements.

## Reuse first

Keep and extend:

- Ingestion pipeline and checkpoints
- MCIE fail-closed screening and launch rows
- HTIS realized wallet reconstruction
- WIE graphs and independence helpers
- MSE strategies and fail-closed scoring
- MAE Scout → Filter → Analyst → Risk → Executor → Logger plus Decision Checker
- RME reservations, limits, emergency stop
- HRE paper, shadow, replay
- MLE Jupiter/EVM adapters and live gate
- Isolated signer
- TAE labelled books
- AAL audit and health
- Existing `/market/launches`, `/wallets`, `/execution`, `/risk` screens

Do not replace the six agents with 15 LLM agents. Specialists already exist as deterministic `intel/` services.

## Phase 1 — Pump.fun native intelligence

Phase 1 must make Pump.fun a first-class MTIP integration. Current state:

| Requirement | Status | Plan |
|---|---|---|
| Launch listener | NEEDS UPGRADE | Repair HTTP client first. Then add a Solana program/event listener with reconnect, dedupe, checkpoint, recovery. Do not assume the public HTTP API is a complete real-time feed. |
| Token creation decoder | MISSING | Decode create events on-chain. Persist mint, creator, curve, timestamp. |
| Bonding curve monitor | NEEDS UPGRADE | Read curve accounts over RPC. Stop depending on `PumpFunClient.coin`, which 404s today. |
| Early trade monitor | MISSING | Decode curve buys/sells. Current ingestion samples 4 pool signatures. |
| Creator wallet intelligence | NEEDS UPGRADE | MCIE already inspects developer history when evidence exists. Bind creator from decoded creates. |
| Token lifecycle tracker | NEEDS UPGRADE | `token_lifecycle_assessments` is latest-only and not Pump-stage specific. Add launch / curve / graduated / PumpSwap stages with history. |
| Graduation detector | NEEDS UPGRADE | Current migration inference uses `complete` or any later DEX venue. Detect graduation events. |
| PumpSwap migration monitoring | MISSING | No PumpSwap code exists. |
| Holder distribution | NEEDS UPGRADE | MCIE holder scans fail closed on public RPC. WhaleTracker diffs snapshots. |
| Liquidity and transaction monitoring | NEEDS UPGRADE | Poll-based. Add curve and pool monitors. |
| Historical token activity | NEEDS UPGRADE | HTIS/RPC signatures exist. Need Pump trade history, not only generic signatures. |

Phase 1 constraints:

- Keep provider credentials server-side.
- Repair the three 404 Pump.fun HTTP methods or replace them with verified current endpoints. `currently_live` worked in this audit.
- Persist Pump.fun lifecycle in schema; today launchpad is a string on `token_launches`.
- Feed LaunchHunter and MCIE from the new listener.
- Do not enable live Pump trading in Phase 1 unless separately authorized. Discovery and monitoring come first.
- Add tests that fail if newest/search/coin regress, using recorded fixtures plus optional live probes.

Suggested Phase 1 files to extend, not replace:

- `backend/src/mtip/providers/market.py`
- `backend/src/mtip/ingestion/pipeline.py`
- `backend/src/mtip/mcie/engine.py`, `discovery.py`
- `backend/src/mtip/intel/launch_hunter.py`, `predictive.py`
- `backend/src/mtip/chains/solana/adapter.py`
- new Alembic revision after `0026`
- `/market/launches` UI

## Phase 2 — Specialist capabilities

Audit result: all 15 names already have partial deterministic implementations from EOIU work, except none of them is a complete live product. Phase 2 should upgrade those services and wire them into MAE facts, MSE selection, and RME, without duplicating engines.

| Capability | Current | Phase 2 work |
|---|---|---|
| LaunchHunter | Age-ranks persisted launches | Consume Phase 1 live launches; feed Scout facts |
| SmartMoneyMapper | HTIS+WIE snapshot, `auto_trade=false` | Qualification for later copy trading; keep investigate-only |
| WhaleTracker | Holder snapshot deltas | Longer holder history; distribution events scoped to open positions |
| NarrativeHunter | Keyword map | Keep fail-closed; add sources only when real feeds exist |
| SocialAuthenticity | DexScreener URLs | Engagement stays unavailable without a real social feed |
| EarlyMomentum | Walk-forward direction, uncalibrated | Keep `influence_live=false` until validation supports otherwise |
| TokenLifecycle | Latest stage | Pump stages from Phase 1 |
| WalletReliability | HTIS metrics | Add 7d window; deterioration over time |
| CrossChainIntel | Symbol correlation | Keep fail-closed EVM GoPlus screen |
| OpportunityRanker | Copies MSE scores | Explainable score with freshness; no invented profit probability |
| MEVGuardian | MLE heuristic | Keep pre-sign reject; do not bypass RME |
| ExitOptimizer | Paper +20% partial | Prepare hooks for later 5/10/15 policy; do not pretend that ladder exists |
| AdversarialDetector | Wash/sybil heuristics | Align MSE missing-assessment policy with MAE fail-closed |
| StrategyTournament | Walk-forward promotion | Keep live promotion authorization-only |
| CapitalEfficiency | Sizing and gas reserve | Keep independent of MAE |

Phase 2 must preserve:

- Six MAE agents and their permissions
- Independent RME authorization
- Paper default
- Honesty rules: no fabricated scores, social metrics, or PnL

## Follow-on requirements after Phase 2

These are not Phase 1 or Phase 2 deliverables. They are recorded so later work does not start from a blank design.

### Copy trading — MISSING

Build a Copy Trading Engine on HTIS, WIE, independence, RME, and MLE.

- Modes: Direct, Intelligent (default), Consensus
- Never copy source size
- Stale-signal rejection, max entry deviation, follower simulation
- Source vs follower PnL
- Real-time wallet monitor
- No copy tables or APIs exist today

### Adaptive profit and momentum — MISSING / NEEDS UPGRADE

- Configurable +5 / +10 / +15 evaluation, not mandatory sells
- Net executable PnL after fees and slippage
- Partial exits and trailing protection
- Momentum continuation manager
- Current closest code: stop -8%, trailing activation +15%, paper partial +20%

### Capital recycle — NEEDS UPGRADE

After confirmed close: reconcile balances, realized net PnL, release reservation, return capital to selection. Reservations already exist. Recycle is not an explicit loop.

### Live-first shadow — NEEDS UPGRADE

Keep shadow and replay off the live path. Mandatory safety checks stay synchronous. Live remains blocked until owner authorization.

### Security before live capital

Instruction allowlisting, Redis/Kafka auth, HttpOnly sessions, log redaction, verified fill accounting.

### Frontend

Add Pump.fun, copy-trading, profit-capture, and shadow comparison sections only after backend state exists. Do not fabricate dashboard metrics.

## Blockers and dependencies

| Blocker | Type | Effect |
|---|---|---|
| Pump.fun `newest` / `search` / `coin` HTTP 404 | External API drift | Phase 1 metadata and newest ingest fail today |
| No Pump.fun program listener | Internal missing | No native launch/trade feed |
| No PumpSwap integration | Internal missing | Graduation-to-AMM path absent |
| `MTIP_XAI_API_KEY` unset | Authorization / config | Live MAE LLM path blocked; fallback suspends proposals |
| Live trading flags and signer keys unset | Authorization | Signing and broadcast blocked by design |
| Helius / Birdeye keys unset | Optional credentials | Helius unused beyond empty config; Birdeye unused |
| Public RPC and Jupiter 429s | External rate limits | Ingestion and quotes can degrade |
| EVM wallet history unsupported | Internal capability flag | Cross-chain wallet intelligence incomplete |
| Sui / Aptos / TON / Tron execution unsupported | Internal | Reachability only |
| Telegram unset | Optional credentials | Alerts stay dashboard-only |
| No running stack in this audit host | Environment | Internal latency unmeasured |
| Owner review of this Phase 0 audit | Process | Phase 1 must not start before review |

## Suggested implementation order after review

1. Repair Pump.fun HTTP client against verified current endpoints and add regression tests.
2. Add on-chain Pump.fun create/trade/curve/graduation monitoring with checkpoints.
3. Persist lifecycle history and expose it on existing launch APIs/UI.
4. Add PumpSwap migration observation.
5. Upgrade specialists to consume the new Pump facts without new LLM agents.
6. Only then design copy trading and adaptive profit on top of RME/MLE.

## Phase 0 completion checklist

- [x] Entire repository structure inspected
- [x] Existing six MAE agents identified and audited
- [x] Existing specialist agents identified
- [x] Existing MTIP modules mapped
- [x] Existing API routes inventoried
- [x] Database tables and migrations inspected
- [x] Redis, workers and queues inspected
- [x] Solana integration inspected
- [x] Existing Pump.fun functionality verified against live HTTP endpoints
- [x] Existing PumpSwap functionality verified (none present)
- [x] Existing Jupiter integration verified (quote path live; swap gated)
- [x] Wallet intelligence inspected
- [x] Trading execution inspected
- [x] Risk and capital-management architecture inspected
- [x] Security audit completed
- [x] Performance measurements recorded where available
- [x] Missing functionality identified
- [x] Duplicate functionality identified
- [x] Integration dependencies documented
- [x] Required documentation created
- [x] Existing tests and baseline failures recorded
- [x] No existing functionality unnecessarily modified

Phase 1 has not started.
