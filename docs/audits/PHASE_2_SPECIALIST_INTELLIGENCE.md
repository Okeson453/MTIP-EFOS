# Phase 2 — Integrated specialist intelligence

Date: 2026-12-31  
Branch baseline: `main` after Phase 1 merge `2a78814`  
Phase 0: merged (`docs/audits/PHASE_0_*.md`)  
Phase 1: merged as PR #19. Remaining Phase 1 limits are listed below and do not block this integration layer.

Specialists are deterministic services inside the existing MTIP monolith. They are not fifteen LLM agents and they do not replace Scout, Filter, Analyst, Risk, Executor, or Logger.

A capability is **COMPLETE** only when ingestion, processing, output, integration, persistence, error handling, tests, and evidence of operation are all verified. Otherwise it is **PARTIAL**, **MISSING**, or **BLOCKED**.

## 1. Implementation matrix

| Specialist | Status | Ingestion | Processing | Persistence | Integration | Notes |
|---|---|---|---|---|---|---|
| LaunchHunter | PARTIAL | Persisted launches and Pump.fun rows | Age, creator, liquidity, early trades, holders, duplicate key | `launch_hunt_candidates`, `specialist_outputs` | Scout | Live detection depends on Phase 1 worker and public RPC |
| SmartMoneyMapper | PARTIAL | WIE relationships, funding paths, clusters, token links | Shared funding, co-holding, coordination, cluster confidence | Existing WIE/intel tables plus specialist outputs | Analyst | Shared funding is never treated as ownership |
| WhaleTracker | PARTIAL | Holder snapshots and token liquidity/volume | Token-specific threshold, impact, accumulation/distribution | `whale_events`, specialist outputs | Analyst | Public holder scans remain incomplete |
| NarrativeHunter | PARTIAL | Persisted social listings and token names | Mention velocity, cross-source listings, lifecycle | `narrative_assessments` | Analyst | Engagement metrics stay unavailable |
| SocialAuthenticity | PARTIAL | Persisted listings | Repeated URLs, shared URLs, burst counts | `social_authenticity_assessments` | Filter | Accounts are not labeled bots without an account feed |
| EarlyMomentum | PARTIAL | Token performance bars and Pump.fun trades | Velocity, volume acceleration, imbalance, structure | `momentum_forecasts`, specialist outputs | Analyst | `influence_live` stays false |
| TokenLifecycle | PARTIAL | Pump.fun curve, graduation, PumpSwap, trades | Ten stages and transition history | `token_lifecycle_assessments`, `token_lifecycle_transitions` | Scout | Unverified tokens stay `unknown` or age-based |
| WalletReliability | PARTIAL | HTIS 7d/30d/90d realized windows | Cost and follower-delay adjustment | `wallet_reliability_scores` | Analyst | Incomplete 90d history stays unscored |
| CrossChainIntel | PARTIAL | Multi-chain token rows | Identity refusal, liquidity/volume normalization | `cross_chain_links` | Scout | Identical addresses are not the same asset |
| OpportunityRanker | PARTIAL | MSE reports plus specialist factors | Weights, missing-data penalties, freshness | `opportunity_rankings`, ranking history | Analyst | Missing required factors block the score |
| MEVGuardian | PARTIAL | Quotes, simulation, fees from MLE | Preflight, freshness, route comparison | `mev_assessments` | Filter / Risk | MEV is never claimed eliminated; authorization is required |
| ExitOptimizer | PARTIAL | Paper/open positions, prices, liquidity, whales | 5–15% evaluation, partial/full recommendations | `exit_optimization_events` | Risk | Recommendation is not an executable order |
| AdversarialDetector | PARTIAL | MCIE, social, clusters, creator trades | Wash, sybil, concentration, creator dumps | `adversarial_assessments` | Filter / Risk | Evidence-backed confidence only |
| StrategyTournament | PARTIAL | Existing tournament runs and shadow books | Walk-forward, overfitting flag | `strategy_tournament_runs` | Logger | Shadow results never block live flow or auto-promote |
| CapitalEfficiency | PARTIAL | Paper capital, reservations, positions | Free capital after reservations and reserve | `risk_reservations`, `capital_allocations` | Risk | Reserved capital is never reused |

## 2. Files created

- `backend/src/mtip/intel/contract.py`
- `backend/src/mtip/intel/engines.py`
- `backend/src/mtip/intel/coordinator.py`
- `backend/src/mtip/intel/persist.py`
- `backend/src/mtip/db/models/specialists.py`
- `backend/src/mtip/workers/intel.py`
- `backend/alembic/versions/0028_specialist_intelligence.py`
- `backend/tests/test_phase2_specialists.py`
- `frontend/src/app/market/specialists/page.tsx`
- `docs/audits/PHASE_2_SPECIALIST_INTELLIGENCE.md`

## 3. Existing modules reused

