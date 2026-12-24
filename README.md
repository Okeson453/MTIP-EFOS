# MTIP — Meme Trader Intelligence Platform

Institutional-grade, multi-chain cryptocurrency intelligence and autonomous trading platform.

This repository currently contains **Phase 15: Live autonomous trading deployment**. Paper mode remains the safe default. Live broadcast stays fail-closed until the owner completes MFA, wallet authorization, and the readiness gate. The platform never fabricates market data, wallet performance, graph edges, strategy results, agent outputs, security verdicts, exposure, PnL, signed transactions, historical prices, backtest results, paper fills, shadow PnL, on-chain fills, live keys, or Telegram delivery receipts.

## What Phase 15 delivers

- Explicit live-readiness gate and owner activation ceremony with MFA confirmation
- TOTP MFA, encrypted credential vault, secrets rotation, withdrawal restrictions, and treasury separation
- Production Compose, overnight reconciliation, DLQ inspection/replay, RPC failover status, and automatic resumption after restart
- Terminal surfaces for live readiness, security hardening, treasury policy, and production deployment status
- Platform version `1.0.0`. Fresh deployments stay in paper mode and never invent live keys or fills

## What Phase 14 delivers

- End-to-end pipeline tests from token discovery through MCIE, HTIS, WIE, MSE, MAE fallback, RME, HRE, MLE, TAE, and AAL
- Isolated paper-trading validation against persisted prices, with fees, slippage, delay, stop-loss, trailing-stop, and live-book isolation
- Idempotency, replay protection, emergency suspension, and container-restart persistence checks
- Headless browser journeys across the operator terminal, including audit-chain verification
- Live broadcast remains blocked in paper mode. Paper and simulated fills are never presented as on-chain trades

## What Phase 13 delivers

- All 21 specified terminal sections, plus Performance Analytics and System Health, read live APIs
- Dashboard aggregation and a terminal-shell WebSocket for market activity, agent status, alerts, and health
- Multi-chain analytics with ingested token, pair, launch, volume, and liquidity counts
- Token, pair, and wallet drill-downs from scanner, launches, rankings, and alerts
- System Configuration with live operational mode, screening thresholds, and masked integration status
- Fail-closed empty, unconfigured, unavailable, and unverified states across the terminal

Missing prices, scores, rankings, PASS verdicts, fills, and PnL stay unavailable. Live, paper, shadow, simulated, and preview states stay labelled.

## What Phase 12 delivers

- Critical security, trading, agent, risk, and transaction alerts with deduplication, severity, acknowledgement, and resolution
- Real-time dashboard notifications and WebSocket snapshots with reconnect backoff
- Telegram delivery gated on `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`; missing credentials stay `unconfigured`
- Daily performance and weekly strategy reports from fail-closed TAE books
- SHA-256 hash-chained audit verification and worker heartbeat aggregation
- AAL worker, Alembic `0012`, `/api/v1/aal` APIs, and terminal Alerts, Audit, System Health, and Overview indicators

Missing Telegram credentials never produce a sent receipt. Reports keep live, paper, shadow, and simulated books separate and never invent PnL.

## What Phase 11 delivers

- Fail-closed portfolio accounting for total value, available capital, and invested capital
- Realized, unrealized, daily, weekly, monthly, and lifetime PnL on separate live, paper, shadow, and simulated books
- Win rate, profit factor, maximum drawdown, average trade duration, transaction costs, and slippage
- Strategy, wallet-following, chain, and MAE agent attribution from persisted ledgers
- TAE worker, Alembic `0011`, and `/api/v1/tae` APIs
- Terminal Performance Analytics, Portfolio Management, and Overview wired to live TAE data

Missing live capital or verified fills stay `unavailable`, `unconfigured`, or `insufficient_sample`. Paper, shadow, and simulated figures are never shown as live realized profit.

## What Phase 10 delivers

