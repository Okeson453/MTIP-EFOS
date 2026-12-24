# MTIP architecture

This file remains the compatibility overview for existing links. The expanded architecture set lives in [`docs/architecture/`](architecture/SYSTEM_ARCHITECTURE.md).

- [System architecture](architecture/SYSTEM_ARCHITECTURE.md)
- [Component architecture](architecture/COMPONENT_ARCHITECTURE.md)
- [Data flow](architecture/DATA_FLOW.md)
- [Agent architecture](architecture/AGENT_ARCHITECTURE.md)
- [Execution architecture](architecture/EXECUTION_ARCHITECTURE.md)
- [Security architecture](architecture/SECURITY_ARCHITECTURE.md)

## Purpose

Phase 15 delivers live autonomous trading deployment on top of Phase 2 ingestion, Phase 3 MCIE, Phase 4 HTIS, Phase 5 WIE, Phase 6 MSE, Phase 7 MAE, Phase 8 RME, Phase 9 HRE, Phase 10 MLE, Phase 11 TAE, Phase 12 AAL, Phase 13 dashboard integration, and Phase 14 paper-trading validation. Empty, `unavailable`, `unverified`, `incomplete`, `blocked`, `not_ready`, `degraded_no_xai_key`, `fallback_suspended`, or `unconfigured` fields mean the source did not return a verified value. Missing prices, fills, security checks, opportunity scores, strategy performance, agent decisions, exposure, PnL, signatures, historical candles, backtest results, paper fills, shadow PnL, quotes, on-chain receipts, and Telegram delivery receipts are never fabricated.

The final acceptance audit decision is **NOT YET ACCEPTED — BLOCKED / PARTIAL**. See [`docs/verification/final-platform-acceptance-report.md`](verification/final-platform-acceptance-report.md).

## Runtime topology

```
                 ┌─────────────────────┐
                 │  Next.js terminal   │
                 │  :3000              │
                 └──────────┬──────────┘
                            │ HTTP
                 ┌──────────▼──────────┐
                 │  FastAPI backend    │
                 │  :8000              │
                 └──┬───────┬───────┬──┘
                    │       │       │
           ┌────────▼─┐ ┌───▼───┐ ┌─▼────────┐
           │Timescale │ │ Redis │ │ Redpanda │
           │Postgres  │ │       │ │  Kafka   │
           └──────────┘ └───▲───┘ └────▲─────┘
                            │          │
     ┌──────────────────────┼──────────┼──────────────────────────────────────────────┐
     │ Ingestion │ MCIE │ HTIS │ WIE │ MSE │ MAE │ RME │ HRE │ MLE │ TAE │ AAL worker │ Isolated signer │
     └───────────┴──────┴─────┴─────┴─────┴─────┴─────┴────────────┴──────────────────┘
```

Docker Compose starts TimescaleDB, Redis, Redpanda, the API, the ingestion worker, the MCIE worker, the HTIS worker, the WIE worker, the MSE worker, the MAE worker, the RME worker, the HRE worker, the MLE worker, the TAE worker, the AAL worker, the deployment worker, the isolated signer, and the terminal.

## Historical replay and anti-bias

HRE reconstructs token discovery, wallet activity, prices, and liquidity only from persisted TimescaleDB/PostgreSQL rows. Replay is chronological. Point-in-time queries hide observations after the replay timestamp. Tokens that later went dark remain eligible so survivorship filters are not applied. Fills require an observed price and liquidity after the configured execution delay, respect available liquidity, and apply fees and slippage. Missing coverage is reported as `insufficient_coverage`. Synthetic candles are never written or displayed as real market data.

## Backtesting and validation

The engine backtests the three MSE families and wallet-following simulations. Walk-forward folds, the out-of-sample tail, Monte Carlo resampling of observed simulated trade outcomes, and reports for bull, bear, sideways, high-volatility, low-liquidity, and crash-stress regimes are persisted on `historical_backtests`. Monte Carlo never invents prices. Metrics stay `insufficient_sample` until the sample is large enough. The latest acceptance snapshot recorded 0 closed simulated trades.

## Paper trading and shadow portfolio

