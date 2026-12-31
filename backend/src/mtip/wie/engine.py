"""One WIE cycle: parse ledger evidence, cluster wallets, persist, and publish."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.config import Settings
from mtip.db.models.market import Token, TokenLaunch
from mtip.db.models.wallets import TokenHolder, Transaction, Wallet, WalletPerformance
from mtip.ingestion.publisher import IngestionPublisher
from mtip.logging import get_logger
from mtip.wie.graph import build_graph
from mtip.wie.parse import parse_transaction_evidence
from mtip.wie.persist import WieStore
from mtip.wie.reputation import build_fingerprint, score_reputation
from mtip.wie.types import claim_identity

logger = get_logger(__name__)


class WieEngine:
    def __init__(
        self,
        settings: Settings,
        session: AsyncSession,
        publisher: IngestionPublisher,
    ) -> None:
        self.settings = settings
        self.session = session
        self.publisher = publisher
        self.store = WieStore(session)

    async def run_cycle(self) -> dict[str, Any]:
        correlation_id = uuid.uuid4()
        chain = await self.store.chain("solana")
        transactions = (
            await self.session.scalars(
                select(Transaction)
                .where(Transaction.chain_id == chain.id)
                .order_by(Transaction.block_time.desc())
                .limit(self.settings.wie_tx_limit)
            )
        ).all()
        parsed_transactions: list[dict[str, Any]] = []
        skipped_truncated = 0
        for row in transactions:
            parsed = parse_transaction_evidence(
                row.raw,
                tx_hash=row.tx_hash,
                status=row.status,
                block_time=row.block_time.isoformat() if row.block_time else None,
                slot=row.block_number,
            )
            if not parsed.get("parsed"):
                skipped_truncated += 1
                continue
            parsed_transactions.append(parsed)

        launch_rows = (
            await self.session.execute(
                select(TokenLaunch, Token, Wallet)
                .join(Token, Token.id == TokenLaunch.token_id)
                .outerjoin(Wallet, Wallet.id == TokenLaunch.deployer_wallet_id)
                .where(TokenLaunch.chain_id == chain.id)
                .order_by(TokenLaunch.launched_at.desc().nulls_last())
                .limit(self.settings.wie_launch_limit)
            )
        ).all()
        launches = [
            {
                "mint": token.address,
                "deployer": wallet.address if wallet is not None else None,
                "launched_at": launch.launched_at.isoformat() if launch.launched_at else None,
                "token_id": token.id,
            }
            for launch, token, wallet in launch_rows
        ]
        token_ids = {token.address: token.id for _launch, token, _wallet in launch_rows}

        holder_rows = (
            await self.session.execute(
                select(TokenHolder, Wallet, Token)
                .join(Wallet, Wallet.id == TokenHolder.wallet_id)
                .join(Token, Token.id == TokenHolder.token_id)
                .where(Token.chain_id == chain.id, TokenHolder.is_infrastructure.is_(False))
                .limit(self.settings.wie_holder_limit)
            )
        ).all()
        holders = [
            {"mint": token.address, "wallet": wallet.address, "token_id": token.id}
            for _holder, wallet, token in holder_rows
        ]
        for _holder, _wallet, token in holder_rows:
            token_ids.setdefault(token.address, token.id)

        wallets = (
            await self.session.scalars(select(Wallet).where(Wallet.chain_id == chain.id))
        ).all()
        wallet_labels = {
            wallet.address: [str(item) for item in (wallet.classifications or [])]
            for wallet in wallets
        }
        graph = build_graph(
            parsed_transactions=parsed_transactions,
            launches=launches,
            holders=holders,
            wallet_labels=wallet_labels,
        )

        performance_rows = (
            await self.session.scalars(
                select(WalletPerformance)
                .where(WalletPerformance.window == "90d")
                .order_by(WalletPerformance.as_of.desc())
            )
        ).all()
        latest_perf: dict[Any, WalletPerformance] = {}
        for perf_row in performance_rows:
            latest_perf.setdefault(perf_row.wallet_id, perf_row)

        involved = set(graph["nodes"])
        funding_in: dict[str, int] = {}
        funding_out: dict[str, int] = {}
        partners: dict[str, set[str]] = {}
        launch_counts: dict[str, int] = {}
        token_counts: dict[str, set[str]] = {}
        early_counts: dict[str, int] = {}
        for hop in graph["funding_hops"]:
            funding_out[hop["source"]] = funding_out.get(hop["source"], 0) + 1
            funding_in[hop["destination"]] = funding_in.get(hop["destination"], 0) + 1
            involved.add(hop["source"])
            involved.add(hop["destination"])
        for edge in graph["edges"]:
            if edge["relationship_type"] in {"co_traded", "co_executed", "coordinated_trading"}:
                partners.setdefault(edge["source"], set()).add(edge["target"])
                partners.setdefault(edge["target"], set()).add(edge["source"])
        for link in graph["token_links"]:
            token_counts.setdefault(link["wallet"], set()).add(link["mint"])
            if link["role"] in {"early_buyer", "deployer", "holder"}:
                launch_counts[link["wallet"]] = launch_counts.get(link["wallet"], 0) + (
                    1 if link["role"] != "holder" else 0
                )
            if link["role"] == "early_buyer":
                early_counts[link["wallet"]] = early_counts.get(link["wallet"], 0) + 1
            involved.add(link["wallet"])

        wallet_by_address = {wallet.address: wallet for wallet in wallets}
        reputations: dict[str, dict[str, Any]] = {}
        fingerprints: dict[str, dict[str, Any]] = {}
        for address in sorted(involved):
            wallet = wallet_by_address.get(address)
            perf: WalletPerformance | None = (
                latest_perf.get(wallet.id) if wallet is not None else None
            )
            classifications = (
                [str(item) for item in (wallet.classifications or [])] if wallet is not None else []
            )
            reputations[address] = score_reputation(
                classifications=classifications,
                data_complete=bool(wallet.data_complete) if wallet is not None else False,
                profitable=bool(perf.profitable) if perf is not None else False,
                includes_unrealized_only=(
                    bool(perf.includes_unrealized_only) if perf is not None else False
                ),
                realized_pnl_usd=perf.realized_pnl_usd if perf is not None else None,
                trade_count=perf.trade_count if perf is not None else None,
                win_rate=perf.win_rate if perf is not None else None,
            )
            fingerprints[address] = build_fingerprint(
                classifications=classifications,
                launch_count=launch_counts.get(address, 0),
                unique_tokens=len(token_counts.get(address, set())),
                early_buy_count=early_counts.get(address, 0),
                funding_in_count=funding_in.get(address, 0),
                funding_out_count=funding_out.get(address, 0),
                co_trade_partners=len(partners.get(address, set())),
                trade_count=perf.trade_count if perf is not None else None,
                data_complete=bool(wallet.data_complete) if wallet is not None else False,
                median_hold_seconds=perf.median_hold_seconds if perf is not None else None,
            )

        persisted = await self.store.replace_graph(
            edges=graph["edges"],
            clusters=graph["clusters"],
            funding_paths=graph["funding_paths"],
            token_links=graph["token_links"],
            reputations=reputations,
            fingerprints=fingerprints,
            token_ids=token_ids,
        )
        from mtip.intel.smart_money import SmartMoneyMapper

        await SmartMoneyMapper(self.session).run_cycle()
        await self.session.commit()

        cycle_key = correlation_id.hex[:16]
        await self.publisher.publish(
            "wie.graph.updated",
            {
                "chain": "solana",
                "node_count": len(graph["nodes"]),
                "edge_count": persisted["relationships"],
                "cluster_count": persisted["clusters"],
                "skipped_truncated": skipped_truncated,
                "parsed_transactions": len(parsed_transactions),
                "identity_attribution": False,
                "identity": claim_identity(),
            },
            idempotency_key=f"wie.graph.updated:{cycle_key}",
            correlation_id=correlation_id,
        )
        for cluster in graph["clusters"][:50]:
            name = f"{cluster['cluster_type']}:{','.join(cluster['members'][:4])}"
            await self.publisher.publish(
                "wie.cluster.detected",
                {
                    "cluster_type": cluster["cluster_type"],
                    "confidence": cluster["confidence"],
                    "method": cluster["method"],
                    "member_count": len(cluster["members"]),
                    "members": cluster["members"][:12],
                    "identity_attribution": False,
                    "evidence": cluster.get("evidence"),
                },
                idempotency_key=f"wie.cluster.detected:{cycle_key}:{name}"[:128],
                correlation_id=correlation_id,
            )
        for edge in graph["edges"][:80]:
            key = f"{edge['relationship_type']}:{edge['source'][:8]}:{edge['target'][:8]}"
            await self.publisher.publish(
                "wie.relationship.recorded",
                {
                    "source": edge["source"],
                    "target": edge["target"],
                    "relationship_type": edge["relationship_type"],
                    "strength": edge["strength"],
                    "identity_attribution": False,
                    "evidence": edge.get("evidence"),
                },
                idempotency_key=f"wie.relationship.recorded:{cycle_key}:{key}"[:128],
                correlation_id=correlation_id,
            )
        summary = {
            "parsed_transactions": len(parsed_transactions),
            "skipped_truncated": skipped_truncated,
            "nodes": len(graph["nodes"]),
            **persisted,
        }
        logger.info("wie_cycle_complete", **summary)
        return summary
