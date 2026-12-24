# MTIP architecture — Phase 6

## Purpose

Phase 6 adds the Market & Strategy Engine on top of Phase 2 ingestion, Phase 3 MCIE, Phase 4 HTIS, and Phase 5 WIE. MSE evaluates three deterministic strategy families, classifies market regime, and writes fail-closed opportunity scores. Empty, `unavailable`, `unverified`, `incomplete`, `blocked`, or `unknown` fields mean the source did not return a verified value. Missing prices, fills, security checks, opportunity scores, and strategy performance are never fabricated.

## Runtime topology

```
                 ┌─────────────────────┐
                 │  Next.js terminal   │
                 │  :3000              │
                 └──────────┬──────────┘
                            │ HTTP
                 ┌──────────▼──────────┐
                 │  FastAPI backend    │
                 │  :8000              │
                 └──┬───────┬───────┬──┘
                    │       │       │
           ┌────────▼─┐ ┌───▼───┐ ┌─▼────────┐
           │Timescale │ │ Redis │ │ Redpanda │
           │Postgres  │ │       │ │  Kafka   │
           └──────────┘ └───▲───┘ └────▲─────┘
                            │          │
     ┌──────────────────────┼──────────┼────────────────────────────────┐
     │ Ingestion │ MCIE │ HTIS │ WIE worker │ MSE worker                │
     │ adapters  │screen│recon │ cluster    │ strategies / scores       │
     └───────────┴──────┴──────┴────────────┴───────────────────────────┘
```

Docker Compose starts TimescaleDB, Redis, Redpanda, the API, the ingestion worker, the MCIE worker, the HTIS worker, the WIE worker, the MSE worker, and the terminal.

## Backend layout

`backend/src/mtip/` is a modular monolith:

| Package | Role |
|---------|------|
| `api/` | HTTP routes, auth dependencies, correlation IDs, metrics, rate limits |
| `config.py` | Pydantic settings, public RPC defaults, optional provider keys |
| `providers/` | HTTP client, Redis cache, rate limits, circuit breakers, RPC failover, integrity gate, security clients |
| `chains/` | Independent Solana, EVM, Sui, Aptos, TON, and Tron adapters |
| `ingestion/` | Persistence, idempotent event publication, one-cycle pipeline |
| `mcie/` | Discovery rules, on-chain inspection, fail-closed screening, persistence |
| `htis/` | Wallet onboarding, FIFO reconstruction, metrics, classification, persistence |
| `wie/` | Transfer parsing, funding provenance, clustering, reputation, fingerprints |
| `mse/` | Regime classification, strategy families, opportunity scoring, comparison |
| `workers/` | Ingestion, MCIE, HTIS, WIE, and MSE processes with heartbeat and graceful shutdown |
| `db/` | Async SQLAlchemy models, sessions, seeds, bootstrap |
| `cache/` | Redis client and idempotency keys |
| `events/` | Envelope contract, retry/backoff, Kafka bus, DLQ |
| `security/` | Argon2 passwords, JWT, RBAC, audit hash chain, signer isolation |
| `integrations/grok/` | Official xAI client boundary; unused until Phase 7 |

## MSE evaluation

The MSE worker:

- registers the three canonical strategies with explicit entry, exit, sizing, and risk rules
- classifies market regime as bull, bear, sideways, high-volatility, low-liquidity, crash/stress, or unknown
- follows only HTIS wallets with complete realized profitability and smart-money or consistently-profitable labels
- detects verified purchases, then checks timing, remaining viability, liquidity, and MCIE security before emitting a copy-trading candidate
- computes independent quantitative indicators only from verified price, volume, and liquidity bars
- combines qualified wallet signals, MCIE fail-closed security, momentum, liquidity, volume, WIE holder/cluster evidence, and HTIS performance for the hybrid family
- writes opportunity scores only when MCIE verdict is pass and required market fields plus integrity checks succeed
- compares strategies with a minimum sample and an out-of-sample split; insufficient samples stay unranked

Strategy A never copies a wallet transaction blindly. Strategy B can emit a watch signal when quantitative entry fires but security is unverified. Strategy C blocks whenever security or integrity fails. Observed follow-through after a signal is stored as research evidence and is never labeled realized PnL.

## Database

PostgreSQL 16 with TimescaleDB stores the canonical ledger and reference data.

Section 5 entities remain unchanged. Phase 2 supporting tables: `ingestion_checkpoints`, `adapter_health_snapshots`. Phase 3 tables: `mcie_screening_config`, `token_intelligence_reports`, `discovery_signals`. Phase 4 extends `wallets` and `wallet_performance` and adds `wallet_watchlists`, `wallet_watchlist_members`, and `htis_reconstruction_jobs`. Phase 5 extends `wallets`, `wallet_clusters`, and `wallet_cluster_members` and adds `wallet_funding_paths` and `wallet_token_links`. Phase 6 extends `trading_strategies` and `token_intelligence_reports` and adds `market_regime_snapshots` and `opportunity_score_history`.

## Event contract

Every message is an `EventEnvelope`. MSE publishes `mse.regime.classified`, `mse.signal.emitted`, `mse.opportunity.scored`, and `mse.strategy.compared` to `mtip.mse`. Publication retries with exponential backoff and jitter. Exhausted failures go to `mtip.dlq`.

## Frontend

Overview, MCIE sections, HTIS sections, Wallet Intelligence, Wallet Relationship Graph, Live Token Scanner, and Strategy Management read live APIs. Opportunity scores appear only from persisted MSE evaluations. Blocked scores stay blocked. Strategy ranks stay empty until the comparison state is validated.

## Phase 7 readiness

Phase 7 should orchestrate Scout, Filter, Analyst, Risk, Executor, and Logger on top of MSE signals and opportunity scores. MSE continues to refuse fabricated scores, ranks, and PnL.
