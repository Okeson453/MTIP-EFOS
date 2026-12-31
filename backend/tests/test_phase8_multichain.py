"""Phase 8 multi-chain identity, security, readiness, and event rules."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from mtip.mae.decision_checker import challenge_handoff
from mtip.multichain.engines import (
    detect_reorg,
    execution_readiness,
    finality_status,
    freshness,
    identity_relationship,
    mae_payloads,
    normalize_event,
    opportunity_record,
    provider_failure_result,
    security_checks,
    validate_token_id,
    wallet_relationship,
)


def test_token_validation_is_chain_specific() -> None:
    solana = validate_token_id(
        chain="solana",
        address="So11111111111111111111111111111111111111112",
    )
    assert solana["valid"] is True
    evm = validate_token_id(
        chain="ethereum",
        address="0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
    )
    assert evm["valid"] is True
    rejected = validate_token_id(chain="solana", address="0xabc")
    assert rejected["valid"] is False


def test_shared_symbol_is_not_identity() -> None:
    relation = identity_relationship(
        left_chain="solana",
        left_address="So11111111111111111111111111111111111111112",
        right_chain="ethereum",
        right_address="0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2",
        shared_symbol="SOL",
        bridge_evidence=None,
        wrapped_evidence=None,
    )
    assert relation["identity_claimed"] is False
    assert relation["relationship"] == "shared_symbol_correlation"
    verified = identity_relationship(
        left_chain="ethereum",
        left_address="0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
        right_chain="base",
        right_address="0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
        shared_symbol="USDC",
        bridge_evidence={"verified": True, "source": "circle_native", "confidence": "0.9000"},
        wrapped_evidence=None,
    )
    assert verified["identity_claimed"] is True
    assert verified["source"] == "circle_native"


def test_wallet_infrastructure_funding_is_not_ownership() -> None:
    relation = wallet_relationship(
        same_address=False,
        shared_funder="0xexchange",
        funder_label="exchange",
        bridge_observed=False,
    )
    assert relation["ownership_verified"] is False
    assert relation["reason"] == "exchange_or_infrastructure_funding_is_not_ownership"


def test_security_checks_do_not_cross_apply_families() -> None:
    solana = security_checks(
        chain="solana",
        mint_authority="MintAuth111",
        freeze_authority=None,
        evm_report={"is_honeypot": "1"},
    )
    assert solana["family"] == "solana"
    assert solana["evm_assumptions_applied"] is False
    assert "mint_authority_present" in solana["reasons"]
    evm = security_checks(
        chain="base",
        mint_authority="should-not-apply",
        freeze_authority="should-not-apply",
        evm_report=None,
    )
    assert evm["verdict"] == "quarantine"
    assert evm["solana_assumptions_applied"] is False
    upgradeable = security_checks(
        chain="base",
        mint_authority=None,
        freeze_authority=None,
        evm_report={"is_proxy": "0", "is_upgradeable": "1"},
    )
    assert upgradeable["verdict"] == "reject"
    assert "upgradeable_or_proxy" in upgradeable["reasons"]


def test_price_divergence_is_not_arbitrage_without_execution_feasibility() -> None:
    record = opportunity_record(
        chain="ethereum",
        token="0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
        venue="uniswap",
        liquidity_usd=Decimal("100000"),
        freshness="fresh",
        security_verdict="pass",
        price_divergence=Decimal("0.04"),
        bridge_cost_verified=False,
        fees_verified=False,
        liquidity_verified=False,
    )
    assert record["realizable_arbitrage"] is False
    assert "price_divergence_not_verified_executable" in record["risk_indicators"]
    assert record["authorizes_trade"] is False


def test_normalized_events_require_provenance_and_are_idempotent() -> None:
    event = normalize_event(
        {
            "chain_id": "1",
            "network": "ethereum",
            "tx_id": "0xabc",
            "block_ref": "100",
            "event_timestamp": "2026-12-31T00:00:00Z",
            "wallet_address": "0xdef",
            "token_id": "0xtoken",
            "provider": "evm-rpc",
            "confirmation": "confirmed",
            "chain_specific": {"receipt_status": "0x1"},
        }
    )
    assert event["normalized"] is True
    assert event["idempotency_key"] == "ethereum:0xabc:0"
    assert event["chain_specific"]["receipt_status"] == "0x1"
    missing = normalize_event({"network": "ethereum"})
    assert missing["normalized"] is False


def test_provider_outage_does_not_create_market_intelligence() -> None:
    failure = provider_failure_result("rate limited by provider")
    assert failure["market_intelligence_created"] is False
    assert failure["rate_limited"] is True
    reorg = detect_reorg(previous_ref="120", current_ref="118")
    assert reorg["reorg_suspected"] is True
    pending = finality_status(confirmations=3, required=12)
    assert pending["final"] is False


def test_execution_readiness_keeps_live_trading_unauthorized() -> None:
    solana = execution_readiness(
        chain="solana",
        adapter_up=True,
        quote_available=True,
        simulation_supported=True,
        live_trading_enabled=True,
        security_passed=True,
    )
    assert solana["execution"] == "gated"
    assert solana["live_execution_authorized"] is False
    base = execution_readiness(
        chain="base",
        adapter_up=True,
        quote_available=True,
        simulation_supported=True,
        live_trading_enabled=True,
        security_passed=True,
    )
    assert base["execution"] == "blocked"
    assert base["primary_execution_network"] is False
    payloads = mae_payloads([solana, base], [])
    assert payloads["authorizes_trade"] is False
    assert payloads["executor"]["primary_chain"] == "solana"


def test_stale_data_is_not_fresh() -> None:
    now = datetime(2026, 12, 31, tzinfo=UTC)
    assert freshness(now - timedelta(seconds=10), now, 60) == "fresh"
    assert freshness(now - timedelta(seconds=120), now, 60) == "stale"
    challenge = challenge_handoff(
        {},
        {"phase8_authorizes_trade": True, "phase8_live_execution_authorized": True},
    )
    assert "phase8_must_not_authorize_trade" in challenge["reasons"]
    assert "phase8_must_not_authorize_live_execution" in challenge["reasons"]
