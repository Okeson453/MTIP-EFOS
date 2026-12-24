# MTIP architecture — Phase 8

## Purpose

Phase 8 adds the independent Risk Management Engine and isolated transaction signing on top of Phase 2 ingestion, Phase 3 MCIE, Phase 4 HTIS, Phase 5 WIE, Phase 6 MSE, and Phase 7 MAE. Empty, `unavailable`, `unverified`, `incomplete`, `blocked`, `not_ready`, `degraded_no_xai_key`, or `fallback_suspended` fields mean the source did not return a verified value. Missing prices, fills, security checks, opportunity scores, strategy performance, agent decisions, exposure, PnL, and signatures are never fabricated.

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
     │ Ingestion │ MCIE │ HTIS │ WIE │ MSE │ MAE │ RME worker │ Isolated signer  │
     └───────────┴──────┴─────┴─────┴─────┴─────┴─────────────┴──────────────────┘
```

Docker Compose starts TimescaleDB, Redis, Redpanda, the API, the ingestion worker, the MCIE worker, the HTIS worker, the WIE worker, the MSE worker, the MAE worker, the RME worker, the isolated signer, and the terminal.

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
| `rme/` | Deterministic risk checks, sizing, exposure, stops, operational modes |
| `signer/` | Isolated key store, Ed25519/secp256k1 primitives, pre-sign validation |
| `workers/` | Ingestion, MCIE, HTIS, WIE, MSE, MAE, RME, and signer processes |
| `db/` | Async SQLAlchemy models, sessions, seeds, bootstrap |
| `cache/` | Redis client and idempotency keys |
| `events/` | Envelope contract, retry/backoff, Kafka bus, DLQ |
| `security/` | Argon2 passwords, JWT, RBAC, audit hash chain, signer isolation |
| `integrations/grok/` | Official xAI client, structured outputs, tool calling, prompt-injection wrapping |

## RME enforcement

The RME worker:

- assesses `pending_risk` proposals with deterministic code only
- sizes positions from owner-configured or ledger capital; missing capital rejects new entries
- blocks new entries when market-data integrity fails, MCIE does not pass, or emergency suspension is active
- monitors stop-loss and trailing-stop rules from verified prices and persists events
- detects failed or stale orders and records during/post assessments
- publishes `rme.*` events to `mtip.rme`

Live mode requires explicit owner activation, `MTIP_LIVE_TRADING_ENABLED=true`, RBAC, an authorized trading wallet key, and a ready isolated signer. Emergency reset restores paper mode; live mode is never restored automatically.

## Isolated signing

The API process never loads private keys. The signer process:

- loads hex or Fernet-encrypted keys from its own environment
- validates RME authorization, operational mode, replay/nonce, idempotency, withdrawal restrictions, treasury separation, and chain simulation before signing
- supports Solana Ed25519 and EVM secp256k1
- reports `not_ready` and refuses to sign when no live key is configured
- never broadcasts mainnet transactions in Phase 8

## Database

PostgreSQL 16 with TimescaleDB stores the canonical ledger and reference data.

Section 5 entities remain unchanged. Phase 2 supporting tables: `ingestion_checkpoints`, `adapter_health_snapshots`. Phase 3 tables: `mcie_screening_config`, `token_intelligence_reports`, `discovery_signals`. Phase 4 extends `wallets` and `wallet_performance` and adds `wallet_watchlists`, `wallet_watchlist_members`, and `htis_reconstruction_jobs`. Phase 5 extends `wallets`, `wallet_clusters`, and `wallet_cluster_members` and adds `wallet_funding_paths` and `wallet_token_links`. Phase 6 extends `trading_strategies` and `token_intelligence_reports` and adds `market_regime_snapshots` and `opportunity_score_history`. Phase 7 extends `agent_executions` and `agent_decisions` and adds `agent_heartbeats` and `grok_intelligence_cache`. Phase 8 extends `risk_assessments` and adds `operational_mode_state`, `risk_config`, `risk_authorizations`, and `signing_attempts`.

## Event contract

Every message is an `EventEnvelope`. RME publishes `rme.assessment.recorded`, `rme.proposal.authorized`, `rme.proposal.rejected`, `rme.stop.triggered`, `rme.trailing.updated`, `rme.emergency.activated`, `rme.emergency.reset`, `rme.mode.changed`, and `rme.cycle.completed` to `mtip.rme`. The worker consumes `mtip.mae`, records processed-event idempotency, and routes invalid messages to `mtip.dlq`.

## Frontend

Overview, MCIE sections, HTIS sections, Wallet Intelligence, Wallet Relationship Graph, Live Token Scanner, Strategy Management, Autonomous Trading, Agent Monitoring, and Risk Management read live APIs. Operational mode and emergency controls require owner authentication. Placeholder exposure, PnL, and signatures are never shown.

## Phase 9 readiness

Phase 9 should add historical replay, backtesting, and shadow trading. RME continues to refuse fabricated exposure, unsigned live execution, and key material in agent payloads.