Mode 1 paper trading uses real ingested market data, RME deterministic checks, and independent `paper_accounts` / `paper_trades` / paper positions. Unconfigured paper capital blocks new entries. The shadow portfolio follows qualified wallets without risking capital. Every simulated figure is labeled `simulated`, `paper`, or `shadow` and is never mixed with live realized PnL.

## Database

PostgreSQL 16 with TimescaleDB stores the canonical ledger and reference data. Alembic head is `0013_phase15_deployment`. See [`docs/database/DATABASE_SCHEMA.md`](database/DATABASE_SCHEMA.md).

## Event contract

Every message is an `EventEnvelope`. HRE publishes `hre.replay.completed`, `hre.backtest.completed`, `hre.walkforward.completed`, `hre.montecarlo.completed`, `hre.regime.reported`, `hre.paper.trade`, `hre.shadow.updated`, and `hre.cycle.completed` to `mtip.hre`. MLE publishes `mle.readiness.updated`, `mle.order.submitted`, `mle.order.confirmed`, `mle.position.exit_evaluated`, and `mle.cycle.completed` to `mtip.mle`. TAE publishes `tae.snapshot.updated` to `mtip.tae`. AAL publishes `aal.cycle.completed` to `mtip.aal`.

## Frontend

All 21 specified terminal sections, plus Performance Analytics and System Health, read live APIs. The shell streams `/api/v1/dashboard/ws` for market activity, agent status, alerts, and health. Token, pair, and wallet drill-downs open ingested detail pages. System Configuration shows live mode, risk, screening, and masked integrations. Backtest launches, execution requests, alert acknowledgement, screening updates, and audit reads require authentication. Placeholder exposure, PnL, signatures, simulated profit, paper fills, and Telegram receipts are never shown as live results.

## Execution gates

Default mode remains paper trading. Live broadcasting stays blocked unless the owner completes MFA, the readiness gate, `MTIP_LIVE_TRADING_ENABLED`, and a ready isolated signer. MLE never loads private keys. Agents cannot withdraw treasury funds. Emergency suspension blocks new broadcasts. Unsupported chains report readiness only.

## Trading analytics

TAE computes portfolio value, capital, PnL windows, win rate, profit factor, drawdown, duration, costs, slippage, and attribution from persisted orders, receipts, positions, paper trades, shadow trades, backtests, and MAE decisions. Live, paper, shadow, and simulated books stay separate. Missing capital, fills, prices, fees, or sample size stay `unavailable`, `unconfigured`, or `insufficient_sample`.

## Alerts, audit, and monitoring

AAL evaluates persisted MCIE, MAE, RME, MLE, signer, and heartbeat state into deduplicated alerts. Dashboard and WebSocket surfaces stream live status. Telegram sends only when `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are present, and a sent receipt requires a provider message id. Daily performance and weekly strategy reports reuse TAE books. Audit reads stay RBAC-protected, and `verify_chain` walks the SHA-256 hash chain.

## Dashboard integration

`/api/v1/dashboard/status` aggregates live market, agent, score, portfolio, alert, and health state without inventing missing values. `/api/v1/chains/analytics` reports per-chain ingested counts and fail-closed volume. `/api/v1/system/config` returns live operational settings with secrets masked.

## Paper-trading validation

`POST /api/v1/hre/paper/validation` runs an owner-authenticated Mode 1 validation against persisted observations. Fills use later prices, fees, slippage, and delay. Paper stop-loss and trailing-stop exits close or reduce paper positions only. The live order book, live positions, and live realized PnL stay untouched. Paper broadcast remains blocked.

## Live deployment

`GET /api/v1/deployment/readiness` reports signer, capital, RME, integrity, heartbeat, MFA, treasury, and chain checks. Live activation requires owner authentication, TOTP MFA, and the confirmation phrase `ACTIVATE LIVE TRADING`. Production topology lives in `docker-compose.prod.yml`.

## Phase 15 readiness

Phase 15 ships the live deployment layer at version `1.0.0`. Paper mode remains the safe default on fresh deployments. Live keys, fills, and PnL are never fabricated. Live signing and on-chain execution remain blocked in the current environment.
