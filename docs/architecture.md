# MTIP architecture — Phase 5

## Purpose

Phase 5 adds the Wallet Intelligence Engine on top of Phase 2 ingestion, Phase 3 MCIE, and Phase 4 HTIS. WIE clusters wallets and records relationship graphs from stored on-chain transactions, holder snapshots, launches, and reconstructed HTIS records. Empty, `unavailable`, `unverified`, `incomplete`, or `unknown` fields mean the source did not return a verified value. Missing hops, edges, and identities are never fabricated.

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
     ┌──────────────────────┼──────────┼──────────────────────────┐
     │ Ingestion worker     │ MCIE     │ HTIS worker │ WIE worker │
     │ adapters / ledger    │ screen   │ reconstruct │ cluster    │
     └──────────────────────┴──────────┴─────────────┴────────────┘
```

Docker Compose starts TimescaleDB, Redis, Redpanda, the API, the ingestion worker, the MCIE worker, the HTIS worker, the WIE worker, and the terminal.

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
| `workers/` | Ingestion, MCIE, HTIS, and WIE processes with heartbeat and graceful shutdown |
| `db/` | Async SQLAlchemy models, sessions, seeds, bootstrap |
| `cache/` | Redis client and idempotency keys |
| `events/` | Envelope contract, retry/backoff, Kafka bus, DLQ |
| `security/` | Argon2 passwords, JWT, RBAC, audit hash chain, signer isolation |
| `integrations/grok/` | Official xAI client boundary; unused until Phase 7 |

## WIE graph construction

The WIE worker:

- reads recent canonical ledger transactions and skips truncated or unparsed payloads
- extracts parsed system and token transfers plus token-owner balance deltas
- records verified `funded_by` and `interacted` edges only from confirmed parsed transfers
- walks complete multi-hop funding paths up to three hops as probable provenance
- marks shared direct funders, timed early-buyer cohorts, and repeated co-trading as probable
- marks a single co-trade, temporal proximity, or untimed shared holders as weak
- detects developer-to-early-buyer links, coordinated trading, and repeated launch participation
- clusters probable-or-stronger edges with deterministic connected components
- scores reputation and fingerprints from HTIS realized metrics and observed activity

Failed transactions do not create edges. Infrastructure programs are excluded from wallet clustering. Unrealized-only HTIS profit never raises reputation. Every stored edge and cluster sets `identity_attribution` to false.

## Confidence tiers

- **verified**: confirmed parsed transfer or instruction between the two wallets
- **probable**: complete multi-hop funding path, shared direct funder, timed early-buyer cohort, repeated co-trading, or repeated launch participation
- **weak**: a single co-trade, temporal proximity without repetition, or shared holder membership without timing

The terminal graph can filter to verified only, probable-and-stronger, or all tiers. Nodes and edges are rendered only from persisted WIE records.

## Database

PostgreSQL 16 with TimescaleDB stores the canonical ledger and reference data.

Section 5 entities remain unchanged. Phase 2 supporting tables: `ingestion_checkpoints`, `adapter_health_snapshots`. Phase 3 tables: `mcie_screening_config`, `token_intelligence_reports`, `discovery_signals`. Phase 4 extends `wallets` and `wallet_performance` and adds `wallet_watchlists`, `wallet_watchlist_members`, and `htis_reconstruction_jobs`. Phase 5 extends `wallets`, `wallet_clusters`, and `wallet_cluster_members` and adds `wallet_funding_paths` and `wallet_token_links`.

## Event contract

Every message is an `EventEnvelope`. WIE publishes `wie.graph.updated`, `wie.cluster.detected`, and `wie.relationship.recorded` to `mtip.wie`. Publication retries with exponential backoff and jitter. Exhausted failures go to `mtip.dlq`.

## Frontend

Overview, MCIE sections, HTIS sections, Wallet Intelligence, and Wallet Relationship Graph read live APIs. The graph is interactive: operators can select nodes or edges and filter by confidence tier. Missing reputation stays `unscored`. Empty graphs stay empty.

## Phase 6 readiness

Phase 6 should build the Market & Strategy Engine on reconstructed HTIS wallets and WIE relationship evidence. WIE continues to refuse identity attribution without reliable public evidence.
