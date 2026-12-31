# MTIP — Meme Trader Intelligence Platform

MTIP is a multi-chain cryptocurrency intelligence and trading platform. It discovers tokens, verifies security, reconstructs wallet history, scores opportunities, and runs paper trading against persisted market data. Paper mode is the safe default. Live signing and broadcasting stay fail-closed.

Version `1.0.0` implements Phases 1–15. The latest full-system audit is [`docs/verification/final-platform-acceptance-report.md`](docs/verification/final-platform-acceptance-report.md). That audit decision is **NOT YET ACCEPTED — BLOCKED / PARTIAL**: 14 criteria passed, 4 are partial, and 2 are blocked. This README describes implemented behavior and current maturity. It does not treat blocked, partial, reachability-only, or unconfigured capabilities as production ready.

The platform never fabricates market data, wallet performance, graph edges, strategy results, agent outputs, security verdicts, exposure, PnL, signed transactions, historical prices, backtest results, paper fills, shadow PnL, on-chain fills, live keys, or Telegram delivery receipts.

## Vision and objectives

MTIP exists to give an operator a fail-closed view of meme-token markets and a controlled path from research to paper trading, with live execution remaining gated.

Objectives:

- Ingest real chain and market observations and persist them with provenance
- Reject or quarantine tokens whose security properties are failed or unverified
- Reconstruct wallet performance from realized, fee-aware history
- Score opportunities only when required evidence is present
- Keep agents, risk, and signing independent
- Account for live, paper, shadow, and simulated books separately
- Keep live broadcast blocked until owner MFA, readiness, and a ready isolated signer are all present

## Core capabilities

- Multi-chain ingestion with independent adapters
- MCIE token security screening
- HTIS wallet reconstruction and smart-money classification
- WIE clustering and relationship graphs without identity attribution
- MSE regime detection and fail-closed opportunity scoring
- MAE six-agent orchestration with Grok when configured, otherwise deterministic fallback
- RME deterministic risk authorization
- HRE historical replay, backtesting, paper trading, and shadow portfolio
- MLE execution adapters with gated broadcast
- TAE fail-closed analytics
- AAL alerts, reports, monitoring, and SHA-256 audit verification
- Next.js operator terminal
- Phase 15 MFA, vault, live-readiness gate, DLQ, and reconciliation

## Key features and modules

| Module | Role | Current maturity |
|---|---|---|
| MCIE | Token discovery, launch monitoring, security intelligence | Operational |
| HTIS | Historical wallet reconstruction and rankings | Operational |
| WIE | Clusters, funding paths, relationship graphs | Operational |
| MSE | Smart-money, independent, and hybrid strategies | Operational |
| MAE | Six-agent handoff | Partial: fallback is operational; live Grok is unconfigured |
| RME | Independent risk limits, stops, emergency suspension | Operational |
| HRE | Replay, backtests, paper, shadow | Paper operational; closed-trade backtests partial |
| MLE | Quotes, simulation, gated execution | Solana + 7 EVM adapters implemented; live broadcast blocked |
| TAE | Portfolio and PnL analytics | Paper PnL operational; live PnL unavailable |
| AAL | Alerts, audit, heartbeats, optional Telegram | Monitoring operational; Telegram unconfigured |
| Specialists | Fifteen coordinated intelligence capabilities | Integrated; social engagement and live execution remain partial |
| Copy trading | Wallet qualification and follower execution | Paper path implemented; live copy execution blocked |
| Profit capture | Adaptive exits and capital recycling | Quote-driven decisions; live exit execution blocked |

## System architecture

MTIP is a modular monolith. The FastAPI API and independent workers share TimescaleDB, Redis, and Redpanda. The Next.js terminal reads live APIs. Private keys stay in the isolated signer process.

```mermaid
flowchart TB
  Terminal["Next.js terminal :3000"]
  API["FastAPI API :8000"]
  PG[("TimescaleDB / PostgreSQL 16")]
  Redis[("Redis 7")]
  Bus["Redpanda"]
  Signer["Isolated signer"]
  Providers["Public RPC and market providers"]

  Terminal --> API
  API --> PG
  API --> Redis
  API --> Bus

  subgraph workers["Workers"]
    Ingestion
    MCIE
    HTIS
    WIE
    MSE
    MAE
    RME
    HRE
    MLE
    TAE
    AAL
    Deployment
  end

  Ingestion --> Providers
  workers --> PG
  workers --> Redis
  workers --> Bus
  MLE --> Signer
  MAE --> RME
  RME --> MLE
```

Further design notes:

