# MTIP architecture — Phase 3

## Purpose

Phase 3 adds the Meme Coin Intelligence Engine on top of Phase 2 ingestion. MCIE discovers live tokens and assesses security with fail-closed screening. Wallet reconstruction, execution, and Grok agents remain unimplemented. Empty, `unavailable`, `unverified`, or `unknown` fields mean the source did not return a verified value.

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
              ┌─────────────┴──┐   ┌───┴──────────────┐
              │ Ingestion      │   │ MCIE worker      │
              │ worker         │   │ discovery/screen │
              └────────────────┘   └──────────────────┘
```

Docker Compose starts TimescaleDB, Redis, Redpanda, the API, the ingestion worker, the MCIE worker, and the terminal.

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
| `workers/` | Ingestion and MCIE processes with heartbeat and graceful shutdown |
| `db/` | Async SQLAlchemy models, sessions, seeds, bootstrap |
| `cache/` | Redis client and idempotency keys |
| `events/` | Envelope contract, retry/backoff, Kafka bus, DLQ |
| `security/` | Argon2 passwords, JWT, RBAC, audit hash chain, signer isolation |
| `integrations/grok/` | Official xAI client boundary; unused until Phase 7 |

## MCIE discovery

The MCIE worker reads ingested Solana tokens, pairs, pools, and launches, then records idempotent discovery signals for:

- newly seen tokens and trading pairs
- new liquidity pools
- token launches
- liquidity additions and removals
- early trading activity
- volume acceleration
- unusual buying or selling
- narrative tags
- Pump.fun / Bonk.fun migration onto Raydium, Meteora, Orca, or Jupiter

Launchpad and DEX names are registered through modular adapter hooks so additional venues can be added without changing the screening core.

## Security intelligence

Each assessment records independent checks:

- mint and freeze authority from the parsed mint account
- Token-2022 extensions and suspicious permissions
- holder concentration from on-chain accounts, excluding verified infrastructure, program, AMM, bonding-curve, and pool addresses
- LP lock or burn from on-chain LP mint state; Pump.fun bonding-curve launches are `not_applicable` only after the curve account is observed
- developer history from the identified creator plus a RugCheck report
- bundled-launch and sniper analysis from the oldest reachable signatures
- wash-trading heuristics from live pair buy/sell counts
- insider allocation from RugCheck / Jupiter audit fields
- sellability from a live Jupiter sell quote
- corroboration from RugCheck and GoPlus; Solscan and Bubblemaps only when configured

Public Solana `getTokenLargestAccounts` is often rate-limited. MCIE then falls back to a bounded `getProgramAccounts` mint scan. If that scan is refused, truncated, or cannot resolve owners, holder concentration stays `unverified`.

## Screening

Default gates, persisted in `mcie_screening_config` and seeded from environment:

- top 10 holders below 25%, excluding verified infrastructure
- minimum $40,000 volume over the previous 60 minutes
- mint and freeze authorities revoked where applicable
- LP lock or burn independently verified where applicable
- developer wallet checked against historical malicious activity
- bundled launches identified and evaluated
- sellability, suspicious permissions, snipers, wash trading, and insider allocation verified

`PASS` requires every required check to be `verified` and within thresholds. A verified failure is `REJECT`. Any required `unverified` or `unknown` check is `QUARANTINE`. `not_applicable` skips a gate only when the property does not apply, such as LP lock on an independently observed Pump.fun bonding curve.

## Database

PostgreSQL 16 with TimescaleDB stores the canonical ledger and reference data.

Section 5 entities remain unchanged. Phase 2 supporting tables: `ingestion_checkpoints`, `adapter_health_snapshots`. Phase 3 tables: `mcie_screening_config`, `token_intelligence_reports`, `discovery_signals`.

Unverifiable security properties stay `NULL`, `unverified`, or `unknown`. The schema never defaults mint/freeze revocation or LP lock to safe.

## Event contract

Every message is an `EventEnvelope`. MCIE publishes `mcie.token.assessed`, `mcie.screening.blocked`, and `mcie.discovery.signal`. Publication retries with exponential backoff and jitter. Exhausted failures go to `mtip.dlq`.

## Frontend

Overview, Live Token Scanner, New Token Launches, Token Security Intelligence, and System Configuration read live MCIE and ingestion APIs. Missing values render as `unavailable` or `unverified`. PnL is still omitted.

## Phase 4 readiness

Phase 4 should reconstruct trader wallets from the same live ledger. It must not treat quarantined or unverified MCIE tokens as screened-safe.
