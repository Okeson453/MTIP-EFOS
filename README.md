# MTIP — Meme Trader Intelligence Platform

Institutional-grade, multi-chain cryptocurrency intelligence and autonomous trading platform.

This repository currently contains **Phase 7: MAE six-agent autonomous orchestration**. Later phases add deterministic risk enforcement, signing, execution, and live trading. The platform never fabricates market data, wallet performance, graph edges, strategy results, agent outputs, security verdicts, or PnL.

## What Phase 7 delivers

- Scout, Filter, Analyst, Risk, Executor, and Logger with dedicated instructions, permissions, and strict JSON schemas
- Official xAI Grok client with model selection, fallback, structured outputs, tool calling, retries, rate limits, and cost/token telemetry
- Prompt-injection wrapping for untrusted token metadata, social posts, and wallet labels
- Deterministic fallback when `MTIP_XAI_API_KEY` is unset or xAI is unavailable
- Suspended new trade proposals whenever required intelligence or risk authorization is missing
- Persistence of executions, decisions, heartbeats, cache, proposals, and audit records
- Terminal Agent Monitoring and Overview wired to live MAE state

Filter never bypasses MCIE. Executor never signs transactions or holds keys. Risk remains advisory until Phase 8 RME enforcement. Missing Grok output is never replaced with a fabricated decision.

Phase 1–6 foundations remain in place: FastAPI, TimescaleDB schema, Redis, Redpanda, RBAC, audit trail, multi-chain adapters, MCIE fail-closed screening, HTIS reconstruction, WIE graphs, MSE strategies, and the 21-section terminal.

## Repository layout

```
backend/                 FastAPI service, ingestion/MCIE/HTIS/WIE/MSE/MAE workers, Alembic migrations, tests
frontend/                Next.js App Router trading terminal
docs/architecture.md     System layout, env vars, Phase 7 readiness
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
| MSE        | `/api/v1/mse/status`         |
| MAE        | `/api/v1/mae/status`         |

The backend container applies Alembic migrations on startup. The ingestion worker writes live provider data. The MCIE worker assesses ingested Solana tokens. The HTIS worker reconstructs wallets. The WIE worker builds clusters and relationship graphs from stored chain evidence. The MSE worker scores strategies. The MAE worker runs the six-agent handoff.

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
python -m mtip.workers.mse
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
- MSE evaluation interval and per-cycle token limit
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

Revision `0006_phase6_mse` extends `trading_strategies` and `token_intelligence_reports` and adds `market_regime_snapshots` and `opportunity_score_history`.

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

## Phase 8 readiness

Phase 8 implements deterministic risk management and isolated signing. MAE continues to refuse fabricated decisions, unsigned execution, and key material in agent payloads.

## Specifications

- `docs/specs/mtip-master-build-prompt.txt`
- `docs/specs/mtip-grok-ai-integration.txt`