Phase 0 trading-upgrade audit: [repository audit](docs/audits/PHASE_0_REPOSITORY_AUDIT.md), [capability matrix](docs/audits/PHASE_0_CAPABILITY_MATRIX.md), [security](docs/audits/PHASE_0_SECURITY_REPORT.md), [performance](docs/audits/PHASE_0_PERFORMANCE_REPORT.md), [implementation plan](docs/audits/PHASE_0_IMPLEMENTATION_PLAN.md).

Pump.fun intelligence: [docs/blockchain/PUMPFUN.md](docs/blockchain/PUMPFUN.md).

EOIU reports: [repository audit](docs/audits/eoiu-phase-1-repository-audit.md), [capability gap matrix](docs/audits/eoiu-capability-gap-matrix.md), [Phase 2](docs/audits/eoiu-phase-2-implementation-report.md), [Phase 3](docs/audits/eoiu-phase-3-implementation-report.md), [Phase 4](docs/audits/eoiu-phase-4-implementation-report.md), [Phase 5](docs/audits/eoiu-phase-5-implementation-report.md), [Phase 6](docs/audits/eoiu-phase-6-implementation-report.md), [Phase 7](docs/audits/eoiu-phase-7-implementation-report.md), [Phase 8](docs/audits/eoiu-phase-8-implementation-report.md), [Phase 9](docs/audits/eoiu-phase-9-implementation-report.md), [Phase 10](docs/audits/eoiu-phase-10-implementation-report.md).

- [System architecture](docs/architecture/SYSTEM_ARCHITECTURE.md)
- [Component architecture](docs/architecture/COMPONENT_ARCHITECTURE.md)
- [Data flow](docs/architecture/DATA_FLOW.md)
- Compatibility overview: [docs/architecture.md](docs/architecture.md)

## Technology stack

| Layer | Technology |
|---|---|
| API | Python 3.12, FastAPI, SQLAlchemy 2 async, Alembic |
| Data | PostgreSQL 16 with TimescaleDB, Redis 7, Redpanda |
| Workers | Ingestion, MCIE, HTIS, WIE, MSE, MAE, RME, HRE, MLE, TAE, AAL, deployment, signer |
| Terminal | Next.js 15, React 19, TypeScript |
| Runtime | Docker Compose |
| Quality | Ruff, mypy, pytest, ESLint, `tsc`, Node test runner, Playwright |

## Multi-chain support and adapter architecture

Every listed network has an independent chain adapter. Solana is the production-priority ingestion path.

| Chain | Family | Execution adapter | Current status |
|---|---|---|---|
| Solana | Solana | `execution_supported=true` | Quotes, simulation, and gated execution path implemented. Live broadcast is currently blocked. |
| Ethereum, BNB Chain, Base, Arbitrum, Polygon, Avalanche, Optimism | EVM | `execution_supported=true` | Independent routers and fees. Live broadcast is currently blocked. |
| Sui, Aptos, TON, Tron | Move / TON / Tron | `execution_supported=false` | Reachability-only. Quotes and swaps are not implemented and are never fabricated. |

See [docs/blockchain/CHAIN_ADAPTERS.md](docs/blockchain/CHAIN_ADAPTERS.md).

## Six-agent orchestration

MAE runs Scout → Filter → Analyst → Risk → Executor → Logger.

- Classifier agents: Scout, Logger. Configured model: `grok-3-mini`
- Reasoning agents: Filter, Analyst, Risk, Executor. Configured model: `grok-4`
- Forbidden agent permissions: `sign_transaction`, `hold_private_key`, `bypass_mcie`, `bypass_risk`

When `MTIP_XAI_API_KEY` is unset, runtime status is `degraded_no_xai_key`. Deterministic fallback continues monitoring, applies the MCIE verdict, and suspends new trade proposals. Fallback records are labelled fallback. They are not LLM responses. Live Grok calls have not been verified in the current environment.

See [docs/agents/ORCHESTRATION.md](docs/agents/ORCHESTRATION.md).

## Wallet intelligence and quantitative analysis

HTIS reconstructs wallets over a 90-day window and ranks them with realized PnL, win rate, profit factor, drawdown, Sharpe, sample size, and completeness. Smart-money classification requires complete history, realized profit, at least 5 priced trades, win rate ≥ 0.55, and profit factor ≥ 1.3. Unrealized gains never qualify a wallet.

WIE builds clusters and graphs from observed transfers, funding, and co-activity. Relationship strengths are `verified`, `probable`, or `weak`. `identity_attribution` stays false.

MSE scores opportunities only when integrity, MCIE pass, price, liquidity, and volume are present. Otherwise the score stays null and the opportunity stays `blocked`.

