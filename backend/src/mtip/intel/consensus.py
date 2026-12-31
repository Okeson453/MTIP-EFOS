"""Independent profitable-wallet consensus. Three wallets trigger investigation only."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from mtip.intel.independence import independent_subset

CONSENSUS_THRESHOLD = 3


def consensus_decision(
    *,
    token_id: UUID,
    qualified_buyers: list[dict[str, Any]],
    relationships: list[dict[str, Any]],
    cluster_members: dict[UUID, set[UUID]],
    cluster_meta: dict[UUID, dict[str, Any]],
) -> dict[str, Any]:
    ranked = sorted(
        qualified_buyers,
        key=lambda row: (
            -(float(row["realized_pnl_usd"]) if row.get("realized_pnl_usd") is not None else 0.0),
            str(row.get("address") or ""),
        ),
    )
    wallet_ids = [row["wallet_id"] for row in ranked]
    independent_ids = independent_subset(
        wallet_ids,
        relationships=relationships,
        cluster_members=cluster_members,
        cluster_meta=cluster_meta,
    )
    addresses = [str(row["address"]) for row in ranked if row["wallet_id"] in set(independent_ids)]
    ready = len(independent_ids) >= CONSENSUS_THRESHOLD
    return {
        "token_id": str(token_id),
        "independent_wallet_count": len(independent_ids),
        "qualified_buyer_count": len(qualified_buyers),
        "action": "investigate" if ready else "insufficient_independent_consensus",
        "auto_trade": False,
        "wallet_addresses": addresses,
        "evidence": {
            "threshold": CONSENSUS_THRESHOLD,
            "identity_attribution": False,
            "note": (
                "A consensus of three or more independent profitable wallets triggers "
                "investigation, not an automatic trade."
            ),
        },
    }
