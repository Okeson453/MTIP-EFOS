# Data flow

## Ingestion to intelligence

1. The ingestion worker polls public RPC and market providers.
2. Observations persist to `tokens`, `trading_pairs`, `liquidity_pools`, `token_launches`, `transactions`, and `ingestion_checkpoints`.
3. MCIE reads persisted tokens and writes `token_intelligence_reports` with `pass`, `reject`, or `quarantine`.
4. HTIS reconstructs watched wallets into `wallet_performance`.
5. WIE writes `wallet_clusters`, `wallet_relationships`, `wallet_funding_paths`, and `wallet_token_links`.
6. MSE writes `market_regime_snapshots` and `opportunity_score_history`.

## Decision to execution

1. MAE loads verified facts and runs Scout → Filter → Analyst → Risk → Executor → Logger.
2. Decisions persist to `agent_executions` and `agent_decisions`.
3. RME evaluates limits and writes `risk_assessments` and `risk_authorizations`.
4. Paper mode sends eligible entries to HRE paper accounting.
5. Live mode can reach MLE only after the live gate. The current stack never reaches that path.

## Accounting and oversight

1. TAE reads paper trades, shadow trades, backtests, orders, and receipts.
2. AAL evaluates alerts, heartbeats, and optional Telegram delivery.
3. Every material mutation appends a SHA-256 `audit_events` row.

## Event bus

Workers publish `EventEnvelope` messages to prefixed Redpanda topics such as `mtip.hre`, `mtip.mle`, `mtip.tae`, and `mtip.aal`. Failed deliveries retry and can land in the dead-letter path.

## Honesty rules

- Point-in-time replay hides observations after the replay timestamp.
- Missing historical coverage is `insufficient_coverage`.
- Paper, shadow, and simulated results never enter live realized PnL.
