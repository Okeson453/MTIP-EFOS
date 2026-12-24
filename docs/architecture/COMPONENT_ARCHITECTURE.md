# Component architecture

## API

`backend/src/mtip/main.py` builds the FastAPI app, applies CORS, correlation-id, metrics, and rate-limit middleware, and mounts routers for health, system, chains, ledger, ingestion, market, MCIE, HTIS, WIE, MSE, MAE, RME, HRE, MLE, TAE, AAL, dashboard, deployment, security, and auth.

## Domain packages

| Package | Path | Role |
|---|---|---|
| chains | `backend/src/mtip/chains` | Independent adapters for 12 networks |
| providers | `backend/src/mtip/providers` | HTTP clients, retries, circuit breaking |
| ingestion | `backend/src/mtip/ingestion` | Poll, persist, checkpoint |
| mcie | `backend/src/mtip/mcie` | Security inspection and screening |
| htis | `backend/src/mtip/htis` | Reconstruction, classification, rankings |
| wie | `backend/src/mtip/wie` | Graph, clustering, funding paths |
| mse | `backend/src/mtip/mse` | Regime, strategies, scoring |
| mae | `backend/src/mtip/mae` | Agent prompts, fallback, orchestration |
| rme | `backend/src/mtip/rme` | Limits, checks, authorizations, mode |
| hre | `backend/src/mtip/hre` | Replay, backtest, paper, shadow |
| mle | `backend/src/mtip/mle` | Execution adapters and live gate |
| tae | `backend/src/mtip/tae` | FIFO lots and book analytics |
| aal | `backend/src/mtip/aal` | Alerts, Telegram, reports, monitoring |
| signer | `backend/src/mtip/signer` | Isolated signing service |
| security | `backend/src/mtip/security` | RBAC, JWT, MFA, audit chain |

## Terminal

`frontend/src/lib/nav.ts` defines the operator sections: Overview, Scanner, Launches, Security, Smart Money, Wallets, Graph, Rankings, Strategies, Autonomous Trading, Positions, History, Portfolio, Analytics, Risk, Backtesting, Paper Trading, Chains, Agents, Alerts, Audit, System Health, and Configuration.

## Persistence

SQLAlchemy models live under `backend/src/mtip/db/models`. Alembic revisions `0001` through `0013` evolve the schema. See [`docs/database/DATABASE_SCHEMA.md`](../database/DATABASE_SCHEMA.md).
