"""Cross-chain normalization, identity, opportunity, and readiness rules."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

PHASE8_CHAINS = ("solana", "ethereum", "bnb", "base", "arbitrum", "polygon")
MODEL_VERSION = "phase8.multichain.v1"
INFRASTRUCTURE_LABELS = frozenset({"exchange", "bridge", "router", "infrastructure"})


def _dec(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def validate_token_id(*, chain: str, address: str | None) -> dict[str, Any]:
    if not address:
        return {"valid": False, "reason": "token_identifier_missing"}
    if chain == "solana":
        valid = 32 <= len(address) <= 44 and address.isalnum()
        return {
            "valid": valid,
            "reason": None if valid else "solana_mint_format_invalid",
            "standard": "spl_mint",
        }
    if chain in PHASE8_CHAINS:
        valid = address.startswith("0x") and len(address) == 42
        return {
            "valid": valid,
            "reason": None if valid else "evm_contract_format_invalid",
            "standard": "erc20",
        }
    return {"valid": False, "reason": "chain_not_in_phase8_scope"}


def normalize_event(raw: dict[str, Any]) -> dict[str, Any]:
    required = (
        "chain_id",
        "network",
        "tx_id",
        "block_ref",
        "event_timestamp",
        "provider",
    )
    missing = [name for name in required if raw.get(name) in {None, ""}]
    confirmation = raw.get("confirmation") or "unverified"
    return {
        "chain_id": raw.get("chain_id"),
        "network": raw.get("network"),
        "tx_id": raw.get("tx_id"),
        "block_ref": raw.get("block_ref"),
        "event_timestamp": raw.get("event_timestamp"),
        "wallet_address": raw.get("wallet_address"),
        "token_id": raw.get("token_id"),
        "provider": raw.get("provider"),
        "confirmation": confirmation,
        "chain_specific": raw.get("chain_specific") or {},
        "missing": missing,
        "normalized": not missing,
        "idempotency_key": (
            f"{raw.get('network')}:{raw.get('tx_id')}:{raw.get('event_index') or 0}"
            if raw.get("network") and raw.get("tx_id")
            else None
        ),
    }


def identity_relationship(
    *,
    left_chain: str,
    left_address: str,
    right_chain: str,
    right_address: str,
    shared_symbol: str | None,
    bridge_evidence: dict[str, Any] | None,
    wrapped_evidence: dict[str, Any] | None,
) -> dict[str, Any]:
    if left_chain == right_chain and left_address == right_address:
        return {
            "relationship": "same_chain_identity",
            "identity_claimed": True,
            "confidence": "1.0000",
            "source": "chain_and_address",
        }
    if wrapped_evidence and wrapped_evidence.get("verified") is True:
        return {
            "relationship": "wrapped",
            "identity_claimed": True,
            "confidence": str(wrapped_evidence.get("confidence") or "0.8000"),
            "source": wrapped_evidence.get("source") or "verified_wrapper",
        }
    if bridge_evidence and bridge_evidence.get("verified") is True:
        return {
            "relationship": "bridged",
            "identity_claimed": True,
            "confidence": str(bridge_evidence.get("confidence") or "0.7500"),
            "source": bridge_evidence.get("source") or "verified_bridge",
        }
    if shared_symbol:
        return {
            "relationship": "shared_symbol_correlation",
            "identity_claimed": False,
            "confidence": "0.2000",
            "source": "symbol_only",
            "note": "Matching names or symbols are not identity.",
        }
    return {
        "relationship": "unrelated_or_unverified",
        "identity_claimed": False,
        "confidence": None,
        "source": "insufficient_evidence",
    }


def wallet_relationship(
    *,
    same_address: bool,
    shared_funder: str | None,
    funder_label: str | None,
    bridge_observed: bool,
) -> dict[str, Any]:
    if funder_label in INFRASTRUCTURE_LABELS:
        return {
            "relationship": "shared_infrastructure_funding",
            "ownership_verified": False,
            "inferred": True,
            "reason": "exchange_or_infrastructure_funding_is_not_ownership",
        }
    if same_address:
        return {
            "relationship": "same_address_on_family",
            "ownership_verified": False,
            "inferred": True,
            "reason": "identical_address_is_not_verified_cross_chain_ownership",
        }
    if bridge_observed:
        return {
            "relationship": "observed_bridge_activity",
            "ownership_verified": False,
            "inferred": True,
            "reason": "bridge_activity_recorded_without_ownership_claim",
        }
    if shared_funder:
        return {
            "relationship": "shared_funder",
            "ownership_verified": False,
            "inferred": True,
            "reason": "shared_funder_is_inferred",
        }
    return {
        "relationship": "unverified",
        "ownership_verified": False,
        "inferred": False,
        "reason": "insufficient_wallet_evidence",
    }


def security_checks(
    *,
    chain: str,
    mint_authority: str | None,
    freeze_authority: str | None,
    evm_report: dict[str, Any] | None,
) -> dict[str, Any]:
    if chain == "solana":
        reasons = []
        if mint_authority:
            reasons.append("mint_authority_present")
        if freeze_authority:
            reasons.append("freeze_authority_present")
        return {
            "chain": chain,
            "family": "solana",
            "verdict": "reject" if reasons else "pass",
            "reasons": reasons or ["solana_authorities_revoked_or_absent"],
            "evm_assumptions_applied": False,
        }
    if evm_report is None:
        return {
            "chain": chain,
            "family": "evm",
            "verdict": "quarantine",
            "reasons": ["evm_security_report_unavailable"],
            "solana_assumptions_applied": False,
        }
    reasons = []
    if str(evm_report.get("is_honeypot")) in {"1", "true", "True"}:
        reasons.append("honeypot")
    proxy = str(evm_report.get("is_proxy") or "0")
    upgradeable = str(evm_report.get("is_upgradeable") or "0")
    if proxy in {"1", "true", "True"} or upgradeable in {"1", "true", "True"}:
        reasons.append("upgradeable_or_proxy")
    tax = _dec(evm_report.get("sell_tax"))
    if tax is not None and tax > Decimal("0.10"):
        reasons.append("sell_tax_above_limit")
    return {
        "chain": chain,
        "family": "evm",
        "verdict": "reject" if reasons else "pass",
        "reasons": reasons or ["evm_checks_passed"],
        "solana_assumptions_applied": False,
    }


def opportunity_record(
    *,
    chain: str,
    token: str,
    venue: str | None,
    liquidity_usd: Decimal | None,
    freshness: str,
    security_verdict: str | None,
    price_divergence: Decimal | None,
    bridge_cost_verified: bool,
    fees_verified: bool,
    liquidity_verified: bool,
) -> dict[str, Any]:
    realizable = bool(
        price_divergence is not None
        and bridge_cost_verified
        and fees_verified
        and liquidity_verified
    )
    confidence = Decimal("0.30")
    if liquidity_usd is not None and freshness == "fresh" and security_verdict == "pass":
        confidence = Decimal("0.60")
    reasons = []
    if security_verdict != "pass":
        reasons.append("security_not_passed")
    if freshness != "fresh":
        reasons.append("data_not_fresh")
    if price_divergence is not None and not realizable:
        reasons.append("price_divergence_not_verified_executable")
    return {
        "chain": chain,
        "token": token,
        "venue": venue,
        "liquidity_usd": str(liquidity_usd) if liquidity_usd is not None else None,
        "freshness": freshness,
        "confidence": str(confidence),
        "risk_indicators": reasons,
        "price_divergence": str(price_divergence) if price_divergence is not None else None,
        "realizable_arbitrage": realizable,
        "execution_cost_estimated": None,
        "authorizes_trade": False,
        "model_version": MODEL_VERSION,
    }


def execution_readiness(
    *,
    chain: str,
    adapter_up: bool,
    quote_available: bool,
    simulation_supported: bool,
    live_trading_enabled: bool,
    security_passed: bool,
) -> dict[str, Any]:
    ingestion = "verified" if adapter_up else "unverified"
    intelligence = "partial" if adapter_up else "blocked"
    security = "verified" if security_passed else "unverified"
    simulation = "supported" if simulation_supported else "unsupported"
    execution = "blocked"
    if chain == "solana" and live_trading_enabled and adapter_up and security_passed:
        execution = "gated"
    return {
        "chain": chain,
        "ingestion": ingestion,
        "intelligence": intelligence,
        "security": security,
        "simulation": simulation,
        "execution": execution,
        "quote_available": quote_available,
        "live_execution_authorized": False,
        "primary_execution_network": chain == "solana",
        "signer_isolated": True,
    }


def provider_failure_result(error: str | None) -> dict[str, Any]:
    return {
        "status": "down",
        "market_intelligence_created": False,
        "reason": error or "provider_unavailable",
        "rate_limited": bool(error and "rate" in error.lower()),
    }


def finality_status(*, confirmations: int | None, required: int) -> dict[str, Any]:
    if confirmations is None:
        return {"final": False, "status": "unverified"}
    if confirmations < required:
        return {"final": False, "status": "pending_finality", "confirmations": confirmations}
    return {"final": True, "status": "final", "confirmations": confirmations}


def detect_reorg(*, previous_ref: str | None, current_ref: str | None) -> dict[str, Any]:
    if previous_ref is None or current_ref is None:
        return {"reorg_suspected": False, "status": "unverified"}
    try:
        previous = int(previous_ref)
        current = int(current_ref)
    except ValueError:
        return {"reorg_suspected": False, "status": "non_numeric_ref"}
    if current < previous:
        return {
            "reorg_suspected": True,
            "status": "reorg_suspected",
            "previous_ref": previous_ref,
            "current_ref": current_ref,
        }
    return {"reorg_suspected": False, "status": "advanced_or_same"}


def mae_payloads(
    readiness: list[dict[str, Any]], opportunities: list[dict[str, Any]]
) -> dict[str, Any]:
    eligible = [row["chain"] for row in readiness if row["ingestion"] == "verified"]
    return {
        "scout": {
            "chains": [row["chain"] for row in readiness],
            "opportunities": len(opportunities),
        },
        "filter": {"eligible_chains": eligible},
        "analyst": {"opportunities": opportunities[:10]},
        "risk": {"chain_aware": True, "live_execution_authorized": False},
        "executor": {
            "routes_only_authorized": True,
            "primary_chain": "solana",
            "live_execution_authorized": False,
        },
        "logger": {"model_version": MODEL_VERSION, "readiness": readiness},
        "authorizes_trade": False,
    }


def freshness(observed_at: datetime | None, now: datetime, max_age_seconds: int) -> str:
    if observed_at is None:
        return "unverified"
    age = max(int((now - observed_at).total_seconds()), 0)
    return "fresh" if age <= max_age_seconds else "stale"
