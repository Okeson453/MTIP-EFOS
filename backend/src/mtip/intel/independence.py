"""Wallet independence checks from WIE graph evidence. Identity is never claimed."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from mtip.wie.types import meets_min_strength

DEPENDENT_RELATIONSHIPS = frozenset(
    {
        "funded_by",
        "funded_by_hop",
        "common_funding_source",
        "coordinated_trading",
        "developer_insider",
        "co_executed",
        "co_traded",
    }
)
DEPENDENT_CLUSTERS = frozenset(
    {"connected_component", "funding_cohort", "coordinated_trading", "repeated_launch"}
)


def pair_independence(
    left: UUID,
    right: UUID,
    *,
    relationships: list[dict[str, Any]],
    cluster_members: dict[UUID, set[UUID]],
    cluster_meta: dict[UUID, dict[str, Any]],
) -> dict[str, Any]:
    """Return whether two wallets are independent on observed graph evidence."""
    if left == right:
        return {
            "independent": False,
            "reason": "same_wallet",
            "evidence": {"identity_attribution": False},
        }
    for edge in relationships:
        source = edge.get("source_wallet_id")
        target = edge.get("target_wallet_id")
        rel = str(edge.get("relationship_type") or "")
        strength = str(edge.get("strength") or "weak")
        if rel not in DEPENDENT_RELATIONSHIPS or not meets_min_strength(strength, "probable"):
            continue
        ends = {source, target}
        if left in ends and right in ends:
            return {
                "independent": False,
                "reason": f"related_{rel}",
                "evidence": {
                    "relationship_type": rel,
                    "strength": strength,
                    "identity_attribution": False,
                },
            }
    for cluster_id, members in cluster_members.items():
        meta = cluster_meta.get(cluster_id) or {}
        cluster_type = str(meta.get("cluster_type") or "")
        confidence = str(meta.get("confidence") or "weak")
        if cluster_type not in DEPENDENT_CLUSTERS:
            continue
        if not meets_min_strength(confidence, "probable"):
            continue
        if left in members and right in members:
            return {
                "independent": False,
                "reason": f"shared_cluster_{cluster_type}",
                "evidence": {
                    "cluster_id": str(cluster_id),
                    "cluster_type": cluster_type,
                    "confidence": confidence,
                    "identity_attribution": False,
                },
            }
    return {
        "independent": True,
        "reason": "no_probable_dependence_observed",
        "evidence": {"identity_attribution": False},
    }


def independent_subset(
    wallet_ids: list[UUID],
    *,
    relationships: list[dict[str, Any]],
    cluster_members: dict[UUID, set[UUID]],
    cluster_meta: dict[UUID, dict[str, Any]],
) -> list[UUID]:
    """Greedy independent subset. Order is preserved from the caller ranking."""
    chosen: list[UUID] = []
    for wallet_id in wallet_ids:
        if all(
            pair_independence(
                wallet_id,
                other,
                relationships=relationships,
                cluster_members=cluster_members,
                cluster_meta=cluster_meta,
            )["independent"]
            for other in chosen
        ):
            chosen.append(wallet_id)
    return chosen
