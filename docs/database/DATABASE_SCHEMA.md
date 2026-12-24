# Database schema

PostgreSQL 16 with TimescaleDB is the system of record. Models live in `backend/src/mtip/db/models`. Alembic head is `0013_phase15_deployment`.

## Identity and chains

`roles`, `users`, `user_roles`, `api_keys`, `chains`

## Market and ingestion

`tokens`, `trading_pairs`, `liquidity_pools`, `token_launches`, `token_performance`, `ingestion_checkpoints`, `adapter_health_snapshots`

## Wallets and intelligence

`wallets`, `wallet_clusters`, `wallet_cluster_members`, `wallet_relationships`, `traders`, `transactions`, `token_holders`, `historical_balances`, `wallet_performance`, `wallet_watchlists`, `wallet_watchlist_members`, `htis_reconstruction_jobs`, `wallet_funding_paths`, `wallet_token_links`

## MCIE and MSE

`mcie_screening_config`, `token_intelligence_reports`, `discovery_signals`, `market_regime_snapshots`, `opportunity_score_history`

## Agents, risk, research, execution

`agent_executions`, `agent_decisions`, `agent_heartbeats`, `grok_intelligence_cache`, `risk_assessments`, `stop_loss_events`, `trailing_stop_events`, `operational_mode_state`, `risk_config`, `risk_authorizations`, `signing_attempts`, `historical_backtests`, `paper_trades`, `replay_runs`, `paper_accounts`, `shadow_portfolios`, `shadow_trades`, `trading_strategies`, `strategy_signals`, `trade_proposals`, `orders`, `positions`, `portfolio_balances`, `transaction_receipts`, `execution_attempts`, `execution_chain_status`, `chain_nonces`

## Analytics, alerts, audit, deployment

`tae_snapshots`, `tae_rollups`, `tae_attribution`, `aal_events`, `aal_delivery_attempts`, `aal_reports`, `audit_events`, `notifications`, `mfa_credentials`, `encrypted_secrets`, `secret_rotation_events`, `deployment_state`, `dead_letter_records`, `reconciliation_runs`

## Infrastructure

`processed_events`, `outbox_events`, `transaction_ledger_keys`, `signing_key_refs`

Unique constraints include `uq_tokens_chain_address` and `uq_trading_pairs_chain_address`.
