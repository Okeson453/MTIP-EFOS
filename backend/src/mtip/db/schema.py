"""Authoritative table list for the 30 Section 5 entities."""

SECTION_5_ENTITIES: tuple[str, ...] = (
    "chains",
    "tokens",
    "trading_pairs",
    "liquidity_pools",
    "token_launches",
    "wallets",
    "wallet_clusters",
    "wallet_relationships",
    "traders",
    "transactions",
    "token_holders",
    "historical_balances",
    "wallet_performance",
    "token_performance",
    "trading_strategies",
    "strategy_signals",
    "agent_executions",
    "agent_decisions",
    "trade_proposals",
    "orders",
    "positions",
    "portfolio_balances",
    "risk_assessments",
    "stop_loss_events",
    "trailing_stop_events",
    "transaction_receipts",
    "historical_backtests",
    "paper_trades",
    "audit_events",
    "notifications",
)

PHASE_8_TABLES: tuple[str, ...] = (
    "operational_mode_state",
    "risk_config",
    "risk_authorizations",
    "signing_attempts",
)

PHASE_9_TABLES: tuple[str, ...] = (
    "replay_runs",
    "paper_accounts",
    "shadow_portfolios",
    "shadow_trades",
)

PHASE_10_TABLES: tuple[str, ...] = (
    "execution_attempts",
    "execution_chain_status",
    "chain_nonces",
)

PHASE_11_TABLES: tuple[str, ...] = (
    "tae_snapshots",
    "tae_rollups",
    "tae_attribution",
)

PHASE_12_TABLES: tuple[str, ...] = (
    "aal_events",
    "aal_delivery_attempts",
    "aal_reports",
)

PHASE_15_TABLES: tuple[str, ...] = (
    "mfa_credentials",
    "encrypted_secrets",
    "secret_rotation_events",
    "deployment_state",
    "dead_letter_records",
    "reconciliation_runs",
)

AUDIT_REMEDIATION_TABLES: tuple[str, ...] = (
    "auth_sessions",
    "risk_reservations",
    "portfolio_equity_snapshots",
    "chain_nonce_reservations",
)

HYPERTABLES: tuple[tuple[str, str], ...] = (
    ("transactions", "block_time"),
    ("historical_balances", "as_of"),
    ("token_performance", "observed_at"),
    ("strategy_signals", "emitted_at"),
    ("portfolio_balances", "as_of"),
    ("stop_loss_events", "triggered_at"),
    ("trailing_stop_events", "occurred_at"),
    ("audit_events", "occurred_at"),
    ("market_regime_snapshots", "observed_at"),
    ("opportunity_score_history", "scored_at"),
    ("tae_snapshots", "as_of"),
    ("aal_events", "occurred_at"),
)
