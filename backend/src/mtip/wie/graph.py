"""Build confidence-tiered wallet relationships from parsed chain evidence."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

from mtip.htis.types import QUOTE_MINTS
from mtip.wie.cluster import cohort_cluster, connected_components
from mtip.wie.funding import (
    common_funding_edges,
    direct_funding_edges,
    funding_cohorts,
    funding_hops,
    hop_funding_edges,
    multi_hop_paths,
)
from mtip.wie.types import (
    COEXECUTE_WINDOW_SECONDS,
    COTRADE_WINDOW_SECONDS,
    EARLY_BUY_WINDOW_SECONDS,
    MAX_PAIRWISE_COHORT,
    evidence_payload,
    is_infrastructure_address,
)


def _parse_time(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, int):
        try:
            return datetime.fromtimestamp(value)
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str) and value:
        if value.isdigit():
            return _parse_time(int(value))
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def _seconds_apart(left: object, right: object) -> float | None:
    first = _parse_time(left)
    second = _parse_time(right)
    if first is None or second is None:
        return None
    if first.tzinfo is None and second.tzinfo is not None:
        first = first.replace(tzinfo=second.tzinfo)
    if second.tzinfo is None and first.tzinfo is not None:
        second = second.replace(tzinfo=first.tzinfo)
    return abs((first - second).total_seconds())


def _acquisitions(parsed_transactions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for parsed in parsed_transactions:
        if not parsed.get("parsed") or parsed.get("status") != "confirmed":
            continue
        for delta in parsed.get("token_deltas") or []:
            if not isinstance(delta, dict):
                continue
            owner = delta.get("owner")
            mint = delta.get("mint")
            change = delta.get("delta")
            if not isinstance(owner, str) or not isinstance(mint, str):
                continue
            if mint in QUOTE_MINTS or is_infrastructure_address(owner):
                continue
            if not isinstance(change, int) or change <= 0:
                continue
            rows.append(
                {
                    "wallet": owner,
                    "mint": mint,
                    "delta": change,
                    "tx_hash": parsed.get("tx_hash"),
                    "block_time": parsed.get("block_time"),
                    "slot": parsed.get("slot"),
                }
            )
    return rows


def _pair_key(left: str, right: str) -> tuple[str, str]:
    return (left, right) if left < right else (right, left)


def co_trade_edges(acquisitions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_mint: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in acquisitions:
        by_mint[row["mint"]].append(row)
    shared: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    executed: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for mint, rows in by_mint.items():
        for index, left in enumerate(rows):
            for right in rows[index + 1 :]:
                if left["wallet"] == right["wallet"]:
                    continue
                pair = _pair_key(left["wallet"], right["wallet"])
                same_tx = left.get("tx_hash") and left.get("tx_hash") == right.get("tx_hash")
                same_slot = isinstance(left.get("slot"), int) and left.get("slot") == right.get(
                    "slot"
                )
                gap = _seconds_apart(left.get("block_time"), right.get("block_time"))
                observation = {
                    "mint": mint,
                    "left_tx": left.get("tx_hash"),
                    "right_tx": right.get("tx_hash"),
                    "slot_left": left.get("slot"),
                    "slot_right": right.get("slot"),
                    "seconds_apart": gap,
                }
                if same_tx or same_slot or (gap is not None and gap <= COEXECUTE_WINDOW_SECONDS):
                    executed[pair].append(observation)
                if same_tx or (gap is not None and gap <= COTRADE_WINDOW_SECONDS):
                    shared[pair].append(observation)
                elif gap is None and same_slot:
                    shared[pair].append(observation)
    edges: list[dict[str, Any]] = []
    for pair, observations in shared.items():
        mints = sorted({str(item["mint"]) for item in observations})
        strength = "probable" if len(mints) >= 2 else "weak"
        edges.append(
            {
                "source": pair[0],
                "target": pair[1],
                "relationship_type": "co_traded",
                "strength": strength,
                "evidence": evidence_payload(
                    method="shared_token_acquisition",
                    mint_count=len(mints),
                    mints=mints,
                    observation_count=len(observations),
                    window_seconds=COTRADE_WINDOW_SECONDS,
                    observations=observations[:8],
                ),
            }
        )
        if len(mints) >= 3:
            edges.append(
                {
                    "source": pair[0],
                    "target": pair[1],
                    "relationship_type": "coordinated_trading",
                    "strength": "probable",
                    "evidence": evidence_payload(
                        method="repeated_co_trading",
                        mint_count=len(mints),
                        mints=mints,
                    ),
                }
            )
    for pair, observations in executed.items():
        edges.append(
            {
                "source": pair[0],
                "target": pair[1],
                "relationship_type": "co_executed",
                "strength": "probable"
                if any(
                    item.get("seconds_apart") == 0
                    or item.get("slot_left") == item.get("slot_right")
                    for item in observations
                )
                else "weak",
                "evidence": evidence_payload(
                    method="temporal_co_execution",
                    observation_count=len(observations),
                    window_seconds=COEXECUTE_WINDOW_SECONDS,
                    observations=observations[:8],
                ),
            }
        )
    return edges


def launch_relationships(
    *,
    launches: list[dict[str, Any]],
    holders: list[dict[str, Any]],
    acquisitions: list[dict[str, Any]],
    funding_edges: list[dict[str, Any]],
    wallet_labels: dict[str, list[str]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    labels = wallet_labels or {}
    holders_by_mint: dict[str, set[str]] = defaultdict(set)
    for holder in holders:
        mint = holder.get("mint")
        wallet = holder.get("wallet")
        if (
            isinstance(mint, str)
            and isinstance(wallet, str)
            and not is_infrastructure_address(wallet)
        ):
            holders_by_mint[mint].add(wallet)
    funded = {
        (edge["source"], edge["target"])
        for edge in funding_edges
        if edge.get("relationship_type") == "funded_by" and edge.get("strength") == "verified"
    }
    edges: list[dict[str, Any]] = []
    clusters: list[dict[str, Any]] = []
    token_links: list[dict[str, Any]] = []
    participation: dict[str, set[str]] = defaultdict(set)
    early_by_launch: dict[str, set[str]] = defaultdict(set)

    for launch in launches:
        mint = launch.get("mint")
        deployer = launch.get("deployer")
        launched_at = launch.get("launched_at")
        if not isinstance(mint, str):
            continue
        if isinstance(deployer, str) and not is_infrastructure_address(deployer):
            token_links.append(
                {
                    "wallet": deployer,
                    "mint": mint,
                    "role": "deployer",
                    "strength": "verified",
                    "evidence": evidence_payload(method="launch_deployer", mint=mint),
                }
            )
            participation[deployer].add(mint)
        early: set[str] = set()
        timed = False
        for row in acquisitions:
            if row["mint"] != mint:
                continue
            gap = _seconds_apart(row.get("block_time"), launched_at)
            if gap is not None and launched_at is not None and gap <= EARLY_BUY_WINDOW_SECONDS:
                early.add(row["wallet"])
                timed = True
        if not early:
            early = set(holders_by_mint.get(mint, set()))
            if isinstance(deployer, str):
                early.discard(deployer)
        for wallet in early:
            participation[wallet].add(mint)
            token_links.append(
                {
                    "wallet": wallet,
                    "mint": mint,
                    "role": "early_buyer" if timed else "holder",
                    "strength": "probable" if timed else "weak",
                    "evidence": evidence_payload(
                        method="early_acquisition" if timed else "holder_snapshot",
                        mint=mint,
                        window_seconds=EARLY_BUY_WINDOW_SECONDS if timed else None,
                    ),
                }
            )
        members = sorted(early)
        early_by_launch[mint] = set(members)
        cluster = cohort_cluster(
            "early_buyer",
            members,
            confidence="probable" if timed else "weak",
            method="early_buyer_window" if timed else "shared_holder_snapshot",
            evidence={"mint": mint, "timed": timed, "member_count": len(members)},
        )
        if cluster is not None:
            clusters.append(cluster)
        if len(members) <= MAX_PAIRWISE_COHORT:
            for index, left in enumerate(members):
                for right in members[index + 1 :]:
                    edges.append(
                        {
                            "source": left,
                            "target": right,
                            "relationship_type": "early_buyer" if timed else "shared_holder",
                            "strength": "probable" if timed else "weak",
                            "evidence": evidence_payload(
                                method="shared_launch_participation",
                                mint=mint,
                                timed=timed,
                            ),
                        }
                    )
        if isinstance(deployer, str):
            for buyer in members:
                if buyer == deployer:
                    continue
                transferred = (deployer, buyer) in funded or (buyer, deployer) in funded
                insider = "insider_associated" in labels.get(buyer, [])
                if transferred:
                    strength = "verified"
                    method = "deployer_funded_early_buyer"
                elif timed or insider:
                    strength = "probable"
                    method = "deployer_early_buyer_window"
                else:
                    strength = "weak"
                    method = "deployer_holder_snapshot"
                edges.append(
                    {
                        "source": deployer,
                        "target": buyer,
                        "relationship_type": "developer_insider",
                        "strength": strength,
                        "evidence": evidence_payload(
                            method=method,
                            mint=mint,
                            funded=transferred,
                            insider_classification=insider,
                            timed=timed,
                        ),
                    }
                )

    for holder in holders:
        mint = holder.get("mint")
        wallet = holder.get("wallet")
        if (
            isinstance(mint, str)
            and isinstance(wallet, str)
            and not is_infrastructure_address(wallet)
        ):
            token_links.append(
                {
                    "wallet": wallet,
                    "mint": mint,
                    "role": "holder",
                    "strength": "verified",
                    "evidence": evidence_payload(method="token_holder_snapshot", mint=mint),
                }
            )

    pair_mints: dict[tuple[str, str], set[str]] = defaultdict(set)
    mint_wallets: dict[str, set[str]] = defaultdict(set)
    for wallet, mints in participation.items():
        for mint in mints:
            mint_wallets[mint].add(wallet)
    for mint, wallets in mint_wallets.items():
        ordered = sorted(wallets)
        for index, left in enumerate(ordered):
            for right in ordered[index + 1 :]:
                pair_mints[_pair_key(left, right)].add(mint)
    for pair, mints in pair_mints.items():
        if len(mints) < 2:
            continue
        edges.append(
            {
                "source": pair[0],
                "target": pair[1],
                "relationship_type": "repeated_launch",
                "strength": "probable",
                "evidence": evidence_payload(
                    method="repeated_launch_participation",
                    mint_count=len(mints),
                    mints=sorted(mints),
                ),
            }
        )
    repeated_edges = [edge for edge in edges if edge.get("relationship_type") == "repeated_launch"]
    for cluster in connected_components(repeated_edges, min_strength="probable"):
        cluster["cluster_type"] = "repeated_launch"
        cluster["method"] = "repeated_launch_participation"
        clusters.append(cluster)
    return edges, clusters, token_links


def merge_edges(edges: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[tuple[str, str, str], dict[str, Any]] = {}
    rank = {"verified": 3, "probable": 2, "weak": 1}
    for edge in edges:
        source = str(edge["source"])
        target = str(edge["target"])
        if source == target:
            continue
        if source > target and edge["relationship_type"] not in {"funded_by", "funded_by_hop"}:
            source, target = target, source
        key = (source, target, str(edge["relationship_type"]))
        current = merged.get(key)
        if current is None or rank.get(str(edge["strength"]), 0) > rank.get(
            str(current["strength"]), 0
        ):
            merged[key] = {**edge, "source": source, "target": target}
    return list(merged.values())


def build_graph(
    *,
    parsed_transactions: list[dict[str, Any]],
    launches: list[dict[str, Any]] | None = None,
    holders: list[dict[str, Any]] | None = None,
    wallet_labels: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    hops = funding_hops(parsed_transactions)
    funding_edges = direct_funding_edges(hops)
    paths = multi_hop_paths(hops)
    acquisitions = _acquisitions(parsed_transactions)
    launch_edges, launch_clusters, token_links = launch_relationships(
        launches=launches or [],
        holders=holders or [],
        acquisitions=acquisitions,
        funding_edges=funding_edges,
        wallet_labels=wallet_labels,
    )
    token_transfers = []
    for parsed in parsed_transactions:
        if parsed.get("status") != "confirmed":
            continue
        for transfer in parsed.get("transfers") or []:
            if transfer.get("kind") == "token":
                token_transfers.append(
                    {
                        "source": transfer["source"],
                        "target": transfer["destination"],
                        "relationship_type": "interacted",
                        "strength": "verified",
                        "evidence": evidence_payload(
                            method="parsed_token_transfer",
                            mint=transfer.get("mint"),
                            tx_hash=parsed.get("tx_hash"),
                        ),
                    }
                )
    edges = merge_edges(
        [
            *funding_edges,
            *hop_funding_edges(paths),
            *common_funding_edges(hops),
            *co_trade_edges(acquisitions),
            *launch_edges,
            *token_transfers,
        ]
    )
    clusters = [
        *connected_components(edges, min_strength="probable"),
        *funding_cohorts(hops),
        *launch_clusters,
    ]
    coordinated_members = sorted(
        {edge["source"] for edge in edges if edge["relationship_type"] == "coordinated_trading"}
        | {edge["target"] for edge in edges if edge["relationship_type"] == "coordinated_trading"}
    )
    coordinated = cohort_cluster(
        "coordinated_trading",
        coordinated_members,
        confidence="probable",
        method="repeated_co_trading",
        evidence={"member_count": len(coordinated_members)},
    )
    if coordinated is not None:
        clusters.append(coordinated)
    nodes = sorted(
        {edge["source"] for edge in edges}
        | {edge["target"] for edge in edges}
        | {member for cluster in clusters for member in cluster["members"]}
    )
    return {
        "nodes": nodes,
        "edges": edges,
        "clusters": clusters,
        "funding_paths": paths,
        "token_links": token_links,
        "funding_hops": hops,
        "acquisition_count": len(acquisitions),
        "identity_attribution": False,
    }
