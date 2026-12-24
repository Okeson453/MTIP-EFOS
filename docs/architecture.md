# MTIP architecture — Phase 1

## Purpose

Phase 1 establishes the production skeleton for MTIP: process layout, persistence, messaging, security boundaries, and the operator terminal. Intelligence, execution, and Grok agents are intentionally unimplemented. Empty states in the terminal and API are the truthful representation of that scope.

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
           └──────────┘ └───────┘ └──────────┘
```

Docker Compose starts all five processes with health checks, named volumes, and `unless-stopped` restart policy.

## Backend layout

`backend/src/mtip/` is a modular monolith:

| Package | Role |
|---------|------|
| `api/` | HTTP routes, auth dependencies, correlation IDs, metrics, rate limits |
| `config.py` | Pydantic settings with production and live-trading gates |
| `db/` | Async SQLAlchemy models, sessions, seeds, bootstrap |
| `cache/` | Redis client and idempotency keys |
| `events/` | Envelope contract, retry/backoff, Kafka bus, DLQ |
| `security/` | Argon2 passwords, JWT, RBAC, audit hash chain, signer isolation |
| `chains/` | Adapter protocol and Solana / EVM / non-EVM packages |
| `subsystems/` | Module boundaries for the ten engines |
| `integrations/grok/` | Official xAI client boundary; unused until Phase 7 |

## Ten subsystems

| Code | Name | Implementation phase |
|------|------|----------------------|
| MCIE | Meme Coin Intelligence Engine | 3 |
| HTIS | Human Trader Intelligence System | 4 |
| WIE | Wallet Intelligence Engine | 5 |
| MSE | Market & Strategy Engine | 6 |
| MAE | Six-agent orchestration | 7 |
| RME | Risk Management Engine | 8 |
| HRE | Historical Replay & Backtesting | 9 |
| MLE | Multi-Chain Liquidity & Execution | 10 |
| TAE | Trading Analytics Engine | 11 |
| AAL | Alerts, Audit & Logging | 12 (audit foundations in Phase 1) |

Mandatory agent handoff, encoded in the registry and tests:

`Scout → Filter → Analyst → Risk → Executor → Logger`

Logger also receives events from every agent. No agent may bypass Filter or Risk.

## Multi-chain adapters

Solana is the production-priority chain and is enabled in seed data. Ethereum, BNB Chain, Base, Arbitrum, Polygon, Avalanche, Optimism, Sui, Aptos, TON, and Tron are registered and disabled. Each family has its own package. Phase 2 implements RPC ingestion behind the `ChainAdapter` protocol.

## Database

PostgreSQL 16 with TimescaleDB stores the canonical ledger and reference data.

Section 5 entities:

`chains`, `tokens`, `trading_pairs`, `liquidity_pools`, `token_launches`, `wallets`, `wallet_clusters`, `wallet_relationships`, `traders`, `transactions`, `token_holders`, `historical_balances`, `wallet_performance`, `token_performance`, `trading_strategies`, `strategy_signals`, `agent_executions`, `agent_decisions`, `trade_proposals`, `orders`, `positions`, `portfolio_balances`, `risk_assessments`, `stop_loss_events`, `trailing_stop_events`, `transaction_receipts`, `historical_backtests`, `paper_trades`, `audit_events`, `notifications`.

Supporting tables: `users`, `roles`, `user_roles`, `api_keys`, `processed_events`, `outbox_events`, `transaction_ledger_keys`, `wallet_cluster_members`, `signing_key_refs`.

### Canonical transaction ledger

`transaction_ledger_keys` enforces `UNIQUE (chain_id, tx_hash)` independently of hypertable time partitioning. `transactions` is a hypertable on `block_time` and stores reconciliation fields (`chain_status`, `reconciled_at`, `ledger_version`). Balances are later reconciled against chain state; Phase 1 only provides the constraints.

### Hypertables and retention

| Table | Time column | Retention |
|-------|-------------|-----------|
| transactions | block_time | compressed after 30 days; ledger keys retained |
| historical_balances | as_of | 1825 days |
| token_performance | observed_at | 730 days |
| strategy_signals | emitted_at | 365 days |
| portfolio_balances | as_of | 1825 days |
| stop_loss_events | triggered_at | 1825 days |
| trailing_stop_events | occurred_at | 1825 days |
| audit_events | occurred_at | 2555 days |

Unverifiable security properties stay `NULL`. The schema never defaults mint/freeze revocation or LP lock to safe.

## Event contract

Every message is an `EventEnvelope`:

- `event_id`, `event_type`, `event_version`
- `occurred_at`, `correlation_id`, `causation_id`
- `idempotency_key`, `producer`, `payload`, `headers`

Publication retries with exponential backoff and jitter. Exhausted failures go to `mtip.dlq`. Consumers record `processed_events` and Redis idempotency keys to prevent duplicate side effects.

## Security boundaries

- Roles: `owner`, `operator`, `viewer`, `agent`, `signer`
- Agents have no `signing:sign` permission
- `signing_key_refs` stores public addresses and key IDs only
- Grok and agent payloads are rejected if they contain key-material fields
- Live trading cannot be enabled unless the isolated signer is enabled
- Audit events form a SHA-256 hash chain
- Passwords use Argon2id; API access uses JWT bearer tokens
- `/health`, `/ready`, and `/metrics` are unauthenticated; mutating routes require a principal

MFA, Telegram, and hardware-backed signing are later-phase work. The identity tables already include `mfa_enabled`.

## Observability

- Structured JSON logs via structlog, including correlation IDs
- Prometheus metrics for HTTP traffic, dependency readiness, events, DLQ, and audit writes
- `/health` is liveness; `/ready` requires database, Redis, and Kafka
- Grok and the signer are reported but not required for Phase 1 readiness

## Frontend

The Next.js App Router terminal implements the 21 Section 6 navigation items. Overview, chains, audit, settings, agents, and portfolio read live API data. Remaining sections show explicit empty states. The UI does not display placeholder prices, wallet scores, or PnL.

## Configuration

Copy `.env.example` to `.env`. Settings are validated at process start. Production rejects development secrets. `MTIP_TRADING_MODE=live` requires `MTIP_LIVE_TRADING_ENABLED=true` and `MTIP_SIGNER_ENABLED=true`.

## Operations

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f backend
```

Migrations run from `backend/docker-entrypoint.sh` before Uvicorn starts. Volumes persist Postgres, Redis AOF, and Redpanda data across restarts.

Backup (Phase 1 baseline):

```bash
docker compose exec postgres pg_dump -U mtip mtip > mtip.sql
```

Restore into a fresh volume only after stopping writers.

## Phase 2 readiness

Phase 2 should:

1. Implement `ChainAdapter` for Solana first, then additional families
2. Ingest blocks, transactions, token mints, pairs, and pools into the existing tables
3. Publish discovery events on the Phase 1 bus
4. Keep security properties unverified until independently checked

Phase 2 must not invent prices or wallet metrics when a provider call fails. If market data is unreliable, later phases stop opening positions; Phase 1 already exposes readiness so that gate can be enforced.
