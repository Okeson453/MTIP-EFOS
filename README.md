# MTIP — Meme Trader Intelligence Platform

Institutional-grade, multi-chain cryptocurrency intelligence and autonomous trading platform.

This repository currently contains **Phase 8: RME risk management and isolated transaction signing**. Later phases add historical replay, execution, analytics, and live deployment. The platform never fabricates market data, wallet performance, graph edges, strategy results, agent outputs, security verdicts, exposure, PnL, or signed transactions.

## What Phase 8 delivers

- Independent deterministic Risk Management Engine, isolated from the six AI agents
- Pre-, during-, and post-execution checks for exposure, sizing, drawdown, daily loss, liquidity, correlation, slippage, stops, execution failure, strategy risk, chain limits, and market-data integrity
- Operational modes: paper trading (default), live autonomous trading (explicit owner activation), and emergency suspension
- Isolated signer process with Solana Ed25519 and EVM secp256k1 primitives, fail-closed when no live key is configured
- Persistence of risk assessments, stop-loss events, trailing-stop events, operational mode, authorizations, and signing attempts
- Terminal Risk Management, Overview, and Autonomous Trading wired to live RME data

AI agents never receive private keys, never size positions, and never bypass RME authorization. Missing capital, prices, or signer keys stay unavailable rather than invented.

Phase 1–7 foundations remain in place: FastAPI, TimescaleDB schema, Redis, Redpanda, RBAC, audit trail, multi-chain adapters, MCIE fail-closed screening, HTIS reconstruction, WIE graphs, MSE strategies, MAE orchestration, and the 21-section terminal.

## Repository layout

```
backend/                 FastAPI service, ingestion/MCIE/HTIS/WIE/MSE/MAE/RME/signer workers, Alembic migrations, tests
frontend/                Next.js App Router trading terminal
docs/architecture.md     System layout, env vars, Phase 8 readiness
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
| RME        | `/api/v1/rme/status`         |

The backend container applies Alembic migrations on startup. The ingestion worker writes live provider data. The MCIE worker assesses ingested Solana tokens. The HTIS worker reconstructs wallets. The WIE worker builds clusters and relationship graphs from stored chain evidence. The MSE worker scores strategies. The MAE worker runs the six-agent handoff. The RME worker enforces deterministic risk checks. The signer worker holds keys only when configured and never broadcasts mainnet transactions in this phase.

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
python -m mtip.workers.mae
python -m mtip.workers.rme
python -m mtip.workers.signer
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
- Risk defaults and optional `MTIP_PAPER_CAPITAL_USD`
- Optional `MTIP_XAI_API_KEY`
- Isolated signer settings. Leave `MTIP_SIGNER_SOLANA_KEY` and `MTIP_SIGNER_EVM_KEY` empty unless the signer process is intentionally enabled.

Public Solana RPC rate limits mean ingestion and HTIS store a bounded window of full transaction payloads. WIE ignores truncated payloads rather than inferring missing transfers. Optional Helius, QuickNode, or Triton endpoints increase historical coverage when configured.

Never put private keys or seed phrases in environment files consumed by the API or agents. Signing stays in the isolated signer process.

## Migrations

```bash
cd backend
alembic upgrade head
alembic downgrade -1
```

Revision `0008_phase8_rme` extends `risk_assessments` and adds `operational_mode_state`, `risk_config`, `risk_authorizations`, and `signing_attempts`.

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

## Phase 9 readiness

Phase 9 implements historical replay, backtesting, and shadow trading. RME continues to refuse fabricated exposure, unsigned live execution, and key material in agent payloads.

## Specifications

The authoritative build prompts live in `docs/specs/`.
