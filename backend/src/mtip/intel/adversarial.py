"""AdversarialDetector and MEVGuardian. High-risk execution stays fail-closed."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.core.time import utcnow
from mtip.db.models.intel import AdversarialAssessment, MevAssessment, SocialAuthenticityAssessment
from mtip.db.models.mcie import TokenIntelligenceReport
from mtip.db.models.wallets import WalletCluster, WalletClusterMember
from mtip.db.models.wie import WalletTokenLink


def adversarial_verdict(
    *,
    wash_failed: bool,
    volume_usd: Decimal | None,
    holder_count: int | None,
    social_artificial: bool,
    sybil_cluster: bool,
    liquidity_removed: bool,
) -> dict[str, Any]:
    reasons: list[str] = []
    artificial = bool(
        social_artificial
        or (
            volume_usd is not None
            and volume_usd >= Decimal("40000")
            and holder_count is not None
            and 0 < holder_count < 15
        )
    )
    if wash_failed:
        reasons.append("wash_trading")
    if artificial:
        reasons.append("artificial_volume")
    if sybil_cluster:
        reasons.append("sybil_cluster")
    if liquidity_removed:
        reasons.append("liquidity_manipulation")
    return {
        "high_risk": bool(reasons),
        "wash_trading": wash_failed,
        "artificial_volume": artificial,
        "sybil_cluster": sybil_cluster,
        "liquidity_manipulation": liquidity_removed,
        "reasons": reasons,
    }


def mev_verdict(
    *,
    simulation_ok: bool,
    slippage_bps: int | None,
    max_slippage_bps: int,
    liquidity_usd: Decimal | None,
    priority_fee: int | None,
    max_priority_fee: int | None,
    configured_slippage_bps: int | None = None,
) -> dict[str, Any]:
    reasons: list[str] = []
    if not simulation_ok:
        reasons.append("simulation_failed")
    if slippage_bps is None and configured_slippage_bps is None:
        reasons.append("slippage_unverified")
    if slippage_bps is not None and slippage_bps > max_slippage_bps:
        reasons.append("slippage_exceeds_limit")
    if configured_slippage_bps is not None and configured_slippage_bps > max_slippage_bps:
        reasons.append("slippage_exceeds_limit")
    if priority_fee is None or max_priority_fee is None:
        reasons.append("priority_fee_unverified")
    elif priority_fee > max_priority_fee:
        reasons.append("priority_fee_exceeds_limit")
    sandwich = "unverified"
    sandwich_slippage = slippage_bps if slippage_bps is not None else configured_slippage_bps
    if liquidity_usd is None:
        reasons.append("liquidity_unverified_for_mev")
    elif liquidity_usd < Decimal("20000") and (
        sandwich_slippage is None or sandwich_slippage >= 100
    ):
        sandwich = "elevated"
        reasons.append("sandwich_exposure_elevated")
    else:
        sandwich = "contained"
    return {
        "allowed": not reasons,
        "sandwich_risk": sandwich,
        "reasons": reasons,
        "protected_routing": False,
        "private_path": False,
        "limitation": (
            "Heuristic simulation, slippage, liquidity, and priority-fee checks only. "
            "A configured router is not MEV protection."
        ),
    }


class AdversarialDetector:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def run_cycle(self, *, limit: int = 200) -> dict[str, Any]:
        now = utcnow()
        reports = (
            await self.session.scalars(
                select(TokenIntelligenceReport)
                .order_by(TokenIntelligenceReport.assessed_at.desc())
                .limit(limit)
            )
        ).all()
        written = 0
        high_risk = 0
        for report in reports:
            checks = (report.security_assessment or {}).get("checks") or {}
            wash = checks.get("wash_trading") if isinstance(checks, dict) else None
            wash_failed = isinstance(wash, dict) and wash.get("passed") is False
            holders_raw = (report.holder_distribution or {}).get("holder_count_observed")
            holders = holders_raw if isinstance(holders_raw, int) else None
            social = await self.session.scalar(
                select(SocialAuthenticityAssessment).where(
                    SocialAuthenticityAssessment.token_id == report.token_id
                )
            )
            sybil = await self._sybil(report.token_id)
            liquidity_removed = self._liquidity_removed(report.discovery or {})
            verdict = adversarial_verdict(
                wash_failed=wash_failed,
                volume_usd=report.volume_60m_usd,
                holder_count=holders,
                social_artificial=bool(social.artificial_activity) if social is not None else False,
                sybil_cluster=sybil,
                liquidity_removed=liquidity_removed,
            )
            existing = await self.session.scalar(
                select(AdversarialAssessment).where(
                    AdversarialAssessment.token_id == report.token_id
                )
            )
            row = existing or AdversarialAssessment(token_id=report.token_id)
            row.high_risk = bool(verdict["high_risk"])
            row.wash_trading = bool(verdict["wash_trading"])
            row.artificial_volume = bool(verdict["artificial_volume"])
            row.sybil_cluster = bool(verdict["sybil_cluster"])
            row.liquidity_manipulation = bool(verdict["liquidity_manipulation"])
            row.reasons = list(verdict["reasons"])
            row.evidence = {
                "mcie_verdict": report.verdict,
                "volume_usd": str(report.volume_60m_usd) if report.volume_60m_usd else None,
                "holder_count": holders,
                "fabricated": False,
            }
            row.observed_at = now
            if existing is None:
                self.session.add(row)
            written += 1
            if row.high_risk:
                high_risk += 1
        await self.session.flush()
        return {"assessed": written, "high_risk": high_risk}

    async def snapshot(self) -> dict[str, Any]:
        rows = (
            await self.session.scalars(
                select(AdversarialAssessment).order_by(AdversarialAssessment.observed_at.desc())
            )
        ).all()
        mev = (
            await self.session.scalars(
                select(MevAssessment).order_by(MevAssessment.observed_at.desc()).limit(50)
            )
        ).all()
        return {
            "assessments": [
                {
                    "token_id": str(row.token_id),
                    "high_risk": row.high_risk,
                    "reasons": row.reasons,
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in rows
            ],
            "mev": [
                {
                    "proposal_id": str(row.proposal_id) if row.proposal_id else None,
                    "chain": row.chain_slug,
                    "allowed": row.allowed,
                    "sandwich_risk": row.sandwich_risk,
                    "reasons": row.reasons,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in mev
            ],
            "empty_reason": None if rows else "No adversarial assessments have been persisted yet.",
            "note": (
                "High-risk tokens stay blocked from scoring. High-risk transactions are rejected "
                "before signing or broadcasting."
            ),
        }

    def _liquidity_removed(self, discovery: dict[str, Any]) -> bool:
        change = discovery.get("liquidity_change")
        if isinstance(change, dict) and str(change.get("direction")) == "removal":
            return True
        signals = discovery.get("signals")
        if not isinstance(signals, list):
            return False
        return any(
            isinstance(item, dict) and item.get("type") == "liquidity_removal" for item in signals
        )

    async def _sybil(self, token_id: Any) -> bool:
        links = (
            await self.session.scalars(
                select(WalletTokenLink).where(WalletTokenLink.token_id == token_id)
            )
        ).all()
        wallet_ids = [link.wallet_id for link in links]
        if not wallet_ids:
            return False
        members = (
            await self.session.scalars(
                select(WalletClusterMember).where(WalletClusterMember.wallet_id.in_(wallet_ids))
            )
        ).all()
        cluster_ids = {member.cluster_id for member in members}
        if not cluster_ids:
            return False
        clusters = (
            await self.session.scalars(
                select(WalletCluster).where(WalletCluster.id.in_(cluster_ids))
            )
        ).all()
        return any(
            cluster.cluster_type in {"coordinated_trading", "funding_cohort"}
            and cluster.confidence in {"verified", "probable"}
            for cluster in clusters
        )


class MevGuardian:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def assess(
        self,
        *,
        proposal_id: Any,
        chain_slug: str,
        simulation_ok: bool,
        slippage_bps: int | None,
        max_slippage_bps: int,
        liquidity_usd: Decimal | None,
        priority_fee: int | None,
        max_priority_fee: int | None,
        configured_slippage_bps: int | None = None,
    ) -> dict[str, Any]:
        verdict = mev_verdict(
            simulation_ok=simulation_ok,
            slippage_bps=slippage_bps,
            max_slippage_bps=max_slippage_bps,
            liquidity_usd=liquidity_usd,
            priority_fee=priority_fee,
            max_priority_fee=max_priority_fee,
            configured_slippage_bps=configured_slippage_bps,
        )
        self.session.add(
            MevAssessment(
                proposal_id=proposal_id,
                chain_slug=chain_slug,
                allowed=bool(verdict["allowed"]),
                sandwich_risk=str(verdict["sandwich_risk"]),
                reasons=list(verdict["reasons"]),
                evidence={
                    "simulation_ok": simulation_ok,
                    "slippage_bps": slippage_bps,
                    "configured_slippage_bps": configured_slippage_bps,
                    "liquidity_usd": str(liquidity_usd) if liquidity_usd is not None else None,
                    "priority_fee": priority_fee,
                    "fabricated": False,
                },
                observed_at=utcnow(),
            )
        )
        await self.session.flush()
        return verdict
