"""SmartMoneyMapper: profitable wallets, independence, clusters, and consensus."""

from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.core.time import utcnow
from mtip.db.models.intel import WalletConsensusSignal, WalletIndependenceAssessment
from mtip.db.models.wallets import (
    Wallet,
    WalletCluster,
    WalletClusterMember,
    WalletPerformance,
    WalletRelationship,
)
from mtip.db.models.wie import WalletFundingPath, WalletTokenLink
from mtip.intel.consensus import consensus_decision
from mtip.intel.independence import pair_independence
from mtip.mse.smart_money import wallet_is_qualified
from mtip.mse.types import PURCHASE_ROLES


class SmartMoneyMapper:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def run_cycle(self) -> dict[str, Any]:
        now = utcnow()
        qualified = await self._qualified_wallets()
        relationships = await self._relationships()
        cluster_members, cluster_meta = await self._clusters()
        pair_count = await self._persist_independence(
            qualified, relationships, cluster_members, cluster_meta, now
        )
        clusters = await self._cluster_profitability(qualified)
        signals = await self._consensus(
            qualified, relationships, cluster_members, cluster_meta, now
        )
        funding = await self._common_funding()
        insiders = await self._labelled_wallets("insider_associated")
        snipers = await self._labelled_wallets("sniper")
        await self.session.flush()
        return {
            "qualified_wallets": len(qualified),
            "independence_pairs": pair_count,
            "clusters": clusters,
            "consensus_signals": signals,
            "common_funding_paths": funding,
            "insider_associated": insiders,
            "snipers": snipers,
            "auto_trade": False,
            "observed_at": now.isoformat(),
        }

    async def snapshot(self) -> dict[str, Any]:
        signals = (
            await self.session.scalars(
                select(WalletConsensusSignal).order_by(
                    WalletConsensusSignal.independent_wallet_count.desc()
                )
            )
        ).all()
        assessments = (
            await self.session.scalars(select(WalletIndependenceAssessment).limit(200))
        ).all()
        return {
            "consensus": [
                {
                    "token_id": str(row.token_id),
                    "independent_wallet_count": row.independent_wallet_count,
                    "action": row.action,
                    "auto_trade": False,
                    "wallet_addresses": row.wallet_addresses,
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in signals
            ],
            "independence": [
                {
                    "left_wallet_id": str(row.left_wallet_id),
                    "right_wallet_id": str(row.right_wallet_id),
                    "independent": row.independent,
                    "reason": row.reason,
                    "evidence": row.evidence,
                }
                for row in assessments
            ],
            "empty_reason": None
            if signals
            else "No independent smart-money consensus has been persisted yet.",
            "note": (
                "Consensus of three or more independent profitable wallets triggers "
                "investigation, not an automatic trade."
            ),
        }

    async def _qualified_wallets(self) -> list[dict[str, Any]]:
        wallets = (await self.session.scalars(select(Wallet))).all()
        qualified: list[dict[str, Any]] = []
        for wallet in wallets:
            perf = await self.session.scalar(
                select(WalletPerformance)
                .where(
                    WalletPerformance.wallet_id == wallet.id,
                    WalletPerformance.window == "90d",
                )
                .order_by(WalletPerformance.as_of.desc())
                .limit(1)
            )
            if perf is None:
                continue
            labels = [str(item) for item in (wallet.classifications or [])]
            if not wallet_is_qualified(
                wallet_complete=bool(wallet.data_complete),
                performance_complete=bool(perf.data_complete),
                profitable=bool(perf.profitable),
                includes_unrealized_only=bool(perf.includes_unrealized_only),
                classifications=labels,
            ):
                continue
            qualified.append(
                {
                    "wallet_id": wallet.id,
                    "address": wallet.address,
                    "realized_pnl_usd": perf.realized_pnl_usd,
                    "classifications": labels,
                }
            )
        qualified.sort(
            key=lambda row: Decimal(row["realized_pnl_usd"] or 0),
            reverse=True,
        )
        return qualified

    async def _relationships(self) -> list[dict[str, Any]]:
        rows = (await self.session.scalars(select(WalletRelationship))).all()
        return [
            {
                "source_wallet_id": row.source_wallet_id,
                "target_wallet_id": row.target_wallet_id,
                "relationship_type": row.relationship_type,
                "strength": row.strength,
            }
            for row in rows
        ]

    async def _clusters(self) -> tuple[dict[UUID, set[UUID]], dict[UUID, dict[str, Any]]]:
        clusters = (await self.session.scalars(select(WalletCluster))).all()
        members = (await self.session.scalars(select(WalletClusterMember))).all()
        cluster_members: dict[UUID, set[UUID]] = {row.id: set() for row in clusters}
        for member in members:
            cluster_members.setdefault(member.cluster_id, set()).add(member.wallet_id)
        cluster_meta = {
            row.id: {"cluster_type": row.cluster_type, "confidence": row.confidence}
            for row in clusters
        }
        return cluster_members, cluster_meta

    async def _persist_independence(
        self,
        qualified: list[dict[str, Any]],
        relationships: list[dict[str, Any]],
        cluster_members: dict[UUID, set[UUID]],
        cluster_meta: dict[UUID, dict[str, Any]],
        now: Any,
    ) -> int:
        written = 0
        ids = [row["wallet_id"] for row in qualified]
        for index, left in enumerate(ids):
            for right in ids[index + 1 :]:
                ordered = tuple(sorted((left, right), key=str))
                verdict = pair_independence(
                    ordered[0],
                    ordered[1],
                    relationships=relationships,
                    cluster_members=cluster_members,
                    cluster_meta=cluster_meta,
                )
                existing = await self.session.scalar(
                    select(WalletIndependenceAssessment).where(
                        WalletIndependenceAssessment.left_wallet_id == ordered[0],
                        WalletIndependenceAssessment.right_wallet_id == ordered[1],
                    )
                )
                row = existing or WalletIndependenceAssessment(
                    left_wallet_id=ordered[0],
                    right_wallet_id=ordered[1],
                )
                row.independent = bool(verdict["independent"])
                row.reason = str(verdict["reason"])
                row.evidence = dict(verdict["evidence"])
                row.assessed_at = now
                if existing is None:
                    self.session.add(row)
                written += 1
        return written

    async def _cluster_profitability(self, qualified: list[dict[str, Any]]) -> list[dict[str, Any]]:
        qualified_ids = {row["wallet_id"] for row in qualified}
        pnl = {row["wallet_id"]: Decimal(row["realized_pnl_usd"] or 0) for row in qualified}
        cluster_members, cluster_meta = await self._clusters()
        rows: list[dict[str, Any]] = []
        for cluster_id, members in cluster_members.items():
            overlap = members & qualified_ids
            if not overlap:
                continue
            total = sum((pnl[wallet_id] for wallet_id in overlap), Decimal("0"))
            rows.append(
                {
                    "cluster_id": str(cluster_id),
                    "cluster_type": cluster_meta.get(cluster_id, {}).get("cluster_type"),
                    "qualified_members": len(overlap),
                    "realized_pnl_usd": str(total),
                    "identity_attribution": False,
                }
            )
        return rows

    async def _consensus(
        self,
        qualified: list[dict[str, Any]],
        relationships: list[dict[str, Any]],
        cluster_members: dict[UUID, set[UUID]],
        cluster_meta: dict[UUID, dict[str, Any]],
        now: Any,
    ) -> int:
        qualified_ids = {row["wallet_id"] for row in qualified}
        by_id = {row["wallet_id"]: row for row in qualified}
        links = (await self.session.scalars(select(WalletTokenLink))).all()
        buyers: dict[UUID, list[dict[str, Any]]] = {}
        for link in links:
            if link.wallet_id not in qualified_ids:
                continue
            if link.role not in PURCHASE_ROLES:
                continue
            buyers.setdefault(link.token_id, []).append(by_id[link.wallet_id])
        written = 0
        for token_id, rows in buyers.items():
            decision = consensus_decision(
                token_id=token_id,
                qualified_buyers=rows,
                relationships=relationships,
                cluster_members=cluster_members,
                cluster_meta=cluster_meta,
            )
            existing = await self.session.scalar(
                select(WalletConsensusSignal).where(WalletConsensusSignal.token_id == token_id)
            )
            signal = existing or WalletConsensusSignal(token_id=token_id)
            signal.independent_wallet_count = int(decision["independent_wallet_count"])
            signal.action = str(decision["action"])
            signal.auto_trade = False
            signal.wallet_addresses = list(decision["wallet_addresses"])
            signal.evidence = dict(decision["evidence"])
            signal.observed_at = now
            if existing is None:
                self.session.add(signal)
            written += 1
        return written

    async def _common_funding(self) -> int:
        rows = (await self.session.scalars(select(WalletFundingPath))).all()
        return len(rows)

    async def _labelled_wallets(self, label: str) -> list[str]:
        wallets = (await self.session.scalars(select(Wallet))).all()
        return [
            wallet.address
            for wallet in wallets
            if label in [str(item) for item in (wallet.classifications or [])]
        ]
