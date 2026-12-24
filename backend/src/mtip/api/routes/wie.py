"""WIE cluster, graph, funding provenance, and reputation APIs."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from mtip.api.deps import db_session
from mtip.cache.redis import get_redis
from mtip.config import get_settings
from mtip.db.models.chains import Chain
from mtip.db.models.market import Token
from mtip.db.models.wallets import Wallet, WalletCluster, WalletClusterMember, WalletRelationship
from mtip.db.models.wie import WalletFundingPath, WalletTokenLink
from mtip.htis.addresses import normalize_solana_address
from mtip.wie.types import STRENGTHS, claim_identity, meets_min_strength

router = APIRouter(prefix="/api/v1/wie", tags=["wie"])


def _wallet_node(wallet: Wallet, chain_slug: str) -> dict[str, Any]:
    return {
        "id": str(wallet.id),
        "chain": chain_slug,
        "address": wallet.address,
        "label": wallet.label,
        "classifications": wallet.classifications or [],
        "reputation_score": str(wallet.reputation_score)
        if wallet.reputation_score is not None
        else None,
        "reputation": wallet.reputation or {},
        "fingerprint": wallet.fingerprint or {},
        "identity": claim_identity(wallet.address),
    }


@router.get("/status")
async def wie_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    settings = get_settings()
    redis = get_redis()
    heartbeat_ok = await redis.get("mtip:wie:heartbeat") is not None
    cluster_count = await session.scalar(select(func.count()).select_from(WalletCluster))
    relationship_count = await session.scalar(select(func.count()).select_from(WalletRelationship))
    path_count = await session.scalar(select(func.count()).select_from(WalletFundingPath))
    link_count = await session.scalar(select(func.count()).select_from(WalletTokenLink))
    scored = await session.scalar(
        select(func.count()).select_from(Wallet).where(Wallet.reputation_score.is_not(None))
    )
    strengths = {
        strength: int(
            await session.scalar(
                select(func.count())
                .select_from(WalletRelationship)
                .where(WalletRelationship.strength == strength)
            )
            or 0
        )
        for strength in STRENGTHS
    }
    return {
        "phase": 5,
        "enabled": settings.wie_enabled,
        "heartbeat_ok": heartbeat_ok,
        "clusters": int(cluster_count or 0),
        "relationships": int(relationship_count or 0),
        "funding_paths": int(path_count or 0),
        "token_links": int(link_count or 0),
        "scored_wallets": int(scored or 0),
        "strengths": strengths,
        "identity_attribution": False,
    }


@router.get("/clusters")
async def list_clusters(
    session: AsyncSession = Depends(db_session),
    min_strength: str = Query(default="weak"),
    cluster_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    if min_strength not in STRENGTHS:
        raise HTTPException(
            status_code=400, detail="min_strength must be verified, probable, or weak"
        )
    allowed = [strength for strength in STRENGTHS if meets_min_strength(strength, min_strength)]
    stmt = select(WalletCluster, Chain.slug).join(Chain, Chain.id == WalletCluster.chain_id)
    stmt = stmt.where(WalletCluster.confidence.in_(allowed))
    if cluster_type:
        stmt = stmt.where(WalletCluster.cluster_type == cluster_type)
    rows = (
        await session.execute(stmt.order_by(WalletCluster.member_count.desc()).limit(limit))
    ).all()
    members_by_cluster: dict[Any, list[tuple[WalletClusterMember, Wallet]]] = {
        cluster.id: [] for cluster, _slug in rows
    }
    if rows:
        member_rows = (
            await session.execute(
                select(WalletClusterMember, Wallet)
                .join(Wallet, Wallet.id == WalletClusterMember.wallet_id)
                .where(WalletClusterMember.cluster_id.in_([cluster.id for cluster, _slug in rows]))
            )
        ).all()
        for member, wallet in member_rows:
            members_by_cluster.setdefault(member.cluster_id, []).append((member, wallet))
    clusters = []
    for cluster, slug in rows:
        members = members_by_cluster.get(cluster.id, [])
        clusters.append(
            {
                "id": str(cluster.id),
                "chain": slug,
                "name": cluster.name,
                "cluster_type": cluster.cluster_type,
                "confidence": cluster.confidence,
                "method": cluster.method,
                "member_count": cluster.member_count,
                "evidence": cluster.evidence,
                "identity": claim_identity(),
                "members": [
                    {
                        "address": wallet.address,
                        "membership_confidence": member.membership_confidence,
                        "evidence": member.evidence,
                    }
                    for member, wallet in members
                ],
            }
        )
    return {
        "clusters": clusters,
        "count": len(clusters),
        "empty_reason": None
        if clusters
        else "No wallet clusters have been persisted from observed chain evidence yet.",
    }


@router.get("/clusters/{cluster_id}")
async def get_cluster(
    cluster_id: UUID, session: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    cluster = await session.get(WalletCluster, cluster_id)
    if cluster is None:
        raise HTTPException(status_code=404, detail="cluster not found")
    chain = await session.get(Chain, cluster.chain_id)
    members = (
        await session.execute(
            select(WalletClusterMember, Wallet)
            .join(Wallet, Wallet.id == WalletClusterMember.wallet_id)
            .where(WalletClusterMember.cluster_id == cluster.id)
        )
    ).all()
    return {
        "id": str(cluster.id),
        "chain": chain.slug if chain is not None else None,
        "name": cluster.name,
        "cluster_type": cluster.cluster_type,
        "confidence": cluster.confidence,
        "method": cluster.method,
        "member_count": cluster.member_count,
        "evidence": cluster.evidence,
        "identity": claim_identity(),
        "members": [
            {
                **_wallet_node(wallet, chain.slug if chain is not None else "solana"),
                "membership_confidence": member.membership_confidence,
                "member_evidence": member.evidence,
            }
            for member, wallet in members
        ],
    }


@router.get("/graph")
async def relationship_graph(
    session: AsyncSession = Depends(db_session),
    min_strength: str = Query(default="weak"),
    wallet: str | None = Query(default=None),
    relationship_type: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
) -> dict[str, Any]:
    if min_strength not in STRENGTHS:
        raise HTTPException(
            status_code=400, detail="min_strength must be verified, probable, or weak"
        )
    source_wallet = aliased(Wallet)
    target_wallet = aliased(Wallet)
    stmt = (
        select(WalletRelationship, source_wallet, target_wallet, Chain.slug)
        .join(source_wallet, source_wallet.id == WalletRelationship.source_wallet_id)
        .join(target_wallet, target_wallet.id == WalletRelationship.target_wallet_id)
        .join(Chain, Chain.id == WalletRelationship.chain_id)
    )
    if relationship_type:
        stmt = stmt.where(WalletRelationship.relationship_type == relationship_type)
    if wallet:
        normalized = normalize_solana_address(wallet)
        if normalized is None:
            raise HTTPException(status_code=400, detail="invalid wallet address")
        stmt = stmt.where(
            or_(source_wallet.address == normalized, target_wallet.address == normalized)
        )
    allowed = [strength for strength in STRENGTHS if meets_min_strength(strength, min_strength)]
    per_tier = max(1, limit // max(len(allowed), 1))
    rows: list[Any] = []
    seen_ids: set[Any] = set()
    for strength in allowed:
        tier_rows = (
            await session.execute(
                stmt.where(WalletRelationship.strength == strength)
                .order_by(WalletRelationship.last_observed_at.desc().nulls_last())
                .limit(per_tier)
            )
        ).all()
        for row in tier_rows:
            if row[0].id in seen_ids:
                continue
            seen_ids.add(row[0].id)
            rows.append(row)
    if len(rows) < limit:
        extras = (
            await session.execute(
                stmt.where(WalletRelationship.strength.in_(allowed))
                .order_by(WalletRelationship.last_observed_at.desc().nulls_last())
                .limit(limit)
            )
        ).all()
        for row in extras:
            if row[0].id in seen_ids:
                continue
            seen_ids.add(row[0].id)
            rows.append(row)
            if len(rows) >= limit:
                break
    edges = []
    nodes: dict[str, dict[str, Any]] = {}
    for relationship, source, target, slug in rows[:limit]:
        nodes[source.address] = _wallet_node(source, slug)
        nodes[target.address] = _wallet_node(target, slug)
        edges.append(
            {
                "id": str(relationship.id),
                "source": source.address,
                "target": target.address,
                "relationship_type": relationship.relationship_type,
                "strength": relationship.strength,
                "evidence": relationship.evidence,
                "identity_attribution": False,
                "first_observed_at": (
                    relationship.first_observed_at.isoformat()
                    if relationship.first_observed_at
                    else None
                ),
                "last_observed_at": (
                    relationship.last_observed_at.isoformat()
                    if relationship.last_observed_at
                    else None
                ),
            }
        )
    total_matching = await session.scalar(
        select(func.count())
        .select_from(WalletRelationship)
        .where(WalletRelationship.strength.in_(allowed))
    )
    return {
        "nodes": list(nodes.values()),
        "edges": edges,
        "count": len(edges),
        "matched": int(total_matching or 0),
        "truncated": int(total_matching or 0) > len(edges),
        "min_strength": min_strength,
        "identity_attribution": False,
        "empty_reason": None
        if edges
        else "No wallet relationships match the current confidence filter.",
    }


@router.get("/wallets/{address}")
async def wallet_intelligence(
    address: str, session: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    normalized = normalize_solana_address(address)
    if normalized is None:
        raise HTTPException(status_code=400, detail="invalid wallet address")
    row = (
        await session.execute(
            select(Wallet, Chain.slug)
            .join(Chain, Chain.id == Wallet.chain_id)
            .where(Wallet.address == normalized)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="wallet not found")
    wallet, slug = row
    memberships = (
        await session.execute(
            select(WalletClusterMember, WalletCluster)
            .join(WalletCluster, WalletCluster.id == WalletClusterMember.cluster_id)
            .where(WalletClusterMember.wallet_id == wallet.id)
            .limit(200)
        )
    ).all()
    links = (
        await session.execute(
            select(WalletTokenLink, Token)
            .join(Token, Token.id == WalletTokenLink.token_id)
            .where(WalletTokenLink.wallet_id == wallet.id)
            .limit(200)
        )
    ).all()
    return {
        **_wallet_node(wallet, slug),
        "clusters": [
            {
                "id": str(cluster.id),
                "name": cluster.name,
                "cluster_type": cluster.cluster_type,
                "confidence": cluster.confidence,
                "membership_confidence": member.membership_confidence,
            }
            for member, cluster in memberships
        ],
        "token_links": [
            {
                "mint": token.address,
                "symbol": token.symbol,
                "role": link.role,
                "strength": link.strength,
                "evidence": link.evidence,
            }
            for link, token in links
        ],
    }


@router.get("/wallets/{address}/funding")
async def wallet_funding(
    address: str,
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=100, ge=1, le=300),
) -> dict[str, Any]:
    normalized = normalize_solana_address(address)
    if normalized is None:
        raise HTTPException(status_code=400, detail="invalid wallet address")
    wallet = await session.scalar(select(Wallet).where(Wallet.address == normalized))
    if wallet is None:
        raise HTTPException(status_code=404, detail="wallet not found")
    source_wallet = aliased(Wallet)
    target_wallet = aliased(Wallet)
    inbound = (
        await session.execute(
            select(WalletRelationship, source_wallet)
            .join(source_wallet, source_wallet.id == WalletRelationship.source_wallet_id)
            .where(
                WalletRelationship.target_wallet_id == wallet.id,
                WalletRelationship.relationship_type.in_(("funded_by", "funded_by_hop")),
            )
            .limit(limit)
        )
    ).all()
    outbound = (
        await session.execute(
            select(WalletRelationship, target_wallet)
            .join(target_wallet, target_wallet.id == WalletRelationship.target_wallet_id)
            .where(
                WalletRelationship.source_wallet_id == wallet.id,
                WalletRelationship.relationship_type.in_(("funded_by", "funded_by_hop")),
            )
            .limit(limit)
        )
    ).all()
    paths = (
        await session.execute(
            select(WalletFundingPath, source_wallet, target_wallet)
            .join(source_wallet, source_wallet.id == WalletFundingPath.source_wallet_id)
            .join(target_wallet, target_wallet.id == WalletFundingPath.target_wallet_id)
            .where(
                or_(
                    WalletFundingPath.source_wallet_id == wallet.id,
                    WalletFundingPath.target_wallet_id == wallet.id,
                )
            )
            .limit(limit)
        )
    ).all()
    return {
        "address": wallet.address,
        "identity": claim_identity(wallet.address),
        "inbound": [
            {
                "source": source.address,
                "relationship_type": relationship.relationship_type,
                "strength": relationship.strength,
                "evidence": relationship.evidence,
            }
            for relationship, source in inbound
        ],
        "outbound": [
            {
                "target": target.address,
                "relationship_type": relationship.relationship_type,
                "strength": relationship.strength,
                "evidence": relationship.evidence,
            }
            for relationship, target in outbound
        ],
        "paths": [
            {
                "source": source.address,
                "target": target.address,
                "hop_count": path.hop_count,
                "asset": path.asset,
                "strength": path.strength,
                "path": path.path,
                "evidence": path.evidence,
            }
            for path, source, target in paths
        ],
        "empty_reason": None
        if inbound or outbound or paths
        else "No funding provenance has been observed for this wallet.",
    }


@router.get("/wallets/{address}/reputation")
async def wallet_reputation(
    address: str, session: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    normalized = normalize_solana_address(address)
    if normalized is None:
        raise HTTPException(status_code=400, detail="invalid wallet address")
    wallet = await session.scalar(select(Wallet).where(Wallet.address == normalized))
    if wallet is None:
        raise HTTPException(status_code=404, detail="wallet not found")
    return {
        "address": wallet.address,
        "reputation_score": str(wallet.reputation_score)
        if wallet.reputation_score is not None
        else None,
        "reputation": wallet.reputation or {},
        "fingerprint": wallet.fingerprint or {},
        "identity": claim_identity(wallet.address),
        "empty_reason": None
        if wallet.reputation_score is not None
        else "Reputation has not been scored from observed history yet.",
    }


@router.get("/token-links")
async def token_links(
    session: AsyncSession = Depends(db_session),
    wallet: str | None = Query(default=None),
    mint: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=300),
) -> dict[str, Any]:
    stmt = (
        select(WalletTokenLink, Wallet, Token)
        .join(Wallet, Wallet.id == WalletTokenLink.wallet_id)
        .join(Token, Token.id == WalletTokenLink.token_id)
    )
    if wallet:
        normalized = normalize_solana_address(wallet)
        if normalized is None:
            raise HTTPException(status_code=400, detail="invalid wallet address")
        stmt = stmt.where(Wallet.address == normalized)
    if mint:
        stmt = stmt.where(Token.address == mint)
    rows = (await session.execute(stmt.limit(limit))).all()
    links = [
        {
            "wallet": wallet_row.address,
            "mint": token.address,
            "symbol": token.symbol,
            "role": link.role,
            "strength": link.strength,
            "evidence": link.evidence,
            "identity_attribution": False,
        }
        for link, wallet_row, token in rows
    ]
    return {
        "links": links,
        "count": len(links),
        "empty_reason": None if links else "No wallet-to-token links have been persisted yet.",
    }