See [docs/trading/WALLET_INTELLIGENCE.md](docs/trading/WALLET_INTELLIGENCE.md) and [docs/trading/OPPORTUNITY_SCORING.md](docs/trading/OPPORTUNITY_SCORING.md).

## Risk governance

RME is deterministic and independent of agents. Default limits include 10% max position, −8% initial stop, trailing activation at +15%, 5% max daily loss, 150 bps max slippage, and 5 concurrent positions. Unconfigured paper capital blocks new entries. Authorizations expire after 300 seconds. Emergency suspension blocks new entries and broadcasts.

See [docs/trading/RISK_GOVERNANCE.md](docs/trading/RISK_GOVERNANCE.md).

## Backtesting and paper trading

HRE replays persisted launches, prices, liquidity, and wallet activity. Synthetic candles are never written as market data. Simulations apply 30 bps fees, a 15-second delay, and a 2% liquidity cap. Walk-forward uses 4 folds. Monte Carlo requires 10 closed simulated trades and 200 paths.

The latest acceptance snapshot recorded 14 backtests and **0 closed simulated trades** because point-in-time MCIE evidence was missing. Backtesting is therefore partial.

Paper trading uses real ingested prices, independent `paper_accounts` / `paper_trades`, RME checks, fees, slippage, delay, stop-loss, and trailing-stop exits. Paper fills stay labelled paper.

See [docs/trading/BACKTESTING.md](docs/trading/BACKTESTING.md) and [docs/trading/PAPER_TRADING.md](docs/trading/PAPER_TRADING.md).

## Execution architecture

MLE prepares quotes and simulations on Solana and the seven EVM adapters. Broadcast is allowed only when all of the following are true:

- Mode is `live`
- `MTIP_LIVE_TRADING_ENABLED=true`
- Isolated signer is enabled and Redis `mtip:signer:ready` is `ready`
- Mode is not `emergency_suspension`

The current stack remains in paper mode with the signer disabled. Live orders, receipts, and signing attempts remain empty. Real signing, broadcasting, and on-chain execution are blocked.

See [docs/architecture/EXECUTION_ARCHITECTURE.md](docs/architecture/EXECUTION_ARCHITECTURE.md).

## Position management and PnL accounting

Paper and live position management implement stop-loss and trailing-profit protection. A distinct take-profit exit is not implemented. Live position management is unproven because no live book exists.

TAE keeps live, paper, shadow, and simulated books separate. Paper realized PnL is fee-inclusive FIFO from the filled ledger. Missing capital, fills, or sample size stay `unavailable`, `unconfigured`, or `insufficient_sample`.

See [docs/trading/POSITION_MANAGEMENT.md](docs/trading/POSITION_MANAGEMENT.md) and [docs/trading/PNL_ACCOUNTING.md](docs/trading/PNL_ACCOUNTING.md).

## Security architecture

- JWT bearer authentication and RBAC roles: owner, operator, viewer, agent, signer
- Agents never receive signing permission
- TOTP MFA, encrypted vault, and withdrawal restrictions
- Isolated signer; API and agents never load private keys
- SHA-256 hash-chained audit trail serialized with `pg_advisory_xact_lock(1347269001)`
- Rate limiting and correlation IDs

See [docs/architecture/SECURITY_ARCHITECTURE.md](docs/architecture/SECURITY_ARCHITECTURE.md) and [SECURITY.md](SECURITY.md).

## Observability and monitoring

- `/health`, `/ready`, `/metrics`
- Worker Redis heartbeats
- `GET /api/v1/aal/health`
- `GET /api/v1/deployment/readiness`
- Dashboard WebSocket `/api/v1/dashboard/ws`
- Telegram delivery stays `unconfigured` until bot credentials exist

See [docs/operations/MONITORING.md](docs/operations/MONITORING.md).

## Repository structure

```
backend/                 FastAPI service, workers, Alembic, tests
frontend/                Next.js operator terminal
docs/architecture/       System, component, data-flow, agent, execution, security
docs/blockchain/         Adapters, ingestion, transactions, token security, RPC
docs/agents/             Catalog, handoffs, orchestration, recovery, provenance
docs/trading/            Wallet intelligence, scoring, research, risk, PnL
docs/api/                HTTP reference, authentication, error codes
docs/database/           Schema, dictionary, migrations, backup
docs/operations/         Deployment, environment, monitoring, incidents
docs/testing/            Testing guide
docs/audits/             Phase 0 baseline, EOIU reports, hygiene, remediation, and performance
docs/ui-redesign/        UI audit, endpoint matrix, screen register, redesign verification
docs/verification/       Phase and final acceptance reports
docs/deployment/         Production runbook
docs/specs/              Master build prompt and Grok integration spec
scripts/                 Verification, link check, secret scan
.github/                 CI, Dependabot, issue and pull-request templates
```

