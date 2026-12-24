"""Direct and multi-hop funding provenance from observed native and stablecoin transfers."""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any

from mtip.wie.types import (
    FUNDING_ASSETS,
    MAX_FUNDING_HOPS,
    MAX_PAIRWISE_COHORT,
    evidence_payload,
    is_infrastructure_address,
)


def funding_hops(parsed_transactions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    hops: list[dict[str, Any]] = []
    for parsed in parsed_transactions:
        if not parsed.get("parsed") or parsed.get("status") != "confirmed":
            continue
        for transfer in parsed.get("transfers") or []:
            if not isinstance(transfer, dict):
                continue
            asset = transfer.get("asset")
            source = transfer.get("source")
            destination = transfer.get("destination")
            if asset not in FUNDING_ASSETS:
                continue
            if not isinstance(source, str) or not isinstance(destination, str):
                continue
            if source == destination:
                continue
            if is_infrastructure_address(source) or is_infrastructure_address(destination):
                continue
            hops.append(
                {
                    "source": source,
                    "destination": destination,
                    "asset": asset,
                    "amount": transfer.get("amount"),
                    "tx_hash": parsed.get("tx_hash"),
                    "block_time": parsed.get("block_time"),
                    "slot": parsed.get("slot"),
                    "kind": transfer.get("kind"),
                }
            )
    return hops


def direct_funding_edges(hops: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for hop in hops:
        grouped[(hop["source"], hop["destination"])].append(hop)
    edges: list[dict[str, Any]] = []
    for (source, destination), rows in grouped.items():
        assets = sorted({str(row["asset"]) for row in rows})
        edges.append(
            {
                "source": source,
                "target": destination,
                "relationship_type": "funded_by",
                "strength": "verified",
                "evidence": evidence_payload(
                    method="parsed_transfer",
                    hop_count=1,
                    assets=assets,
                    transfer_count=len(rows),
                    tx_hashes=[row.get("tx_hash") for row in rows if row.get("tx_hash")],
                    observations=rows[:8],
                ),
            }
        )
        edges.append(
            {
                "source": source,
                "target": destination,
                "relationship_type": "interacted",
                "strength": "verified",
                "evidence": evidence_payload(
                    method="parsed_transfer",
                    assets=assets,
                    transfer_count=len(rows),
                    tx_hashes=[row.get("tx_hash") for row in rows if row.get("tx_hash")],
                ),
            }
        )
    return edges


def _adjacency(hops: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    graph: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen: set[tuple[str, str, str | None]] = set()
    for hop in hops:
        key = (hop["source"], hop["destination"], hop.get("tx_hash"))
        if key in seen:
            continue
        seen.add(key)
        graph[hop["source"]].append(hop)
    return graph


def multi_hop_paths(
    hops: list[dict[str, Any]], *, max_hops: int = MAX_FUNDING_HOPS
) -> list[dict[str, Any]]:
    graph = _adjacency(hops)
    paths: list[dict[str, Any]] = []
    sources = sorted(graph)
    for origin in sources:
        queue: deque[tuple[str, list[dict[str, Any]]]] = deque([(origin, [])])
        visited_depth: dict[str, int] = {origin: 0}
        while queue:
            node, path = queue.popleft()
            if len(path) >= max_hops:
                continue
            for hop in graph.get(node, []):
                nxt = hop["destination"]
                next_path = [*path, hop]
                depth = len(next_path)
                if nxt == origin:
                    continue
                previous = visited_depth.get(nxt)
                if previous is not None and previous <= depth:
                    continue
                visited_depth[nxt] = depth
                if depth >= 2:
                    complete = all(
                        item.get("tx_hash") and item.get("source") and item.get("destination")
                        for item in next_path
                    )
                    paths.append(
                        {
                            "source": origin,
                            "target": nxt,
                            "hop_count": depth,
                            "asset": next_path[0]["asset"],
                            "strength": "probable" if complete else "weak",
                            "path": [
                                {
                                    "source": item["source"],
                                    "destination": item["destination"],
                                    "asset": item["asset"],
                                    "tx_hash": item.get("tx_hash"),
                                    "amount": item.get("amount"),
                                }
                                for item in next_path
                            ],
                            "evidence": evidence_payload(
                                method="multi_hop_funding",
                                hop_count=depth,
                                complete=complete,
                                tx_hashes=[
                                    item.get("tx_hash") for item in next_path if item.get("tx_hash")
                                ],
                            ),
                        }
                    )
                queue.append((nxt, next_path))
    unique: dict[tuple[str, str, int], dict[str, Any]] = {}
    for item in paths:
        unique[(str(item["source"]), str(item["target"]), int(item["hop_count"]))] = item
    return list(unique.values())


def hop_funding_edges(paths: list[dict[str, Any]]) -> list[dict[str, Any]]:
    edges: list[dict[str, Any]] = []
    for path in paths:
        if path["hop_count"] < 2:
            continue
        edges.append(
            {
                "source": path["source"],
                "target": path["target"],
                "relationship_type": "funded_by_hop",
                "strength": path["strength"],
                "evidence": path["evidence"],
            }
        )
    return edges


def common_funding_edges(hops: list[dict[str, Any]]) -> list[dict[str, Any]]:
    recipients: dict[str, set[str]] = defaultdict(set)
    evidence_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for hop in hops:
        recipients[hop["source"]].add(hop["destination"])
        evidence_rows[hop["source"]].append(hop)
    edges: list[dict[str, Any]] = []
    for funder, wallets in recipients.items():
        members = sorted(wallets)
        if len(members) < 2 or len(members) > MAX_PAIRWISE_COHORT:
            continue
        for index, left in enumerate(members):
            for right in members[index + 1 :]:
                edges.append(
                    {
                        "source": left,
                        "target": right,
                        "relationship_type": "common_funding_source",
                        "strength": "probable",
                        "evidence": evidence_payload(
                            method="shared_direct_funder",
                            funder=funder,
                            hop_count=1,
                            tx_hashes=[
                                row.get("tx_hash")
                                for row in evidence_rows[funder]
                                if row.get("destination") in {left, right} and row.get("tx_hash")
                            ],
                        ),
                    }
                )
    return edges


def funding_cohorts(hops: list[dict[str, Any]]) -> list[dict[str, Any]]:
    recipients: dict[str, set[str]] = defaultdict(set)
    for hop in hops:
        recipients[hop["source"]].add(hop["destination"])
    cohorts: list[dict[str, Any]] = []
    for funder, wallets in recipients.items():
        members = sorted(wallets)
        if len(members) < 2:
            continue
        cohorts.append(
            {
                "cluster_type": "funding_cohort",
                "confidence": "probable",
                "method": "shared_direct_funder",
                "members": members,
                "evidence": evidence_payload(
                    method="shared_direct_funder",
                    funder=funder,
                    member_count=len(members),
                ),
            }
        )
    return cohorts
