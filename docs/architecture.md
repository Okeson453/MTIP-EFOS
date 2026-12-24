# MTIP architecture — Phase 4

## Purpose

Phase 4 adds the Human Trader Intelligence System on top of Phase 2 ingestion and Phase 3 MCIE. HTIS discovers and reconstructs public wallets, computes lot-accurate realized performance, and classifies traders from observed history. Empty, `unavailable`, `unverified`, `incomplete`, or `unknown` fields mean the source did not return a verified value. Missing history is never fabricated.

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
     ┌──────────────────────┼──────────┼──────────────────┐
     │ Ingestion worker     │ MCIE     │ HTIS worker      │
     │ adapters / ledger    │ screen   │ reconstruct      │
     └──────────────────────┴──────────┴──────────────────┘
```

Docker Compose starts TimescaleDB, Redis, Redpanda, the API, the ingestion worker, the MCIE worker, the HTIS worker, and the terminal.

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
| `workers/` | Ingestion, MCIE, and HTIS processes with heartbeat and graceful shutdown |
| `db/` | Async SQLAlchemy models, sessions, seeds, bootstrap |
| `cache/` | Redis client and idempotency keys |
| `events/` | Envelope contract, retry/backoff, Kafka bus, DLQ |
| `security/` | Argon2 passwords, JWT, RBAC, audit hash chain, signer isolation |
| `integrations/grok/` | Official xAI client boundary; unused until Phase 7 |

## HTIS reconstruction

The HTIS worker:

- discovers wallets from launch deployers, non-infrastructure holders, and the existing ledger
- accepts manual registration, bulk import, monitoring, watchlists, and tags through authenticated APIs
- walks `getSignaturesForAddress` toward a 90-day cutoff, bounded by public RPC page and transaction caps
- fetches versioned Solana transactions and records confirmed and failed signatures on the canonical ledger
- reconstructs FIFO lots from observed token and quote deltas
- prices fills only from `token_performance` at or before the trade time; current marks may use a live Jupiter or latest stored price
- records current token and native balances when RPC returns them
- writes `wallet_performance` windows for 30d, 90d, and lifetime
- classifies wallets into the 11 HTIS categories

Failed transactions increment the failure count and do not open lots. A sell that exceeds reconstructed inventory is an inventory gap, not an invented buy. If the signature walk or transaction fetch is truncated, `data_complete` stays false.

## Profitability and classification

Realized PnL uses priced closed lots minus observed fees when those fees can be valued. Unrealized PnL is stored separately. `profitable` requires priced closed trades and realized PnL greater than zero. `includes_unrealized_only` blocks every profitable label.

Classifications:

- smart money
- consistently profitable traders
- early buyers
- momentum traders
- swing traders
- high-frequency traders
- insider-associated wallets
- snipers
- market makers
- suspected coordinated wallets
- high-risk traders

Smart-money and consistently-profitable labels require realized profit. Rankings sort by reconstructed realized PnL and exclude unrealized-only rows.

## Database

PostgreSQL 16 with TimescaleDB stores the canonical ledger and reference data.

Section 5 entities remain unchanged. Phase 2 supporting tables: `ingestion_checkpoints`, `adapter_health_snapshots`. Phase 3 tables: `mcie_screening_config`, `token_intelligence_reports`, `discovery_signals`. Phase 4 extends `wallets` and `wallet_performance` and adds `wallet_watchlists`, `wallet_watchlist_members`, and `htis_reconstruction_jobs`.

## Event contract

Every message is an `EventEnvelope`. HTIS publishes `htis.discovery.wallet`, `htis.wallet.reconstructed`, and `htis.wallet.classified` to `mtip.htis`. Publication retries with exponential backoff and jitter. Exhausted failures go to `mtip.dlq`.

## Frontend

Overview, MCIE sections, Smart-Money Tracker, Wallet Intelligence, and Trader Rankings read live APIs. Missing performance fields render as `unavailable`. Incomplete reconstructions stay labeled incomplete.

## Phase 5 readiness

Phase 5 should build wallet clusters and relationship graphs from reconstructed HTIS wallets and live chain evidence. HTIS continues to refuse unrealized-only profitability.
