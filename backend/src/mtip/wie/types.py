"""Shared WIE constants, confidence tiers, and attribution guardrails."""

from __future__ import annotations

from typing import Any, Literal

from mtip.chains.solana.adapter import WRAPPED_SOL
from mtip.htis.types import QUOTE_MINTS
from mtip.mcie.inspect import INFRA_OWNERS

Strength = Literal["verified", "probable", "weak"]

STRENGTHS: tuple[Strength, ...] = ("verified", "probable", "weak")
STRENGTH_RANK: dict[str, int] = {"verified": 3, "probable": 2, "weak": 1}

NATIVE_SOL = "SOL"
FUNDING_ASSETS = frozenset({NATIVE_SOL, WRAPPED_SOL, *QUOTE_MINTS})
STABLECOIN_MINTS = frozenset(
    {
        "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
        "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",
    }
)

EARLY_BUY_WINDOW_SECONDS = 300
COTRADE_WINDOW_SECONDS = 120
COEXECUTE_WINDOW_SECONDS = 30
MAX_FUNDING_HOPS = 3
MIN_CLUSTER_SIZE = 2
MAX_PAIRWISE_COHORT = 12

IDENTITY_NOTE = (
    "On-chain correlation only. No real-world identity is claimed without reliable public evidence."
)

RELATIONSHIP_TYPES: tuple[str, ...] = (
    "funded_by",
    "funded_by_hop",
    "common_funding_source",
    "interacted",
    "co_traded",
    "co_executed",
    "developer_insider",
    "early_buyer",
    "coordinated_trading",
    "repeated_launch",
    "shared_holder",
)

CLUSTER_TYPES: tuple[str, ...] = (
    "connected_component",
    "early_buyer",
    "funding_cohort",
    "coordinated_trading",
    "repeated_launch",
)


def is_infrastructure_address(address: str) -> bool:
    return address in INFRA_OWNERS


def stronger(left: str, right: str) -> str:
    return left if STRENGTH_RANK.get(left, 0) >= STRENGTH_RANK.get(right, 0) else right


def weaker(left: str, right: str) -> str:
    return left if STRENGTH_RANK.get(left, 0) <= STRENGTH_RANK.get(right, 0) else right


def meets_min_strength(strength: str, minimum: str) -> bool:
    return STRENGTH_RANK.get(strength, 0) >= STRENGTH_RANK.get(minimum, 0)


def evidence_payload(**fields: Any) -> dict[str, Any]:
    payload = {
        "identity_attribution": False,
        "identity_claimed": False,
        "note": IDENTITY_NOTE,
    }
    payload.update(fields)
    return payload


def claim_identity(_address: str | None = None) -> dict[str, Any]:
    """WIE never attributes a real-world identity from graph correlation alone."""
    return {
        "attributed": False,
        "identity_attribution": False,
        "reason": "No reliable public identity evidence is stored for this wallet.",
        "note": IDENTITY_NOTE,
    }
