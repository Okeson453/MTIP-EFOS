"""EOIU Phase 2 LaunchHunter, SmartMoneyMapper, and WhaleTracker rules."""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

from mtip.intel.consensus import consensus_decision
from mtip.intel.independence import independent_subset, pair_independence
from mtip.intel.launch_hunter import rank_launch_candidates, token_age_seconds
from mtip.intel.whale_tracker import classify_holder_delta, conviction_score


def test_launch_rank_prefers_newer_known_age() -> None:
    ranked = rank_launch_candidates(
        [
            {"address": "old", "token_age_seconds": 900},
            {"address": "new", "token_age_seconds": 30},
            {"address": "unknown", "token_age_seconds": None},
        ]
    )
    assert [row["address"] for row in ranked] == ["new", "old", "unknown"]
    assert ranked[0]["hunt_rank"] == 1
    assert token_age_seconds(launched_at=None, first_seen_at=None) is None


def test_independence_rejects_common_funding_and_shared_cluster() -> None:
    left = uuid4()
    right = uuid4()
    related = pair_independence(
        left,
        right,
        relationships=[
            {
                "source_wallet_id": left,
                "target_wallet_id": right,
                "relationship_type": "common_funding_source",
                "strength": "verified",
            }
        ],
        cluster_members={},
        cluster_meta={},
    )
    assert related["independent"] is False
    cluster_id = uuid4()
    clustered = pair_independence(
        left,
        right,
        relationships=[],
        cluster_members={cluster_id: {left, right}},
        cluster_meta={cluster_id: {"cluster_type": "funding_cohort", "confidence": "probable"}},
    )
    assert clustered["independent"] is False
    independent = pair_independence(
        left,
        right,
        relationships=[],
        cluster_members={},
        cluster_meta={},
    )
    assert independent["independent"] is True
    assert independent["evidence"]["identity_attribution"] is False


def test_consensus_requires_three_independent_wallets_and_never_auto_trades() -> None:
    wallets = [uuid4() for _ in range(4)]
    buyers = [
        {"wallet_id": wallet_id, "address": f"wallet-{index}", "realized_pnl_usd": "10"}
        for index, wallet_id in enumerate(wallets)
    ]
    decision = consensus_decision(
        token_id=uuid4(),
        qualified_buyers=buyers[:3],
        relationships=[],
        cluster_members={},
        cluster_meta={},
    )
    assert decision["action"] == "investigate"
    assert decision["auto_trade"] is False
    cluster_id = uuid4()
    coordinated = consensus_decision(
        token_id=uuid4(),
        qualified_buyers=buyers[:3],
        relationships=[],
        cluster_members={cluster_id: set(wallets[:3])},
        cluster_meta={
            cluster_id: {"cluster_type": "coordinated_trading", "confidence": "verified"}
        },
    )
    assert coordinated["independent_wallet_count"] == 1
    assert coordinated["action"] == "insufficient_independent_consensus"
    assert coordinated["auto_trade"] is False
    subset = independent_subset(
        wallets[:3],
        relationships=[],
        cluster_members={cluster_id: set(wallets[:3])},
        cluster_meta={
            cluster_id: {"cluster_type": "coordinated_trading", "confidence": "verified"}
        },
    )
    assert len(subset) == 1


def test_whale_delta_and_conviction_stay_evidence_based() -> None:
    assert (
        classify_holder_delta(
            previous_share=None,
            current_share=Decimal("0.02"),
            previous_balance=None,
            current_balance=Decimal("100"),
        )
        == "new_whale"
    )
    assert (
        classify_holder_delta(
            previous_share=Decimal("0.02"),
            current_share=Decimal("0.03"),
            previous_balance=Decimal("100"),
            current_balance=Decimal("150"),
        )
        == "accumulation"
    )
    assert (
        classify_holder_delta(
            previous_share=Decimal("0.03"),
            current_share=Decimal("0.005"),
            previous_balance=Decimal("150"),
            current_balance=Decimal("20"),
        )
        == "distribution_exit"
    )
    score = conviction_score(share=Decimal("0.05"), event_type="accumulation", observations=3)
    assert score is not None and score <= Decimal("1")
    assert conviction_score(share=None, event_type="accumulation", observations=1) is None
