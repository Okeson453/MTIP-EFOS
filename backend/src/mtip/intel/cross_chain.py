"""CrossChainIntel and OpportunityRanker over persisted multi-chain evidence."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.chains.factory import EVM_CHAINS
from mtip.core.time import utcnow
from mtip.db.models.chains import Chain
from mtip.db.models.intel import CrossChainLink, OpportunityRanking
from mtip.db.models.market import Token, TokenPerformance
from mtip.db.models.mcie import TokenIntelligenceReport
from mtip.mcie.persist import McieStore
from mtip.providers.security import GoPlusClient


def normalize_symbol(symbol: str | None) -> str | None:
    if not symbol:
        return None
    cleaned = "".join(ch for ch in symbol.upper() if ch.isalnum())
    return cleaned or None


def evm_security_verdict(report: dict[str, Any] | None) -> dict[str, Any]:
    """Fail closed unless GoPlus returns an explicit non-honeypot, sellable token."""
    if not report:
        return {
            "verdict": "quarantine",
            "reasons": ["goplus_evm_security_unavailable"],
            "passed": False,
        }
    required = ("is_honeypot", "cannot_sell_all", "sell_tax")
    missing = [name for name in required if report.get(name) in {None, ""}]
    if missing:
        return {
            "verdict": "quarantine",
            "reasons": [f"{name}_unverified" for name in missing],
            "passed": False,
        }
    reasons: list[str] = []
    if str(report.get("is_honeypot")) in {"1", "true", "True"}:
        reasons.append("honeypot")
    if str(report.get("cannot_sell_all")) in {"1", "true", "True"}:
        reasons.append("cannot_sell_all")
    if str(report.get("is_blacklisted") or "0") in {"1", "true", "True"}:
        reasons.append("blacklisted")
    for field, reason in (
        ("is_mintable", "mintable"),
        ("hidden_owner", "hidden_owner"),
        ("can_take_back_ownership", "ownership_reclaim"),
        ("owner_change_balance", "owner_can_change_balance"),
        ("transfer_pausable", "transfer_pausable"),
    ):
        if str(report.get(field) or "0") in {"1", "true", "True"}:
            reasons.append(reason)
    if reasons:
        return {"verdict": "reject", "reasons": reasons, "passed": False}
    try:
        if Decimal(str(report.get("sell_tax"))) > Decimal("0.10"):
            return {"verdict": "reject", "reasons": ["sell_tax_above_limit"], "passed": False}
        buy_tax = report.get("buy_tax")
        if buy_tax not in {None, ""} and Decimal(str(buy_tax)) > Decimal("0.10"):
            return {"verdict": "reject", "reasons": ["buy_tax_above_limit"], "passed": False}
    except Exception:  # noqa: BLE001
        return {"verdict": "quarantine", "reasons": ["tax_unverified"], "passed": False}
    return {"verdict": "pass", "reasons": ["goplus_evm_checks_passed"], "passed": True}


def goplus_holder_count(report: dict[str, Any] | None) -> int | None:
    if not report:
        return None
    raw = report.get("holder_count")
    if raw in {None, ""}:
        return None
    try:
        value = int(str(raw))
    except (TypeError, ValueError):
        return None
    return value if value >= 0 else None


class CrossChainIntel:
    def __init__(self, session: AsyncSession, goplus: GoPlusClient | None = None) -> None:
        self.session = session
        self.goplus = goplus
        self.store = McieStore(session)

    async def screen_evm(self, *, limit: int = 12) -> dict[str, Any]:
        if self.goplus is None:
            return {"screened": 0, "reason": "goplus_client_unavailable"}
        chains = {
            row.slug: row
            for row in (await self.session.scalars(select(Chain))).all()
            if row.slug in EVM_CHAINS
        }
        tokens = (
            await self.session.scalars(
                select(Token)
                .outerjoin(
                    TokenIntelligenceReport,
                    TokenIntelligenceReport.token_id == Token.id,
                )
                .where(Token.chain_id.in_([chain.id for chain in chains.values()]))
                .order_by(
                    TokenIntelligenceReport.assessed_at.asc().nulls_first(),
                    Token.first_seen_at.asc(),
                )
                .limit(limit)
            )
        ).all()
        screened = 0
        passed = 0
        chain_by_id = {chain.id: chain for chain in chains.values()}
        for token in tokens:
            chain = chain_by_id.get(token.chain_id)
            if chain is None:
                continue
            numeric = int(EVM_CHAINS[chain.slug]["chain_id_numeric"])
            report = await self.goplus.evm_token(numeric, token.address)
            verdict = evm_security_verdict(report)
            perf = await self.session.scalar(
                select(TokenPerformance)
                .where(TokenPerformance.token_id == token.id)
                .order_by(TokenPerformance.observed_at.desc())
                .limit(1)
            )
            holders = goplus_holder_count(report if isinstance(report, dict) else None)
            holder_distribution: dict[str, Any] = {}
            if holders is not None:
                holder_distribution = {
                    "holder_count_observed": holders,
                    "source": "goplus",
                    "fabricated": False,
                }
            await self.store.upsert_report(
                token,
                verdict=str(verdict["verdict"]),
                market_cap_usd=perf.market_cap_usd if perf is not None else None,
                fdv_usd=perf.fdv_usd if perf is not None else None,
                liquidity_usd=perf.liquidity_usd if perf is not None else None,
                volume_60m_usd=perf.volume_60m_usd if perf is not None else None,
                holder_distribution=holder_distribution,
                security_assessment={
                    "source": "goplus",
                    "chain": chain.slug,
                    "checks": verdict,
                    "raw_available": report is not None,
                },
                developer_reputation={},
                screening={"fail_closed": True},
                discovery={"cross_chain": True},
                wallet_activity={},
                risk_classification="evm_goplus",
            )
            screened += 1
            if verdict["passed"]:
                passed += 1
        await self.session.flush()
        return {"screened": screened, "passed": passed}

    async def correlate(self) -> dict[str, Any]:
        now = utcnow()
        tokens = (await self.session.scalars(select(Token).limit(800))).all()
        chains = {row.id: row.slug for row in (await self.session.scalars(select(Chain))).all()}
        by_symbol: dict[str, list[Token]] = defaultdict(list)
        for token in tokens:
            key = normalize_symbol(token.symbol)
            if key:
                by_symbol[key].append(token)
        written = 0
        for symbol, members in by_symbol.items():
            for index, left in enumerate(members):
                for right in members[index + 1 :]:
                    if left.chain_id == right.chain_id:
                        continue
                    existing = await self.session.scalar(
                        select(CrossChainLink).where(
                            CrossChainLink.left_token_id == left.id,
                            CrossChainLink.right_token_id == right.id,
                            CrossChainLink.link_type == "shared_symbol",
                        )
                    )
                    row = existing or CrossChainLink(
                        left_token_id=left.id,
                        right_token_id=right.id,
                        link_type="shared_symbol",
                    )
                    row.confidence = Decimal("0.4500")
                    row.evidence = {
                        "symbol": symbol,
                        "left_chain": chains.get(left.chain_id),
                        "right_chain": chains.get(right.chain_id),
                        "identity_attribution": False,
                        "note": "Shared ticker symbols are correlation only, not identity.",
                    }
                    row.observed_at = now
                    if existing is None:
                        self.session.add(row)
                    written += 1
        await self.session.flush()
        return {"links": written}

    async def snapshot(self) -> dict[str, Any]:
        links = (await self.session.scalars(select(CrossChainLink).limit(100))).all()
        rankings = (
            await self.session.scalars(
                select(OpportunityRanking).order_by(OpportunityRanking.rank.asc()).limit(100)
            )
        ).all()
        return {
            "links": [
                {
                    "left_token_id": str(row.left_token_id),
                    "right_token_id": str(row.right_token_id),
                    "link_type": row.link_type,
                    "confidence": str(row.confidence),
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in links
            ],
            "rankings": [
                {
                    "token_id": str(row.token_id),
                    "rank": row.rank,
                    "score": str(row.score) if row.score is not None else None,
                    "status": row.status,
                    "confidence": str(row.confidence) if row.confidence is not None else None,
                    "rejection_reasons": row.rejection_reasons,
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in rankings
            ],
            "note": (
                "Ranked opportunities include source evidence, timestamps, confidence, and "
                "rejection reasons. Scores are not probabilities of profit. EVM security stays "
                "fail-closed without a GoPlus verdict."
            ),
        }


class OpportunityRanker:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def run_cycle(self) -> dict[str, Any]:
        now = utcnow()
        rows = (
            await self.session.execute(
                select(TokenIntelligenceReport, Token)
                .join(Token, Token.id == TokenIntelligenceReport.token_id)
                .order_by(TokenIntelligenceReport.opportunity_score.desc().nulls_last())
            )
        ).all()
        scored = [
            (report, token)
            for report, token in rows
            if report.opportunity_status == "scored" and report.opportunity_score is not None
        ]
        blocked = [
            (report, token)
            for report, token in rows
            if report.opportunity_status != "scored" or report.opportunity_score is None
        ]
        rank = 0
        for report, token in scored + blocked:
            rank += 1
            existing = await self.session.scalar(
                select(OpportunityRanking).where(OpportunityRanking.token_id == token.id)
            )
            item = existing or OpportunityRanking(token_id=token.id, chain_id=token.chain_id)
            item.chain_id = token.chain_id
            item.rank = rank
            item.score = report.opportunity_score
            item.status = report.opportunity_status or "blocked"
            item.confidence = report.opportunity_score
            detail = report.opportunity_detail or {}
            reasons = list(detail.get("reasons") or [])
            if item.status != "scored" and not reasons:
                reasons = [f"opportunity status is {item.status}"]
            item.rejection_reasons = reasons
            item.evidence = {
                "components": detail.get("components") or {},
                "weights": detail.get("weights") or {},
                "mcie_verdict": report.verdict,
                "probability_of_profit": None,
                "source": "mse_fail_closed_score",
            }
            item.observed_at = now
            if existing is None:
                self.session.add(item)
        await self.session.flush()
        return {"ranked": rank, "scored": len(scored), "blocked": len(blocked)}
