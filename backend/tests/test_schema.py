from __future__ import annotations

from mtip.db import models as _models  # noqa: F401
from mtip.db.base import Base
from mtip.db.schema import HYPERTABLES, SECTION_5_ENTITIES
from mtip.db.seed import CHAIN_SEEDS


def test_all_section_5_entities_are_mapped() -> None:
    tables = set(Base.metadata.tables)
    missing = [name for name in SECTION_5_ENTITIES if name not in tables]
    assert missing == []
    assert len(SECTION_5_ENTITIES) == 30


def test_hypertables_exist_in_metadata() -> None:
    tables = set(Base.metadata.tables)
    for table, _column in HYPERTABLES:
        assert table in tables


def test_solana_is_seeded_as_production_priority() -> None:
    slugs = [row["slug"] for row in CHAIN_SEEDS]
    assert "solana" in slugs
    solana = next(row for row in CHAIN_SEEDS if row["slug"] == "solana")
    assert solana["is_production_priority"] is True
    assert solana["is_enabled"] is True
    assert len(CHAIN_SEEDS) == 12
    assert "ingestion_checkpoints" in Base.metadata.tables
    assert "adapter_health_snapshots" in Base.metadata.tables
    assert "mcie_screening_config" in Base.metadata.tables
    assert "token_intelligence_reports" in Base.metadata.tables
    assert "discovery_signals" in Base.metadata.tables
    assert "wallet_watchlists" in Base.metadata.tables
    assert "wallet_watchlist_members" in Base.metadata.tables
    assert "htis_reconstruction_jobs" in Base.metadata.tables
    assert "wallet_funding_paths" in Base.metadata.tables
    assert "wallet_token_links" in Base.metadata.tables
    assert "market_regime_snapshots" in Base.metadata.tables
    assert "opportunity_score_history" in Base.metadata.tables
    assert "pumpfun_tokens" in Base.metadata.tables
    assert "pumpfun_bonding_curves" in Base.metadata.tables
    assert "pumpfun_trades" in Base.metadata.tables
    assert "pumpfun_events" in Base.metadata.tables
    assert "agent_heartbeats" in Base.metadata.tables
    assert "grok_intelligence_cache" in Base.metadata.tables
    assert "operational_mode_state" in Base.metadata.tables
    assert "risk_config" in Base.metadata.tables
    assert "risk_authorizations" in Base.metadata.tables
    assert "signing_attempts" in Base.metadata.tables
    assert "replay_runs" in Base.metadata.tables
    assert "paper_accounts" in Base.metadata.tables
    assert "shadow_portfolios" in Base.metadata.tables
    assert "shadow_trades" in Base.metadata.tables
    assert "execution_attempts" in Base.metadata.tables
    assert "execution_chain_status" in Base.metadata.tables
    assert "chain_nonces" in Base.metadata.tables
    assert "tae_snapshots" in Base.metadata.tables
    assert "tae_rollups" in Base.metadata.tables
    assert "tae_attribution" in Base.metadata.tables
    assert "aal_events" in Base.metadata.tables
    assert "aal_delivery_attempts" in Base.metadata.tables
    assert "aal_reports" in Base.metadata.tables
    assert "auth_sessions" in Base.metadata.tables
    assert "risk_reservations" in Base.metadata.tables
    assert "portfolio_equity_snapshots" in Base.metadata.tables
    assert "chain_nonce_reservations" in Base.metadata.tables
    notifications = Base.metadata.tables["notifications"]
    assert "dedupe_key" in notifications.c
    assert "category" in notifications.c
    orders = Base.metadata.tables["orders"]
    assert "result_label" in orders.c
    assert "venue" in orders.c
    execution = Base.metadata.tables["agent_executions"]
    assert "used_fallback" in execution.c
    assert "provenance" in execution.c
    decision = Base.metadata.tables["agent_decisions"]
    assert "correlation_id" in decision.c
    assert "model_name" in decision.c
    strategy = Base.metadata.tables["trading_strategies"]
    assert "confidence_score" in strategy.c
    assert "evaluation_state" in strategy.c
    report = Base.metadata.tables["token_intelligence_reports"]
    assert "opportunity_score" in report.c
    assert "opportunity_status" in report.c
