"""Persist WIE clusters, relationships, funding paths, token links, and scores."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.core.time import utcnow
from mtip.db.models.chains import Chain
from mtip.db.models.wallets import Wallet, WalletCluster, WalletClusterMember, WalletRelationship
from mtip.db.models.wie import WalletFundingPath, WalletTokenLink
from mtip.ingestion.persist import IngestionStore
from mtip.wie.cluster import cluster_name
from mtip.wie.types import evidence_payload


def _decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


class WieStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.ingest = IngestionStore(session)

    async def chain(self, slug: str = "solana") -> Chain:
        return await self.ingest.chain(slug)

    async def wallet_map(self, slug: str = "solana") -> dict[str, Wallet]:
        chain = await self.chain(slug)
        rows = (await self.session.scalars(select(Wallet).where(Wallet.chain_id == chain.id))).all()
        return {row.address: row for row in rows}

    async def ensure_wallet(self, address: str, *, slug: str = "solana") -> Wallet:
        return await self.ingest.upsert_wallet(slug, address)

    async def replace_graph(
        self,
        *,
        edges: list[dict[str, Any]],
        clusters: list[dict[str, Any]],
        funding_paths: list[dict[str, Any]],
        token_links: list[dict[str, Any]],
        reputations: dict[str, dict[str, Any]],
        fingerprints: dict[str, dict[str, Any]],
        token_ids: dict[str, Any],
        slug: str = "solana",
    ) -> dict[str, int]:
        chain = await self.chain(slug)
        wallets = await self.wallet_map(slug)
        addresses = {
            *(edge["source"] for edge in edges),
            *(edge["target"] for edge in edges),
            *(member for cluster in clusters for member in cluster.get("members") or []),
            *(path["source"] for path in funding_paths),
            *(path["target"] for path in funding_paths),
            *(link["wallet"] for link in token_links),
            *reputations,
            *fingerprints,
        }
        for address in sorted(addresses):
            if address not in wallets:
                wallets[address] = await self.ensure_wallet(address, slug=slug)

        cluster_ids = (
            await self.session.scalars(
                select(WalletCluster.id).where(WalletCluster.chain_id == chain.id)
            )
        ).all()
        if cluster_ids:
            await self.session.execute(
                delete(WalletClusterMember).where(WalletClusterMember.cluster_id.in_(cluster_ids))
            )
        await self.session.execute(delete(WalletCluster).where(WalletCluster.chain_id == chain.id))
        await self.session.execute(
            delete(WalletRelationship).where(WalletRelationship.chain_id == chain.id)
        )
        await self.session.execute(
            delete(WalletFundingPath).where(WalletFundingPath.chain_id == chain.id)
        )
        await self.session.execute(
            delete(WalletTokenLink).where(WalletTokenLink.chain_id == chain.id)
        )
        await self.session.flush()

        now = utcnow()
        relationship_count = 0
        for edge in edges:
            source = wallets.get(edge["source"])
            target = wallets.get(edge["target"])
            if source is None or target is None or source.id == target.id:
                continue
            raw_evidence = edge.get("evidence")
            evidence: dict[str, Any] = raw_evidence if isinstance(raw_evidence, dict) else {}
            stored_evidence = (
                evidence
                if evidence.get("identity_attribution") is False
                else evidence_payload(**evidence)
            )
            self.session.add(
                WalletRelationship(
                    chain_id=chain.id,
                    source_wallet_id=source.id,
                    target_wallet_id=target.id,
                    relationship_type=str(edge["relationship_type"])[:64],
                    strength=str(edge["strength"]),
                    evidence=stored_evidence,
                    first_observed_at=now,
                    last_observed_at=now,
                )
            )
            relationship_count += 1

        cluster_count = 0
        for cluster in clusters:
            members = [
                wallets[address] for address in cluster.get("members") or [] if address in wallets
            ]
            if len(members) < 2:
                continue
            row = WalletCluster(
                chain_id=chain.id,
                name=cluster_name(str(cluster["cluster_type"]), [item.address for item in members]),
                cluster_type=str(cluster["cluster_type"])[:64],
                confidence=str(cluster["confidence"]),
                method=str(cluster["method"])[:64],
                evidence=cluster.get("evidence")
                if isinstance(cluster.get("evidence"), dict)
                else evidence_payload(method=str(cluster.get("method"))),
                member_count=len(members),
            )
            self.session.add(row)
            await self.session.flush()
            for member in members:
                self.session.add(
                    WalletClusterMember(
                        cluster_id=row.id,
                        wallet_id=member.id,
                        membership_confidence=str(cluster["confidence"]),
                        evidence=evidence_payload(
                            method=str(cluster["method"]),
                            cluster_type=str(cluster["cluster_type"]),
                        ),
                    )
                )
            cluster_count += 1

        path_count = 0
        for path in funding_paths:
            source = wallets.get(path["source"])
            target = wallets.get(path["target"])
            if source is None or target is None or source.id == target.id:
                continue
            self.session.add(
                WalletFundingPath(
                    chain_id=chain.id,
                    source_wallet_id=source.id,
                    target_wallet_id=target.id,
                    hop_count=int(path["hop_count"]),
                    asset=str(path.get("asset") or "SOL")[:64],
                    strength=str(path["strength"]),
                    path=path.get("path") if isinstance(path.get("path"), list) else [],
                    evidence=path.get("evidence")
                    if isinstance(path.get("evidence"), dict)
                    else evidence_payload(method="multi_hop_funding"),
                    observed_at=now,
                )
            )
            path_count += 1

        link_count = 0
        seen_links: set[tuple[str, str, str]] = set()
        for link in token_links:
            wallet = wallets.get(link["wallet"])
            token_id = token_ids.get(link["mint"])
            role = str(link["role"])
            key = (str(link["wallet"]), str(link["mint"]), role)
            if wallet is None or token_id is None or key in seen_links:
                continue
            seen_links.add(key)
            self.session.add(
                WalletTokenLink(
                    chain_id=chain.id,
                    wallet_id=wallet.id,
                    token_id=token_id,
                    role=role[:32],
                    strength=str(link["strength"]),
                    evidence=link.get("evidence")
                    if isinstance(link.get("evidence"), dict)
                    else evidence_payload(method="wallet_token_link"),
                    first_observed_at=now,
                    last_observed_at=now,
                )
            )
            link_count += 1

        scored = 0
        for address, reputation in reputations.items():
            wallet = wallets.get(address)
            if wallet is None:
                continue
            wallet.reputation_score = _decimal(reputation.get("score"))
            wallet.reputation = reputation
            fingerprint = fingerprints.get(address)
            if fingerprint is not None:
                wallet.fingerprint = fingerprint
            scored += 1
        for address, fingerprint in fingerprints.items():
            wallet = wallets.get(address)
            if wallet is None:
                continue
            wallet.fingerprint = fingerprint
        await self.session.flush()
        return {
            "relationships": relationship_count,
            "clusters": cluster_count,
            "funding_paths": path_count,
            "token_links": link_count,
            "scored_wallets": scored,
        }
