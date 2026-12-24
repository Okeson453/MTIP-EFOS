# MTIP — Meme Trader Intelligence Platform

Institutional-grade, multi-chain cryptocurrency intelligence and autonomous trading platform.

This repository currently contains **Phase 2: Blockchain ingestion and multi-chain adapters**. Later phases add MCIE security intelligence, wallet reconstruction, six-agent orchestration, risk, execution, and live trading. The platform never fabricates market data, wallet performance, agent outputs, or PnL.

## What Phase 2 delivers

- Provider abstraction with Redis caching, multi-endpoint RPC failover, rate limits, exponential backoff, and circuit breakers
- Data-integrity health checks that mark market data unreliable and block new trade eligibility when feeds degrade
- Production-priority Solana adapter with RPC/WebSocket slot observation, mint metadata, balances, and transactions
- Launchpad and DEX venue ingestion for Pump.fun, Bonk.fun, Raydium, Meteora, Orca, and Jupiter, supplemented by DEX Screener
- Independent adapters for Ethereum, BNB Chain, Base, Arbitrum, Polygon, Avalanche, Optimism, Sui, Aptos, TON, and Tron
- Background ingestion worker with heartbeat monitoring, graceful shutdown, and persistent checkpoints
- API endpoints for adapter health, checkpoints, tokens, pairs, pools, launches, and integrity status
- Terminal sections for Overview, Live Token Scanner, New Token Launches, and Multi-Chain Analytics wired to live ingested data

Phase 1 foundations remain in place: FastAPI, TimescaleDB schema, Redis, Redpanda, RBAC, audit trail, and the 21-section terminal.

## Repository layout

```
backend/                 FastAPI service, ingestion worker, Alembic migrations, tests
frontend/                Next.js App Router trading terminal
docs/architecture.md     System layout, env vars, Phase 3 readiness
docs/specs/              Master build prompt and Grok integration spec
docker-compose.yml       Local infrastructure and services
.env.example             Validated environment template
```

## Prerequisites

- Docker and Docker Compose
- Python 3.12+
- Node.js 22+

## Local setup

```bash
cp .env.example .env
# Edit secrets in .env before any shared or production use.

docker compose up -d --build
```

Services:

| Service    | URL                          |
|------------|------------------------------|
| Terminal   | http://localhost:3000        |
| API        | http://localhost:8000        |
| Health     | http://localhost:8000/health |
| Readiness  | http://localhost:8000/ready  |
| Metrics    | http://localhost:8000/metrics|
| OpenAPI    | http://localhost:8000/docs   |
| Ingestion  | `/api/v1/ingestion/status`   |

The backend container applies Alembic migrations on startup. The ingestion worker starts after the API is healthy and writes only live provider data.

### Backend without Docker (API only)

Infrastructure must already be running.

```bash
cd backend
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
export MTIP_DATABASE_URL=postgresql+asyncpg://mtip:mtip_dev_password@localhost:5432/mtip
alembic upgrade head
uvicorn mtip.main:app --reload --port 8000
python -m mtip.workers.ingestion
```

### Frontend without Docker

```bash
cd frontend
npm install
npm run dev
```

## Environment variables

See `.env.example`. Required groups:

- `MTIP_DATABASE_URL`, `MTIP_REDIS_URL`, `MTIP_KAFKA_BOOTSTRAP_SERVERS`
- `MTIP_SECRET_KEY`, bootstrap owner credentials
- Public RPC and market-provider URLs (defaults work without keys)
- Optional paid keys: Helius, QuickNode, Triton, Birdeye, Bitquery, GoldRush, Toncenter, TronGrid
- Risk and screening defaults
- Optional `MTIP_XAI_API_KEY` (unused until Phase 7)

Never put private keys or seed phrases in environment files consumed by the API or agents. Signing stays in the isolated signer process introduced in Phase 8.

## Migrations

```bash
cd backend
alembic upgrade head
alembic downgrade -1
```

Revision `0002_phase2_ingestion` adds `ingestion_checkpoints` and `adapter_health_snapshots`.

## Verification

```bash
make backend-install
make frontend-install
make lint
make typecheck
make test
docker compose config
```

Integration tests expect TimescaleDB, Redis, and Redpanda on localhost. Live provider tests run only when `MTIP_LIVE_PROVIDER_TESTS=1`.

## Phase 3 readiness

Phase 3 implements MCIE token discovery and security intelligence on top of the Phase 2 ingestion feed. Unverified security fields remain `NULL`. If integrity checks fail, new trade eligibility stays blocked.

## Specifications

- `docs/specs/mtip-master-build-prompt.txt`
- `docs/specs/mtip-grok-ai-integration.txt`
