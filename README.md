# MTIP — Meme Trader Intelligence Platform

Institutional-grade, multi-chain cryptocurrency intelligence and autonomous trading platform.

This repository currently contains **Phase 5: WIE wallet clustering and relationship graphs**. Later phases add strategy research, six-agent orchestration, risk, execution, and live trading. The platform never fabricates market data, wallet performance, graph edges, agent outputs, security verdicts, or PnL.

## What Phase 5 delivers

- Deterministic wallet clustering and connected-component detection over ingested transactions and HTIS wallet records
- Common funding-source detection, including direct and multi-hop SOL, native, and stablecoin provenance
- Shared transaction-pattern and temporal co-execution analysis
- Wallet interaction graphs and wallet-to-token relationship mapping
- Developer-to-insider, early-buyer, coordinated-trading, and repeated-launch relationship detection
- Wallet reputation scoring and behavioral fingerprints from observed history
- Every cluster and edge stores verified, probable, or weak confidence plus supporting evidence
- Persistence in PostgreSQL/TimescaleDB and typed WIE events on Redpanda
- Terminal sections for Wallet Relationship Graph and Wallet Intelligence wired to live WIE APIs

Truncated transaction payloads stay unused. Missing hops, holders, or identities are never invented. Graph correlation is never treated as real-world identity attribution.

Phase 1–4 foundations remain in place: FastAPI, TimescaleDB schema, Redis, Redpanda, RBAC, audit trail, multi-chain adapters, MCIE fail-closed screening, HTIS reconstruction, and the 21-section terminal.

## Repository layout

```
backend/                 FastAPI service, ingestion/MCIE/HTIS/WIE workers, Alembic migrations, tests
frontend/                Next.js App Router trading terminal
docs/architecture.md     System layout, env vars, Phase 6 readiness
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
| HTIS       | `/api/v1/htis/status`        |
| WIE        | `/api/v1/wie/status`         |

The backend container applies Alembic migrations on startup. The ingestion worker writes live provider data. The MCIE worker assesses ingested Solana tokens. The HTIS worker reconstructs wallets. The WIE worker builds clusters and relationship graphs from stored chain evidence.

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
python -m mtip.workers.htis
python -m mtip.workers.wie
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
- HTIS reconstruction bounds: history days, signature pages, and per-cycle wallet/transaction caps
- WIE cycle bounds: transaction, launch, and holder limits
- Optional paid keys: Helius, QuickNode, Triton, Birdeye, Bitquery, GoldRush, Toncenter, TronGrid, RugCheck, GoPlus, Solscan, Bubblemaps
- Risk defaults
- Optional `MTIP_XAI_API_KEY` (unused until Phase 7)

Public Solana RPC rate limits mean ingestion and HTIS store a bounded window of full transaction payloads. WIE ignores truncated payloads rather than inferring missing transfers. Optional Helius, QuickNode, or Triton endpoints increase historical coverage when configured.

Never put private keys or seed phrases in environment files consumed by the API or agents. Signing stays in the isolated signer process introduced in Phase 8.

## Migrations

```bash
cd backend
alembic upgrade head
alembic downgrade -1
```

Revision `0005_phase5_wie` extends `wallets`, `wallet_clusters`, and `wallet_cluster_members` and adds `wallet_funding_paths` and `wallet_token_links`.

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

## Phase 6 readiness

Phase 6 implements the Market & Strategy Engine. WIE continues to distinguish verified, probable, and weak relationships and never claims real-world identity from graph correlation alone.

## Specifications

- `docs/specs/mtip-master-build-prompt.txt`
- `docs/specs/mtip-grok-ai-integration.txt`
