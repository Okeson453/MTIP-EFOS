"""Deterministic connected-component and cohort clustering."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from mtip.wie.types import MIN_CLUSTER_SIZE, STRENGTH_RANK, evidence_payload, weaker


def cluster_name(cluster_type: str, members: list[str]) -> str:
    digest = hashlib.sha256("|".join(sorted(members)).encode("utf-8")).hexdigest()[:16]
    return f"cluster:{cluster_type}:{digest}"


def _union_find(
    nodes: list[str],
) -> tuple[Callable[[str], str], Callable[[str, str], None]]:
    parent = {node: node for node in nodes}

    def find(item: str) -> str:
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    def union(left: str, right: str) -> None:
        root_left, root_right = find(left), find(right)
        if root_left != root_right:
            parent[root_right] = root_left

    return find, union


def connected_components(
    edges: list[dict[str, Any]], *, min_strength: str = "probable"
) -> list[dict[str, Any]]:
    usable = [
        edge
        for edge in edges
        if STRENGTH_RANK.get(str(edge.get("strength")), 0) >= STRENGTH_RANK.get(min_strength, 0)
    ]
    nodes = sorted(
        {str(edge["source"]) for edge in usable if edge.get("source")}
        | {str(edge["target"]) for edge in usable if edge.get("target")}
    )
    if not nodes:
        return []
    find, union = _union_find(nodes)
    pair_strength: dict[tuple[str, str], str] = {}
    for edge in usable:
        source = str(edge["source"])
        target = str(edge["target"])
        union(source, target)
        left, right = sorted((source, target))
        key = (left, right)
        current = pair_strength.get(key)
        strength = str(edge.get("strength"))
        pair_strength[key] = strength if current is None else weaker(current, strength)
    groups: dict[str, list[str]] = defaultdict(list)
    for node in nodes:
        groups[find(node)].append(node)
    clusters: list[dict[str, Any]] = []
    for members in groups.values():
        ordered = sorted(members)
        if len(ordered) < MIN_CLUSTER_SIZE:
            continue
        member_set = set(ordered)
        strengths = [
            strength
            for (left, right), strength in pair_strength.items()
            if left in member_set and right in member_set
        ]
        confidence = "verified"
        for strength in strengths:
            confidence = weaker(confidence, strength)
        clusters.append(
            {
                "cluster_type": "connected_component",
                "confidence": confidence,
                "method": "connected_components",
                "members": ordered,
                "evidence": evidence_payload(
                    method="connected_components",
                    min_strength=min_strength,
                    edge_count=len(strengths),
                    member_count=len(ordered),
                ),
            }
        )
    return clusters


def cohort_cluster(
    cluster_type: str,
    members: list[str],
    *,
    confidence: str,
    method: str,
    evidence: dict[str, Any],
) -> dict[str, Any] | None:
    ordered = sorted(set(members))
    if len(ordered) < MIN_CLUSTER_SIZE:
        return None
    return {
        "cluster_type": cluster_type,
        "confidence": confidence,
        "method": method,
        "members": ordered,
        "evidence": evidence_payload(**evidence),
    }
