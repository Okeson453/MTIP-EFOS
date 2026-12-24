# MTIP — Meme Trader Intelligence Platform

Institutional-grade, multi-chain cryptocurrency intelligence and autonomous trading platform.

This repository currently contains **Phase 4: HTIS trader intelligence and historical wallet reconstruction**. Later phases add wallet relationship graphs, six-agent orchestration, risk, execution, and live trading. The platform never fabricates market data, wallet performance, agent outputs, security verdicts, or PnL.

## What Phase 4 delivers

- Automatic wallet discovery from ingested launches, holders, and ledger wallets, plus manual registration, bulk import, monitoring, watchlists, and tagging
- Historical reconstruction of up to 90 days of public Solana activity where provider data permits
- FIFO / lot-accurate entry and exit accounting with fees, failed transactions, inventory gaps, and incomplete-history flags
- Deterministic performance metrics: win rate, average and median ROI, realized PnL, profit factor, drawdown, Sharpe/Sortino, hold duration, early-entry accuracy, exit efficiency, and consistency
- Classification into all 11 HTIS categories. A wallet is never marked profitable from unrealized gains alone
- Persistence in PostgreSQL/TimescaleDB and typed HTIS events on Redpanda
- Terminal sections for Smart-Money Tracker, Wallet Intelligence, and Trader Rankings wired to live HTIS APIs

Missing signatures, prices, or inventory stay `unavailable` or `incomplete`. The reconstructor never invents fills or historical marks.

Phase 1–3 foundations remain in place: FastAPI, TimescaleDB schema, Redis, Redpanda, RBAC, audit trail, multi-chain adapters, MCIE fail-closed screening, and the 21-section terminal.

## Repository layout

```
backend/                 FastAPI service, ingestion/MCIE/HTIS workers, Alembic migrations, tests
frontend/                Next.js App Router trading terminal
docs/architecture.md     System layout, env vars, Phase 5 readiness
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

The backend container applies Alembic migrations on startup. The ingestion worker writes live provider data. The MCIE worker assesses ingested Solana tokens. The HTIS worker reconstructs discovered and registered wallets from public chain history.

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
- Optional paid keys: Helius, QuickNode, Triton, Birdeye, Bitquery, GoldRush, Toncenter, TronGrid, RugCheck, GoPlus, Solscan, Bubblemaps
- Risk defaults
- Optional `MTIP_XAI_API_KEY` (unused until Phase 7)

Public Solana RPC rate limits mean a reconstruction cycle fetches a bounded signature and transaction window. If the 90-day walk cannot finish, the wallet is stored as incomplete. Optional Helius, QuickNode, or Triton endpoints increase historical coverage when configured.

Never put private keys or seed phrases in environment files consumed by the API or agents. Signing stays in the isolated signer process introduced in Phase 8.

## Migrations

```bash
cd backend
alembic upgrade head
alembic downgrade -1
```

Revision `0004_phase4_htis` extends `wallets` and `wallet_performance` and adds `wallet_watchlists`, `wallet_watchlist_members`, and `htis_reconstruction_jobs`.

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

## Phase 5 readiness

Phase 5 implements WIE wallet clustering and relationship graphs from reconstructed HTIS wallets and live chain evidence. Relationship strength stays verified, probable, or weak. HTIS continues to refuse unrealized-only profitability.

## Specifications

- `docs/specs/mtip-master-build-prompt.txt`
- `docs/specs/mtip-grok-ai-integration.txt`
