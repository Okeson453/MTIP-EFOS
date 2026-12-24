# System architecture

MTIP is a modular monolith. One FastAPI process serves the HTTP and WebSocket API. Independent workers own ingestion, intelligence, risk, research, execution, analytics, alerts, deployment, and signing. Shared state lives in TimescaleDB/PostgreSQL, Redis, and Redpanda.

## Runtime

| Process | Responsibility |
|---|---|
| `backend` | FastAPI API, auth, reads, owner mutations |
| `frontend` | Next.js operator terminal |
| `ingestion` | Chain and market provider polling |
| `mcie` | Token security screening |
| `htis` | Wallet reconstruction |
| `wie` | Clustering and graphs |
| `mse` | Strategies, regime, opportunity scores |
| `mae` | Six-agent orchestration |
| `rme` | Deterministic risk and mode control |
| `hre` | Replay, backtests, paper, shadow |
| `mle` | Quotes, simulation, gated execution |
| `tae` | Fail-closed analytics |
| `aal` | Alerts, reports, monitoring |
| `deployment` | Readiness, DLQ, reconciliation, RPC status |
| `signer` | Isolated key holder; disabled by default |
| `postgres` | TimescaleDB / PostgreSQL 16 |
| `redis` | Heartbeats, rate limits, signer readiness |
| `redpanda` | Event bus |

Compose files: `docker-compose.yml` for local use and `docker-compose.prod.yml` for production restart, resource, and health settings.

## Control planes

1. **Observation.** Ingestion persists tokens, pairs, pools, launches, transactions, and checkpoints.
2. **Intelligence.** MCIE, HTIS, WIE, and MSE write fail-closed assessments.
3. **Decision.** MAE proposes or suspends. RME authorizes independently.
4. **Execution.** Paper fills stay on the paper ledger. Live broadcast requires the live gate.
5. **Accounting and oversight.** TAE, AAL, and the audit chain record outcomes without inventing missing values.

## Fail-closed contract

Missing prices, scores, PASS verdicts, fills, PnL, signatures, and Telegram receipts stay unavailable, unverified, unconfigured, or `insufficient_sample`. Live, paper, shadow, simulated, and preview states stay labelled.

## Current operating mode

The verified stack runs in paper mode with `MTIP_LIVE_TRADING_ENABLED=false` and the signer disabled. See [`docs/verification/final-platform-acceptance-report.md`](../verification/final-platform-acceptance-report.md).