## Prerequisites

- Docker and Docker Compose
- Python 3.12+
- Node.js 22+
- Google Chrome, required by Playwright (`channel: "chrome"`)

## Installation

```bash
cp .env.example .env
# Replace every CHANGE_ME value before shared or production use.
make backend-install
make frontend-install
```

## Environment configuration

Copy [`.env.example`](.env.example) for local use and [`.env.production.example`](.env.production.example) for production. Every setting uses the `MTIP_` prefix except Compose Postgres variables, `NEXT_PUBLIC_API_URL`, `API_INTERNAL_URL`, and Telegram aliases `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID`.

Leave `MTIP_XAI_API_KEY`, signer keys, and Telegram credentials empty unless those integrations are intentionally enabled. Never place private keys or seed phrases in API, agent, or dashboard configuration.

Full reference: [docs/operations/ENVIRONMENT_VARIABLES.md](docs/operations/ENVIRONMENT_VARIABLES.md).

## Database setup and migrations

Compose starts TimescaleDB. The backend container runs `alembic upgrade head` on startup. Current head: `0013_phase15_deployment`.

```bash
make db-up
make migrate
```

Manual equivalent:

```bash
cd backend
. .venv/bin/activate
alembic upgrade head
```

See [docs/database/MIGRATIONS.md](docs/database/MIGRATIONS.md).

## Local development

Full stack:

```bash
docker compose up -d --build
```

| Service | URL |
|---|---|
| Terminal | http://localhost:3000 |
| API | http://localhost:8000 |
| Health | http://localhost:8000/health |
| Readiness | http://localhost:8000/ready |
| Metrics | http://localhost:8000/metrics |
| OpenAPI | http://localhost:8000/docs |

API without Docker, after infrastructure is running:

```bash
cd backend
. .venv/bin/activate
export MTIP_DATABASE_URL=postgresql+asyncpg://mtip:mtip_dev_password@localhost:5432/mtip
alembic upgrade head
uvicorn mtip.main:app --reload --port 8000
```

Start workers in separate shells with `python -m mtip.workers.<name>` for `ingestion`, `mcie`, `htis`, `wie`, `mse`, `mae`, `rme`, `hre`, `mle`, `tae`, `aal`, `deployment`, and `signer`.

Frontend without Docker:

```bash
cd frontend
npm run dev
```

Local Compose bootstrap owner is `owner@localhost`. The development password comes from `.env`. The Compose default used by tests is `dev-only-owner-password`.

## Docker deployment

Local:

```bash
docker compose up -d --build
docker compose config
```

Production:

```bash
cp .env.production.example .env.production
docker compose -f docker-compose.prod.yml --env-file .env.production config
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
```

See [docs/operations/DEPLOYMENT.md](docs/operations/DEPLOYMENT.md) and [docs/deployment/production-deployment-runbook.md](docs/deployment/production-deployment-runbook.md).

## Testing and verification

```bash
make lint
make typecheck
make test
make e2e
make build
make compose-config
make verify
```

Backend tests:

```bash
cd backend
. .venv/bin/activate
ruff check src tests
ruff format --check src tests
mypy src
pytest -q
```

Frontend tests:

```bash
cd frontend
npm run lint
npm run typecheck
npm run test
npm run build
npm run test:e2e
```

Integration tests need TimescaleDB, Redis, and Redpanda. Live provider tests run only when `MTIP_LIVE_PROVIDER_TESTS=1`. Tests do not require live signing keys or funded wallets.

See [docs/testing/TESTING_GUIDE.md](docs/testing/TESTING_GUIDE.md).

## API documentation

- Interactive OpenAPI: http://localhost:8000/docs
- [docs/api/API_REFERENCE.md](docs/api/API_REFERENCE.md)
- [docs/api/API_AUTHENTICATION.md](docs/api/API_AUTHENTICATION.md)
- [docs/api/ERROR_CODES.md](docs/api/ERROR_CODES.md)

## Configuration reference

Risk, screening, worker intervals, RPC lists, and optional provider keys are documented in [docs/operations/ENVIRONMENT_VARIABLES.md](docs/operations/ENVIRONMENT_VARIABLES.md). `GET /api/v1/system/config` returns live operational settings with secrets masked.

## Deployment and production operations

