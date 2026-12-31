# Migrations

Alembic lives in `backend/alembic`. The backend container runs `alembic upgrade head` before Uvicorn starts.

## Revisions

| Revision | Purpose |
|---|---|
| `0001_phase1_core_schema` | Core identity, market, wallet, trading, and audit schema |
| `0002_phase2_ingestion` | Ingestion checkpoints and adapter health |
| `0003_phase3_mcie` | MCIE screening and intelligence reports |
| `0004_phase4_htis` | Wallet reconstruction and watchlists |
| `0005_phase5_wie` | Clusters, funding paths, token links |
| `0006_phase6_mse` | Regime snapshots and opportunity scores |
| `0007_phase7_mae` | Agent heartbeats and Grok cache |
| `0008_phase8_rme` | Risk config, authorizations, signing attempts |
| `0009_phase9_hre` | Replay, paper accounts, shadow portfolio |
| `0010_phase10_mle` | Execution attempts, chain status, nonces |
| `0011_phase11_tae` | Analytics snapshots, rollups, attribution |
| `0012_phase12_aal` | Alerts, delivery attempts, reports |
| `0013_phase15_deployment` | MFA, vault, DLQ, reconciliation, deployment state |
| `0014_audit_remediation` | Auth sessions, API-key scopes, signer binding, risk reservations, equity snapshots, nonce reservations |
| `0015_nonce_reservation_indexes` | Partial unique index so released nonces can be reused |
| `0016_performance_indexes` | Query-aligned indexes for dashboard, scanner, wallet, graph, and price lookups |
| `0017_eoiu_phase1_integrity` | Unique signed signing nonces and one order per proposal |
| `0018_eoiu_phase2_intelligence` | Launch hunt, wallet independence, consensus, holder snapshots, whale events |
| `0019_eoiu_phase3_social` | Social listings, narrative assessments, authenticity verdicts |
| `0020_eoiu_phase4_predictive` | Momentum forecasts, lifecycle stages, wallet reliability, validation runs |
| `0021_eoiu_phase5_ranking` | Opportunity rankings and cross-chain links |
| `0022_eoiu_phase6_protection` | Adversarial assessments and MEV protection records |
| `0023_eoiu_phase7_strategies` | Adaptive strategy families and regime selections |
| `0024_eoiu_phase8_capital` | Exit optimization events and capital allocations |
| `0025_eoiu_phase9_tournament` | Strategy tournament runs |
| `0026_eoiu_phase10_checker` | Decision Checker reviews |
| `0027_pumpfun_intelligence` | Pump.fun tokens, curves, trades, creators, graduations, pools, events |
| `0028_specialist_intelligence` | Specialist outputs, health, and non-authorizing checks |
| `0029_copy_trading` | Copy wallets, signals, orders, and follower attribution |
| `0030_adaptive_profit` | Position profit state, decisions, and capital release |
| `0031_momentum_continuation` | Momentum assessments and continuation state |
| `0032_phase6_predictive` | Momentum scores, lifecycle predictions, and outcome records |
| `0033_phase7_tournament` | Strategy registry, versions, rankings, and allocation recommendations |
| `0034_phase8_multichain` | Normalized chain events, identity relations, opportunities, and execution readiness |
| `0035_phase9_capital` | Portfolio accounting snapshots, cashflows, daily performance, and compounding |
| `0036_phase10_security` | Authorization payload step, encrypted tokens, and emergency scope |

## Commands

```bash
cd backend
. .venv/bin/activate
alembic heads
alembic upgrade head
alembic downgrade -1
```

`alembic.ini` uses a placeholder URL. Runtime migrations read `MTIP_DATABASE_URL` through `backend/alembic/env.py`. Confirm a single head before release. Do not rewrite applied revisions.
