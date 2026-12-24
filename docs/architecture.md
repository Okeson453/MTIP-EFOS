# MTIP architecture — Phase 2

## Purpose

Phase 2 adds reliable blockchain ingestion and independent multi-chain adapters on top of the Phase 1 skeleton. Intelligence scoring, wallet reconstruction, execution, and Grok agents remain unimplemented. Empty or `unavailable` fields mean the provider did not return a verified value.

## Runtime topology

```
                 ┌─────────────────────┐
                 │  Next.js terminal   │
                 │  :3000              │
                 └──────────┬──────────┘
                            │ HTTP
                 ┌──────────▼──────────┐         ┌─────────────────────┐
                 │  FastAPI backend    │◄────────┤ Ingestion worker    │
                 │  :8000              │  Redis  │ checkpoints/events  │
                 └──┬───────┬───────┬──┘         └──────────┬──────────┘
                    │       │       │                       │
           ┌────────▼─┐ ┌───▼───┐ ┌─▼────────┐     public RPC / DEX APIs
           │Timescale │ │ Redis │ │ Redpanda │
           │Postgres  │ │       │ │  Kafka   │
           └──────────┘ └───────┘ └──────────┘
```

Docker Compose starts TimescaleDB, Redis, Redpanda, the API, the ingestion worker, and the terminal.

## Backend layout

`backend/src/mtip/` is a modular monolith:

| Package | Role |
|---------|------|
| `api/` | HTTP routes, auth dependencies, correlation IDs, metrics, rate limits |
| `config.py` | Pydantic settings, public RPC defaults, optional provider keys |
| `providers/` | HTTP client, Redis cache, rate limits, circuit breakers, RPC failover, integrity gate |
| `chains/` | Independent Solana, EVM, Sui, Aptos, TON, and Tron adapters |
| `ingestion/` | Persistence, idempotent event publication, one-cycle pipeline |
| `workers/` | Background ingestion process with heartbeat and graceful shutdown |
| `db/` | Async SQLAlchemy models, sessions, seeds, bootstrap |
| `cache/` | Redis client and idempotency keys |
| `events/` | Envelope contract, retry/backoff, Kafka bus, DLQ |
| `security/` | Argon2 passwords, JWT, RBAC, audit hash chain, signer isolation |
| `integrations/grok/` | Official xAI client boundary; unused until Phase 7 |

## Provider reliability

Every outbound call goes through `HttpProvider`:

1. Redis (or in-memory test) cache
2. Per-provider token-bucket rate limit
3. Circuit breaker
4. Exponential backoff with jitter
5. JSON-RPC multi-endpoint failover

Public defaults include Solana mainnet-beta plus PublicNode, EVM PublicNode endpoints, Jupiter lite API, DEX Screener, Pump.fun, Raydium, Orca, Meteora, Sui GraphQL, Aptos fullnode, Toncenter, and TronGrid. Paid keys are optional and never required for the public path.

If Solana RPC is down, both Jupiter and DEX Screener are down, or the worker heartbeat is stale, `market_data_reliable` and `new_trades_eligible` become false.

## Multi-chain adapters

Solana is the production-priority chain. Each network has its own adapter instance:

| Family | Networks | Transport |
|--------|----------|-----------|
| Solana | Solana | JSON-RPC + WebSocket slot subscribe |
| EVM | Ethereum, BNB, Base, Arbitrum, Polygon, Avalanche, Optimism | `eth_*` JSON-RPC, ERC-20 `eth_call` |
| Move | Sui (GraphQL; public JSON-RPC is deprecated), Aptos REST | chain-native APIs |
| TON | TON | toncenter HTTP |
| Tron | Tron | TronGrid HTTP |

Adapters do not share token-security assumptions. Solana mint/freeze flags are set only from on-chain mint accounts. EVM, Sui, Aptos, TON, and Tron leave those flags `NULL` until a chain-specific verifier exists.

## Ingestion

The worker:

1. Probes every adapter and stores health snapshots plus checkpoints
2. Discovers Solana tokens from Jupiter recent, Pump.fun currently-live, and Bonk.fun/Raydium LaunchLab
3. Resolves mint metadata on-chain
4. Ingests DEX Screener pairs and Raydium/Orca/Meteora pools
5. Persists a bounded set of pool transactions, wallets, and balances
6. Publishes typed idempotent events (`chain.token.discovered`, `chain.pair.discovered`, `chain.launch.discovered`, `chain.tx.ingested`, …)
7. Writes integrity state used by the API and terminal

Canonical transaction uniqueness remains `transaction_ledger_keys (chain_id, tx_hash)`.

## Database

PostgreSQL 16 with TimescaleDB stores the canonical ledger and reference data.

Section 5 entities remain unchanged. Phase 2 supporting tables: `ingestion_checkpoints`, `adapter_health_snapshots`.

Unverifiable security properties stay `NULL`. The schema never defaults mint/freeze revocation or LP lock to safe.

## Event contract

Every message is an `EventEnvelope`. Publication retries with exponential backoff and jitter. Exhausted failures go to `mtip.dlq`. Producers acquire Redis idempotency keys before publish.

## Frontend

Overview, Live Token Scanner, New Token Launches, and Multi-Chain Analytics read live API data. Missing prices render as `unavailable`. PnL is still omitted.

## Phase 3 readiness

Phase 3 should consume the ingested token, pair, pool, and launch records to implement MCIE discovery and security intelligence. It must not invent prices or treat unverified security fields as safe.
