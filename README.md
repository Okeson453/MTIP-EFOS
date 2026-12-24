# MTIP — Meme Trader Intelligence Platform

Institutional-grade, multi-chain cryptocurrency intelligence and autonomous trading platform.

This repository currently contains **Phase 1: Core architecture, database and infrastructure**. Later phases add blockchain ingestion, intelligence engines, six-agent orchestration, risk, execution, and live trading. Phase 1 does not fabricate market data, wallet performance, agent outputs, or PnL.

## What Phase 1 delivers

- Modular monorepo ready for all ten subsystems (MCIE, HTIS, WIE, MSE, MAE, RME, HRE, MLE, TAE, AAL)
- FastAPI backend with validated settings, JSON logging, Prometheus metrics, `/health`, `/ready`, RBAC, and a tamper-evident audit trail
- Redis cache/idempotency client and a Redpanda/Kafka-compatible event bus with typed envelopes, retries, and a dead-letter topic
- PostgreSQL + TimescaleDB schema for all 30 Section 5 entities, Alembic migrations, hypertables, retention policies, and chain seed data
- Next.js institutional terminal covering the 21 navigation sections, wired to live backend health
- Docker Compose stack for TimescaleDB, Redis, Redpanda, the API, and the terminal
- Signing isolation: private keys and seed phrases never enter AI, agent, or Grok layers

## Repository layout

```
backend/                 FastAPI service, Alembic migrations, tests
frontend/                Next.js App Router trading terminal
docs/architecture.md     System layout, env vars, Phase 2 readiness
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

| Service   | URL                          |
|-----------|------------------------------|
| Terminal  | http://localhost:3000        |
| API       | http://localhost:8000        |
| Health    | http://localhost:8000/health |
| Readiness | http://localhost:8000/ready  |
| Metrics   | http://localhost:8000/metrics|
| OpenAPI   | http://localhost:8000/docs   |

The backend container applies Alembic migrations on startup.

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
- Risk and screening defaults
- Optional `MTIP_XAI_API_KEY` (unused until Phase 7)

Never put private keys or seed phrases in environment files consumed by the API or agents. Signing stays in the isolated signer process introduced in Phase 8.

## Migrations

```bash
cd backend
alembic upgrade head
alembic downgrade -1
```

The initial revision creates the normalized schema, converts time-series tables to Timescale hypertables, applies compression and retention policies, and seeds supported chains plus RBAC roles.

## Verification

```bash
make backend-install
make frontend-install
make lint
make typecheck
make test
docker compose config
```

Integration tests expect TimescaleDB, Redis, and Redpanda on localhost. Start them with `docker compose up -d postgres redis redpanda` and apply migrations first.

## Phase 2 readiness

Phase 2 implements blockchain ingestion and multi-chain adapters. The following are already in place:

- Chain registry with Solana marked as production priority
- Adapter protocol and family packages (`solana`, `evm`, `nonevm`)
- Canonical transaction ledger constraints
- Event bus topics, correlation IDs, and idempotency keys
- Empty terminal sections that will bind to real ingestion APIs

Do not skip phases or substitute mock market data for provider integrations.

## Specifications

- `docs/specs/mtip-master-build-prompt.txt`
- `docs/specs/mtip-grok-ai-integration.txt`
