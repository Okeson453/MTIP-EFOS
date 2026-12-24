# MTIP architecture — Phase 7

## Purpose

Phase 7 adds the Multi-Agent Autonomous Execution System on top of Phase 2 ingestion, Phase 3 MCIE, Phase 4 HTIS, Phase 5 WIE, and Phase 6 MSE. Six Grok agents coordinate through typed events and persistent state. Empty, `unavailable`, `unverified`, `incomplete`, `blocked`, `degraded_no_xai_key`, or `fallback_suspended` fields mean the source did not return a verified value. Missing prices, fills, security checks, opportunity scores, strategy performance, and agent decisions are never fabricated.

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
     ┌──────────────────────┼──────────┼──────────────────────────────────────────┐
     │ Ingestion │ MCIE │ HTIS │ WIE │ MSE worker │ MAE worker                    │
     │ adapters  │screen│recon │graph│ strategies │ Scout→Filter→Analyst→Risk→    │
     │           │      │     │     │ / scores    │ Executor→Logger               │
     └───────────┴──────┴─────┴─────┴─────────────┴───────────────────────────────┘
```

Docker Compose starts TimescaleDB, Redis, Redpanda, the API, the ingestion worker, the MCIE worker, the HTIS worker, the WIE worker, the MSE worker, the MAE worker, and the terminal.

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
| `mae/` | Six-agent handoff, deterministic fallback, cache, cost telemetry, persistence |
| `workers/` | Ingestion, MCIE, HTIS, WIE, MSE, and MAE processes with heartbeat and graceful shutdown |
| `db/` | Async SQLAlchemy models, sessions, seeds, bootstrap |
| `cache/` | Redis client and idempotency keys |
| `events/` | Envelope contract, retry/backoff, Kafka bus, DLQ |
| `security/` | Argon2 passwords, JWT, RBAC, audit hash chain, signer isolation |
| `integrations/grok/` | Official xAI client, structured outputs, tool calling, prompt-injection wrapping |

## MAE orchestration

The MAE worker:

- runs Scout → Filter → Analyst → Risk → Executor → Logger with machine-enforced predecessors
- calls the official xAI API when `MTIP_XAI_API_KEY` is set, using classifier models for Scout/Logger and reasoning models for Filter/Analyst/Risk/Executor
- validates every model response against a strict Pydantic schema and wraps untrusted token metadata as data
- caches unchanged token intelligence and records model, token, and cost provenance on every execution and decision
- continues monitoring with deterministic fallback when Grok is unavailable
- suspends new trade proposals whenever required intelligence or risk authorization is missing
- never signs transactions, never holds private keys, and never lets Filter bypass MCIE

Executor writes structured `trade_proposals` only. Risk recommendations stay advisory. Deterministic RME enforcement lands in Phase 8.

## Database

PostgreSQL 16 with TimescaleDB stores the canonical ledger and reference data.

Section 5 entities remain unchanged. Phase 2 supporting tables: `ingestion_checkpoints`, `adapter_health_snapshots`. Phase 3 tables: `mcie_screening_config`, `token_intelligence_reports`, `discovery_signals`. Phase 4 extends `wallets` and `wallet_performance` and adds `wallet_watchlists`, `wallet_watchlist_members`, and `htis_reconstruction_jobs`. Phase 5 extends `wallets`, `wallet_clusters`, and `wallet_cluster_members` and adds `wallet_funding_paths` and `wallet_token_links`. Phase 6 extends `trading_strategies` and `token_intelligence_reports` and adds `market_regime_snapshots` and `opportunity_score_history`. Phase 7 extends `agent_executions` and `agent_decisions` and adds `agent_heartbeats` and `grok_intelligence_cache`.

## Event contract

Every message is an `EventEnvelope`. MAE publishes `mae.agent.decided`, `mae.handoff.completed`, `mae.proposal.created`, `mae.proposal.suspended`, and `mae.cycle.completed` to `mtip.mae`. The worker consumes `mtip.mse` and `mtip.mcie`, records processed-event idempotency, and routes invalid messages to `mtip.dlq`. Publication retries with exponential backoff and jitter.

## Frontend

Overview, MCIE sections, HTIS sections, Wallet Intelligence, Wallet Relationship Graph, Live Token Scanner, Strategy Management, Autonomous Trading, and Agent Monitoring read live APIs. Agent cards show real runtime state, fallback provenance, token counts, and persisted decisions. Placeholder agent outputs are never shown.

## Phase 8 readiness

Phase 8 should add deterministic RME enforcement and isolated signing. MAE continues to refuse fabricated decisions, unsigned execution, and key material in agent payloads.