Production Compose uses restart policies, resource limits, and health checks. Fresh deployments stay in paper mode. Live activation requires owner authentication, TOTP MFA, and the confirmation phrase `ACTIVATE LIVE TRADING`.

See [docs/operations/DEPLOYMENT.md](docs/operations/DEPLOYMENT.md), [docs/operations/INCIDENT_RESPONSE.md](docs/operations/INCIDENT_RESPONSE.md), [docs/operations/DISASTER_RECOVERY.md](docs/operations/DISASTER_RECOVERY.md), and [docs/operations/EMERGENCY_SUSPENSION.md](docs/operations/EMERGENCY_SUSPENSION.md).

## Troubleshooting

| Symptom | Check |
|---|---|
| `/ready` is down | TimescaleDB, Redis, and Redpanda health |
| Terminal empty states | Worker heartbeats and ingestion checkpoints |
| MAE `degraded_no_xai_key` | Expected when `MTIP_XAI_API_KEY` is unset |
| Opportunity scores blocked | MCIE verdict is not `pass`, or price/liquidity/volume is missing |
| Paper entries blocked | `MTIP_PAPER_CAPITAL_USD` unset, emergency suspension, or RME reject |
| Live activation 409 | Readiness blockers: live flag, signer, wallet key, live capital, MFA |
| Telegram `unconfigured` | `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are empty |
| Playwright cannot launch | Install Google Chrome; config uses `channel: "chrome"` |

## Security reporting

Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md). Do not open a public issue for a suspected secret leak or signing-isolation failure.

## Contribution guidelines

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, Conventional Commits, branch names, and pull-request expectations. Participation is governed by [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## License

This project is licensed under the [MIT License](LICENSE).

## Feature maturity matrix

Maturity labels: `Production Ready`, `Operational`, `Beta`, `Experimental`, `In Development`, `Planned`, `Deprecated`.

The platform as a whole is **not** production-ready for live autonomous trading. Labels below follow the final acceptance audit.

| Capability | Maturity | Notes |
|---|---|---|
| Token and pair discovery | Operational | Live ingested Solana records |
| Blockchain ingestion | Operational | Public RPC rate limits remain an operational constraint |
| Token security verification | Operational | Fail-closed; unverified checks never become `pass` |
| Wallet reconstruction | Operational | Incomplete histories stay `incomplete` |
| Profitable-wallet identification | Operational | Realized, fee-aware metrics only |
| Wallet clustering | Operational | No real-world identity attribution |
| Opportunity scoring | Operational | Fail-closed; live snapshot had 0 scored opportunities because MCIE pass count was 0 |
| Six-agent fallback handoffs | Operational | Deterministic fallback, proposals suspended |
| Live Grok orchestration | In Development | `MTIP_XAI_API_KEY` unset; live model calls unverified |
| Independent risk authorization | Operational | Agents cannot override RME |
| Historical backtesting | Beta | Engine implemented; latest audit recorded 0 closed simulated trades |
| Paper trading | Operational | Labelled paper; live book isolated |
| Transaction signing and broadcasting | In Development | Blocked: paper mode, live flag off, signer disabled/not ready |
| Verified on-chain execution | In Development | 0 live orders and 0 receipts |
| Position management | Beta | Stop-loss and trailing-stop implemented; distinct take-profit not implemented; no live book |
| PnL accounting | Operational | Paper FIFO matches TAE; live PnL unavailable |
| Solana + 7 EVM execution adapters | Beta | Adapters implemented; live broadcast gated and currently blocked |
| Sui / Aptos / TON / Tron execution | Experimental | Reachability-only |
| Restart persistence | Operational | Ledgers, mode, and audit chain survive restart |
| Emergency suspension | Operational | Blocks entries and broadcasts; reset returns to paper |
| Audit history | Operational | SHA-256 chain verification |
| 24/7 monitoring | Operational | Heartbeats, health, DLQ, reconciliation |
| Telegram delivery | In Development | Unconfigured until credentials exist |
| Live autonomous trading | Planned | Requires funded isolated wallet, MFA, and readiness; currently blocked |

## Specifications and audits

- Build prompts: [`docs/specs/`](docs/specs/)
- Verification reports: [`docs/verification/`](docs/verification/)
- Final acceptance report: [`docs/verification/final-platform-acceptance-report.md`](docs/verification/final-platform-acceptance-report.md)
- UI redesign baseline: [`docs/ui-redesign/existing-application-audit.md`](docs/ui-redesign/existing-application-audit.md)
- UI redesign verification: [`docs/ui-redesign/ui-redesign-verification-report.md`](docs/ui-redesign/ui-redesign-verification-report.md)
