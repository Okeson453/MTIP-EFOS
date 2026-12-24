# MTIP — Meme Trader Intelligence Platform

Institutional-grade, multi-chain cryptocurrency intelligence and autonomous trading platform.

This repository currently contains **Phase 3: MCIE token discovery and security intelligence**. Later phases add wallet reconstruction, six-agent orchestration, risk, execution, and live trading. The platform never fabricates market data, wallet performance, agent outputs, security verdicts, or PnL.

## What Phase 3 delivers

- MCIE discovery processors over the Phase 2 ingestion feed and Redpanda event bus
- Detection of new tokens, pairs, pools, launches, liquidity changes, early trading, volume acceleration, unusual flow, narratives, and launchpad-to-DEX migration
- Fail-closed token security intelligence from Solana RPC mint/freeze/Token-2022 inspection, holder scans, LP lock/burn checks, Jupiter sell quotes, RugCheck, and GoPlus
- Optional keyed corroboration from Solscan and Bubblemaps when those credentials or endpoints are configured
- Configurable screening thresholds persisted in PostgreSQL, seeded from environment defaults
- Complete Token Intelligence records and typed MCIE events
- Terminal sections for Live Token Scanner, New Token Launches, and Token Security Intelligence wired to live MCIE data

Unverifiable security properties are stored as `unverified` or `unknown` and cannot pass strict screening gates.

Phase 1 and Phase 2 foundations remain in place: FastAPI, TimescaleDB schema, Redis, Redpanda, RBAC, audit trail, multi-chain adapters, and the 21-section terminal.

## Repository layout

```
backend/                 FastAPI service, ingestion worker, MCIE worker, Alembic migrations, tests
frontend/                Next.js App Router trading terminal
docs/architecture.md     System layout, env vars, Phase 4 readiness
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
| MCIE       | `/api/v1/mcie/status`        |

The backend container applies Alembic migrations on startup. The ingestion worker writes live provider data. The MCIE worker assesses ingested Solana tokens and writes only verified or explicitly unverified results.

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
python -m mtip.workers.mcie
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
- MCIE screening defaults and worker interval
- Optional paid keys: Helius, QuickNode, Triton, Birdeye, Bitquery, GoldRush, Toncenter, TronGrid, RugCheck, GoPlus, Solscan, Bubblemaps
- Risk defaults
- Optional `MTIP_XAI_API_KEY` (unused until Phase 7)

Public RugCheck and GoPlus endpoints work without keys. Solscan and Bubblemaps stay unused until a key or configured Bubblemaps base URL is present. Holder scans that public RPCs refuse remain unverified.

Never put private keys or seed phrases in environment files consumed by the API or agents. Signing stays in the isolated signer process introduced in Phase 8.

## Migrations

```bash
cd backend
alembic upgrade head
alembic downgrade -1
```

Revision `0003_phase3_mcie` adds `mcie_screening_config`, `token_intelligence_reports`, and `discovery_signals`.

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

## Phase 4 readiness

Phase 4 implements HTIS trader intelligence and historical wallet reconstruction. MCIE screening remains fail-closed: unverified security properties never become trade-eligible solely because a later subsystem wants a candidate.

## Specifications

- `docs/specs/mtip-master-build-prompt.txt`
- `docs/specs/mtip-grok-ai-integration.txt`