LaunchHunter, SmartMoneyMapper, WhaleTracker, NarrativeHunter, SocialAuthenticity, PredictiveIntelligence, CrossChainIntel, OpportunityRanker, AdversarialDetector, MEVGuardian, ExitOptimizer, CapitalEfficiency, HTIS reconstruction, WIE graphs, MSE scoring, MAE orchestrator, RME reservations, Pump.fun persistence, event publisher, authenticated intelligence APIs.

## 4. Database migrations

Alembic head: `0028_specialist_intelligence`

New tables: `specialist_outputs`, `specialist_health`, `token_lifecycle_transitions`, `opportunity_ranking_history`.

`wallet_performance.window` now allows `7d`. Ranking history and lifecycle transitions are retained for `MTIP_SPECIALIST_RETENTION_DAYS` (default 90). Current specialist outputs are upserted per component and token.

## 5. API and event contracts

Authenticated routes under `/api/v1/intelligence`:

- `GET /specialists` health, routing, contract version
- `GET /specialists/outputs` versioned outputs
- `POST /specialists/{component}/suspend` and `/resume`
- `GET /lifecycle/transitions`

Every specialist output includes component, token, chain, event timestamp, processing timestamp, input refs, result, confidence, freshness, evidence, warnings, recommended next action, `contract_version=1.0`, and `authorizes_trade=false`.

Worker publishes `mtip.specialist.output` with an idempotency key.

## 6. Processing architecture

`mtip.workers.intel` runs `SpecialistCoordinator`. Each specialist is executed, retried once, persisted, and isolated. A failure records health and continues. Suspension of one component does not stop the others. Existing MCIE and MSE cycles continue to call the original specialist services.

No specialist calls Grok. Execution paths stay free of synchronous LLM calls.

## 7. Six-agent integration

| Agent | Specialist inputs |
|---|---|
| Scout | LaunchHunter, TokenLifecycle, CrossChainIntel |
| Filter | AdversarialDetector, SocialAuthenticity, MEVGuardian |
| Analyst | SmartMoneyMapper, WhaleTracker, NarrativeHunter, EarlyMomentum, WalletReliability, OpportunityRanker |
| Risk | AdversarialDetector, CapitalEfficiency, MEVGuardian, ExitOptimizer |
| Executor | Authorized instructions only; routing list is empty |
| Logger | All specialist outputs |

MAE `enrich_facts` loads specialist outputs. Decision Checker rejects any fact that claims a specialist authorized a trade. RME remains the independent authorization path.

## 8. Tests

`backend/tests/test_phase2_specialists.py` covers every specialist engine, versioned contracts, missing-data ranking penalties, independent risk authorization, and the existing +20% paper partial-exit rule.

Existing EOIU tests remain in place. Database integration tests skip when Postgres is unavailable.

## 9. Performance and latency

Each specialist records `latency_ms`, input/output counts, error count, retry count, freshness, and last success. Prometheus exports `mtip_specialist_duration_seconds`, `mtip_specialist_errors_total`, and `mtip_specialist_outputs_total`. Cycle interval defaults to 60 seconds.

Live latency numbers require the specialist worker against TimescaleDB. This environment has no local Postgres, so measured cycle latency is unverified here.

## 10. Security and reliability

- Specialists cannot authorize trades (`authorizes_trade` check constraint).
- Missing adversarial assessments block MSE scores.
- Missing ranking factors reduce or block scores.
- Shared funding does not prove ownership.
- Social mentions are not buying demand.
- MEV protection cannot bypass authorization.
- Exit recommendations are not orders.
- Tournament cannot auto-promote live policy.
- Capital allocation refuses reserved balances.
- One specialist failure does not crash the worker loop.

## 11. Remaining blockers

- Phase 1 PR #19 merged during this phase. Remaining Phase 1 limits still apply: RPC polling, bounded backfill, no sampled migrate instruction, and live Pump execution out of scope.
- Live social engagement and account-level bot evidence are unavailable.
- Public Solana RPC remains polling-based from Phase 1.
- Live Grok is unconfigured; MAE fallback still suspends new proposals.
- Live broadcast remains fail-closed.
- Holder and cross-chain wallet coverage is limited by public providers.
- Local Docker/Postgres were unavailable in this agent environment, so migration and full integration evidence depend on CI.

## 12. Deployment

1. Deploy from `main` after Phase 1 so Pump.fun tables exist.
2. `alembic upgrade head` to `0028_specialist_intelligence`.
3. Start the `specialists` Compose service, or `python -m mtip.workers.intel`.
4. Confirm `GET /api/v1/intelligence/specialists` after authentication.
5. Keep `MTIP_TRADING_MODE=paper` unless live gates are independently satisfied.

Do not start Phase 3 until this acceptance checklist is re-verified against a running database and CI. Phase 1 remaining limits stay documented.