- Solana execution adapter with Jupiter quotes, venue probes, simulation, priority fees, and blockhash freshness
- Independent EVM adapters for Ethereum, BNB Chain, Base, Arbitrum, Polygon, Avalanche, and Optimism
- Sui, Aptos, TON, and Tron adapters that report readiness without fabricating unsupported swaps
- Live broadcasting blocked unless Mode 2, `MTIP_LIVE_TRADING_ENABLED`, owner activation, and a ready isolated signer are all present
- Orders, receipts, execution attempts, and EVM nonces persisted with idempotent processing
- Terminal Open Positions, Trade History, Portfolio Management, and Autonomous Trading wired to live MLE data

Paper, simulated, and blocked attempts are labeled and never shown as live on-chain fills. Missing quotes, balances, and PnL stay unavailable.

## What Phase 9 delivers

- Historical replay of persisted launches, prices, liquidity, and wallet activity
- Deterministic backtests of smart-money, independent, and hybrid strategies plus wallet-following simulations
- Fees, slippage, failed transactions, and execution delays on every simulation
- Point-in-time queries that block look-ahead bias, survivorship filters, and unrealistic fills
- Walk-forward validation, out-of-sample testing, Monte Carlo resampling of observed simulated trades, and six-regime reports
- Mode 1 paper trading against real ingested market data with independent paper accounting and RME checks
- Shadow portfolio that follows qualified wallets without risking capital
- Terminal Historical Backtesting and Paper Trading sections wired to live HRE data

Simulated, paper, and shadow figures are labeled explicitly and are never presented as actual realized live profit. Missing historical coverage is reported; synthetic candles are never shown as real market data.

Phase 1–12 foundations remain in place: FastAPI, TimescaleDB schema, Redis, Redpanda, RBAC, audit trail, multi-chain adapters, MCIE fail-closed screening, HTIS reconstruction, WIE graphs, MSE strategies, MAE orchestration, RME risk controls, isolated signing, MLE execution, TAE analytics, AAL alerts, and the trading terminal.

## Repository layout

```
backend/                 FastAPI service, ingestion/MCIE/HTIS/WIE/MSE/MAE/RME/HRE/MLE/TAE/AAL/signer workers, Alembic migrations, tests
frontend/                Next.js App Router trading terminal
docs/architecture.md     System layout, env vars, Phase 15 readiness
docs/deployment/         Production deployment runbook
docs/specs/              Master build prompt and Grok integration spec
docker-compose.yml       Local infrastructure and services
docker-compose.prod.yml  Production restart, resource, and health configuration
.env.example             Validated environment template
.env.production.example  Production environment template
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
| HRE        | `/api/v1/hre/status`         |
| MLE        | `/api/v1/mle/status`         |
| TAE        | `/api/v1/tae/status`         |
| AAL        | `/api/v1/aal/status`         |
| Dashboard  | `/api/v1/dashboard/status`   |

The backend container applies Alembic migrations on startup. The ingestion worker writes live provider data. The MCIE worker assesses ingested Solana tokens. The HTIS worker reconstructs wallets. The WIE worker builds clusters and relationship graphs from stored chain evidence. The MSE worker scores strategies. The MAE worker runs the six-agent handoff. The RME worker enforces deterministic risk checks. The HRE worker replays persisted history, runs paper trading, and updates the shadow portfolio. The TAE worker rolls up fail-closed analytics from persisted ledgers. The signer worker holds keys only when configured and never broadcasts mainnet transactions in this phase.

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
python -m mtip.workers.hre
python -m mtip.workers.mle
python -m mtip.workers.tae
python -m mtip.workers.aal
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
- HRE replay interval and per-cycle token limit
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

Revision `0009_phase9_hre` extends `historical_backtests` and `paper_trades` and adds `replay_runs`, `paper_accounts`, `shadow_portfolios`, and `shadow_trades`.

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

## Phase 15 readiness

Phase 15 delivers the live deployment layer, security hardening, and overnight reliability. Paper mode remains the default. Live signing and broadcasting stay blocked until the owner enrolls MFA, configures live capital, provisions a ready isolated signer, and completes the activation ceremony. See `docs/deployment/production-deployment-runbook.md`.

## Specifications

The authoritative build prompts live in `docs/specs/`.
