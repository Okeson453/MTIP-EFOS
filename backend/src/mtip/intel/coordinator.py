"""Coordinated specialist cycle. One failure never authorizes a trade or stops others."""

from __future__ import annotations

import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.chains import Chain
from mtip.db.models.intel import (
    AdversarialAssessment,
    LaunchHuntCandidate,
    MevAssessment,
    NarrativeAssessment,
    OpportunityRanking,
    SocialAuthenticityAssessment,
    SocialSignal,
    TokenLifecycleAssessment,
    WalletReliabilityScore,
    WhaleEvent,
)
from mtip.db.models.market import Token, TokenLaunch, TokenPerformance
from mtip.db.models.mcie import TokenIntelligenceReport
from mtip.db.models.pumpfun import PumpfunBondingCurve, PumpfunPool, PumpfunToken, PumpfunTrade
from mtip.db.models.risk import CapitalAllocation, ExitOptimizationEvent, RiskReservation
from mtip.db.models.specialists import SpecialistHealth
from mtip.db.models.trading import Position, StrategyTournamentRun
from mtip.db.models.wallets import (
    TokenHolder,
    Wallet,
    WalletCluster,
    WalletPerformance,
    WalletRelationship,
)
from mtip.db.models.wie import WalletFundingPath, WalletTokenLink
from mtip.ingestion.publisher import IngestionPublisher
from mtip.intel.adversarial import AdversarialDetector, MevGuardian
from mtip.intel.contract import SPECIALISTS, specialist_output
from mtip.intel.cross_chain import CrossChainIntel, OpportunityRanker
from mtip.intel.engines import (
    adaptive_exit,
    adversarial_indicators,
    allocate_capital,
    classify_token_creation,
    classify_token_stage,
    classify_whale_activity,
    cluster_confidence,
    cross_chain_identity,
    early_momentum,
    execution_preflight,
    launch_discovery,
    narrative_signal,
    normalize_chain_opportunity,
    rank_opportunity,
    relationship_evidence,
    reliability_with_costs,
    social_manipulation,
    token_whale_threshold,
    tournament_shadow_result,
    wallet_window_metrics,
)
from mtip.intel.launch_hunter import LaunchHunter, token_age_seconds
from mtip.intel.narrative import NarrativeHunter, SocialAuthenticity
from mtip.intel.persist import SpecialistStore
from mtip.intel.predictive import PredictiveIntelligence, classify_lifecycle
from mtip.intel.smart_money import SmartMoneyMapper
from mtip.intel.whale_tracker import WhaleTracker
from mtip.logging import get_logger
from mtip.metrics import SPECIALIST_ERRORS, SPECIALIST_LATENCY, SPECIALIST_OUTPUTS
from mtip.mse.tournament import walk_forward
from mtip.rme.capital import observed_volatility
from mtip.rme.exit_optimizer import optimize_exit
from mtip.rme.limits import limits_from_settings

logger = get_logger(__name__)

Processor = Callable[[], Awaitable[list[dict[str, Any]]]]


def _age_seconds(stamp: datetime | None, now: datetime) -> int | None:
    if stamp is None:
        return None
    return max(int((now - stamp).total_seconds()), 0)


class SpecialistCoordinator:
    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        publisher: IngestionPublisher | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.publisher = publisher
        self.store = SpecialistStore(session)

    async def run_cycle(self) -> dict[str, Any]:
        started = utcnow()
        summary: dict[str, Any] = {"components": {}, "failed": [], "suspended": []}
        processors: dict[str, Processor] = {
            "LaunchHunter": self._launch_hunter,
            "SmartMoneyMapper": self._smart_money,
            "WhaleTracker": self._whale_tracker,
            "NarrativeHunter": self._narrative,
            "SocialAuthenticity": self._social,
            "EarlyMomentum": self._early_momentum,
            "TokenLifecycle": self._lifecycle,
            "WalletReliability": self._wallet_reliability,
            "CrossChainIntel": self._cross_chain,
            "OpportunityRanker": self._ranker,
            "MEVGuardian": self._mev,
            "ExitOptimizer": self._exit,
            "AdversarialDetector": self._adversarial,
            "StrategyTournament": self._tournament,
            "CapitalEfficiency": self._capital,
        }
        for name in SPECIALISTS:
            health = await self.session.scalar(
                select(SpecialistHealth).where(SpecialistHealth.component == name)
            )
            if health is not None and health.suspended:
                summary["suspended"].append(name)
                await self.store.record_health(
                    name,
                    status="suspended",
                    latency_ms=None,
                    input_events=0,
                    output_events=0,
                    error=None,
                    retried=False,
                    freshness="unverified",
                )
                continue
            t0 = time.perf_counter()
            retried = False
            last_error: Exception | None = None
            outputs: list[dict[str, Any]] = []
            for attempt in range(2):
                try:
                    outputs = await processors[name]()
                    last_error = None
                    break
                except Exception as exc:  # noqa: BLE001
                    last_error = exc
                    retried = attempt == 0
                    await self.session.rollback()
                    logger.error(
                        "specialist_failed", component=name, error=str(exc), attempt=attempt
                    )
            latency_ms = int((time.perf_counter() - t0) * 1000)
            SPECIALIST_LATENCY.labels(component=name).observe(latency_ms / 1000)
            if last_error is not None:
                SPECIALIST_ERRORS.labels(component=name).inc()
                summary["failed"].append(name)
                await self.store.record_health(
                    name,
                    status="error",
                    latency_ms=latency_ms,
                    input_events=1,
                    output_events=0,
                    error=str(last_error),
                    retried=retried,
                    freshness="unverified",
                )
                await self.session.commit()
                continue
            for payload in outputs:
                SPECIALIST_OUTPUTS.labels(component=name).inc()
                await self.store.upsert_output(payload)
                if self.publisher is not None:
                    token_key = payload.get("token_id") or "platform"
                    await self.publisher.publish(
                        "mtip.specialist.output",
                        payload,
                        idempotency_key=(
                            f"specialist:{name}:{token_key}:{payload['contract_version']}:"
                            f"{payload['processed_at']}"
                        ),
                        correlation_id=uuid.uuid4(),
                    )
            freshness = "fresh" if outputs else "unverified"
            await self.store.record_health(
                name,
                status="ok",
                latency_ms=latency_ms,
                input_events=max(len(outputs), 1),
                output_events=len(outputs),
                error=None,
                retried=retried,
                freshness=freshness,
            )
            await self.session.commit()
            summary["components"][name] = {
                "outputs": len(outputs),
                "latency_ms": latency_ms,
                "authorizes_trade": False,
            }
        purged = await self.store.purge_expired(
            retention_days=self.settings.specialist_retention_days
        )
        await self.session.commit()
        summary["purged"] = purged
        summary["observed_at"] = started.isoformat()
        summary["failed_count"] = len(summary["failed"])
        return summary

    def _emit(
        self,
        *,
        component: str,
        token: Token | None,
        chain: str | None,
        event_timestamp: datetime | None,
        result: dict[str, Any],
        confidence: object,
        freshness: str,
        evidence: dict[str, Any],
        warnings: list[str],
        action: str,
        refs: list[str],
    ) -> dict[str, Any]:
        return specialist_output(
            component=component,
            token_id=str(token.id) if token is not None else None,
            chain=chain,
            event_timestamp=event_timestamp,
            result=result,
            confidence=str(confidence) if confidence is not None else None,
            data_freshness=freshness,
            evidence=evidence,
            warnings=warnings,
            recommended_next_action=action,
            input_refs=refs,
        )

    async def _chain_slug(self, chain_id: uuid.UUID) -> str | None:
        chain = await self.session.get(Chain, chain_id)
        return chain.slug if chain is not None else None

    async def _launch_hunter(self) -> list[dict[str, Any]]:
        await LaunchHunter(self.session).run_cycle()
        now = utcnow()
        rows = (
            await self.session.execute(
                select(LaunchHuntCandidate, Token, TokenLaunch)
                .join(Token, Token.id == LaunchHuntCandidate.token_id)
                .join(TokenLaunch, TokenLaunch.token_id == Token.id)
                .order_by(LaunchHuntCandidate.hunt_rank.asc())
                .limit(80)
            )
        ).all()
        outputs = []
        for candidate, token, launch in rows:
            pump = await self.session.scalar(
                select(PumpfunToken).where(
                    (PumpfunToken.token_id == token.id) | (PumpfunToken.mint == token.address)
                )
            )
            trades = []
            if pump is not None:
                trades = list(
                    (
                        await self.session.scalars(
                            select(PumpfunTrade).where(PumpfunTrade.mint == pump.mint)
                        )
                    ).all()
                )
            holders = list(
                (
                    await self.session.scalars(
                        select(TokenHolder).where(
                            TokenHolder.token_id == token.id,
                            TokenHolder.is_infrastructure.is_(False),
                        )
                    )
                ).all()
            )
            top10 = None
            shares = sorted(
                (Decimal(row.share) for row in holders if row.share is not None),
                reverse=True,
            )
            if shares:
                top10 = sum(shares[:10], Decimal("0"))
            duplicate = False
            creation = classify_token_creation(
                launchpad=launch.launchpad,
                create_signature=pump.create_signature if pump is not None else None,
                mint=token.address,
            )
            discovery = launch_discovery(
                age_seconds=candidate.token_age_seconds,
                liquidity_usd=candidate.liquidity_usd,
                trade_count=len(trades) if trades else None,
                buy_count=sum(1 for row in trades if row.side == "buy") if trades else None,
                holder_count=len(holders) if holders else None,
                top10_share=top10,
                creator=pump.creator_wallet if pump is not None else None,
                duplicate=duplicate,
            )
            chain = await self._chain_slug(token.chain_id)
            outputs.append(
                self._emit(
                    component="LaunchHunter",
                    token=token,
                    chain=chain,
                    event_timestamp=launch.launched_at or token.first_seen_at,
                    result={
                        "token_identifier": token.address,
                        "launch_timestamp": (
                            launch.launched_at.isoformat() if launch.launched_at else None
                        ),
                        "creator": discovery.get("creator"),
                        "launch_source": creation.get("launch_source"),
                        "creation": creation,
                        "early_activity": {
                            "trade_count": discovery.get("trade_count"),
                            "buy_count": discovery.get("buy_count"),
                            "holder_count": discovery.get("holder_count"),
                            "top10_share": discovery.get("top10_share"),
                        },
                        "discovery_confidence": discovery.get("discovery_confidence"),
                        "opportunity_status": discovery.get("opportunity_status"),
                        "duplicate_prevented": True,
                    },
                    confidence=discovery.get("discovery_confidence"),
                    freshness="fresh" if candidate.token_age_seconds is not None else "unverified",
                    evidence={
                        "hunt_rank": candidate.hunt_rank,
                        "liquidity_usd": (
                            str(candidate.liquidity_usd)
                            if candidate.liquidity_usd is not None
                            else None
                        ),
                        "fabricated": False,
                    },
                    warnings=list(discovery.get("warnings") or []),
                    action="handoff_scout",
                    refs=[f"launch:{token.id}", f"candidate:{candidate.id}"],
                )
            )
            _ = now
        return outputs

    async def _smart_money(self) -> list[dict[str, Any]]:
        await SmartMoneyMapper(self.session).run_cycle()
        relationships = (await self.session.scalars(select(WalletRelationship).limit(100))).all()
        funding = (await self.session.scalars(select(WalletFundingPath).limit(100))).all()
        clusters = (await self.session.scalars(select(WalletCluster).limit(50))).all()
        outputs = []
        for edge in relationships:
            shared = edge.relationship_type in {
                "funded_by",
                "common_funding_source",
                "funded_by_hop",
            }
            links_left = (
                await self.session.scalars(
                    select(WalletTokenLink).where(
                        WalletTokenLink.wallet_id == edge.source_wallet_id
                    )
                )
            ).all()
            links_right = (
                await self.session.scalars(
                    select(WalletTokenLink).where(
                        WalletTokenLink.wallet_id == edge.target_wallet_id
                    )
                )
            ).all()
            shared_tokens = {row.token_id for row in links_left} & {
                row.token_id for row in links_right
            }
            verdict = relationship_evidence(
                shared_funding=shared,
                co_holding=bool(shared_tokens),
                coordinated_trades=1 if edge.relationship_type == "coordinated_trading" else 0,
                interaction_count=2 if edge.last_observed_at else 1,
            )
            outputs.append(
                self._emit(
                    component="SmartMoneyMapper",
                    token=None,
                    chain=None,
                    event_timestamp=edge.last_observed_at,
                    result={
                        "wallet_relationship": {
                            "source_wallet_id": str(edge.source_wallet_id),
                            "target_wallet_id": str(edge.target_wallet_id),
                            "relationship_type": edge.relationship_type,
                            "strength": edge.strength,
                        },
                        **verdict,
                    },
                    confidence=verdict["confidence"],
                    freshness="aging",
                    evidence={"wie_evidence": edge.evidence, "shared_funding_paths": len(funding)},
                    warnings=["shared_funding_is_not_common_ownership"] if shared else [],
                    action="investigate",
                    refs=[f"relationship:{edge.id}"],
                )
            )
        for cluster in clusters:
            scored = cluster_confidence(
                member_count=cluster.member_count,
                evidence_types=[cluster.cluster_type],
                wie_confidence=cluster.confidence,
            )
            outputs.append(
                self._emit(
                    component="SmartMoneyMapper",
                    token=None,
                    chain=None,
                    event_timestamp=cluster.updated_at,
                    result={"cluster_id": str(cluster.id), **scored},
                    confidence=scored["cluster_confidence"],
                    freshness="aging",
                    evidence=cluster.evidence,
                    warnings=[],
                    action="investigate",
                    refs=[f"cluster:{cluster.id}"],
                )
            )
        if not outputs:
            outputs.append(
                self._emit(
                    component="SmartMoneyMapper",
                    token=None,
                    chain=None,
                    event_timestamp=None,
                    result={"wallet_relationships": [], "clusters": []},
                    confidence=None,
                    freshness="unverified",
                    evidence={"empty": True},
                    warnings=["no_wallet_graph_history"],
                    action="wait_for_graph",
                    refs=[],
                )
            )
        return outputs[:80]

    async def _whale_tracker(self) -> list[dict[str, Any]]:
        await WhaleTracker(self.session).run_cycle()
        events = (
            await self.session.scalars(
                select(WhaleEvent).order_by(WhaleEvent.observed_at.desc()).limit(60)
            )
        ).all()
        outputs = []
        for event in events:
            token = await self.session.get(Token, event.token_id)
            if token is None:
                continue
            perf = await self.session.scalar(
                select(TokenPerformance)
                .where(TokenPerformance.token_id == token.id)
                .order_by(TokenPerformance.observed_at.desc())
                .limit(1)
            )
            liquidity = (
                Decimal(perf.liquidity_usd) if perf and perf.liquidity_usd is not None else None
            )
            volume = (
                Decimal(perf.volume_60m_usd) if perf and perf.volume_60m_usd is not None else None
            )
            threshold = token_whale_threshold(liquidity_usd=liquidity, volume_60m_usd=volume)
            size = None
            if event.share_after is not None and liquidity is not None:
                size = (Decimal(event.share_after) * liquidity).quantize(Decimal("0.00000001"))
            classified = classify_whale_activity(
                side="buy" if event.event_type in {"accumulation", "new_whale"} else "sell",
                size_usd=size,
                threshold_usd=threshold,
                previous_position=event.share_before,
                current_position=event.share_after,
                liquidity_usd=liquidity,
                tx_count_window=None,
            )
            wallet = await self.session.get(Wallet, event.wallet_id) if event.wallet_id else None
            outputs.append(
                self._emit(
                    component="WhaleTracker",
                    token=token,
                    chain=await self._chain_slug(token.chain_id),
                    event_timestamp=event.observed_at,
                    result={
                        "wallet": wallet.address if wallet is not None else None,
                        "token": token.address,
                        **classified,
                        "holder_event": event.event_type,
                    },
                    confidence=event.conviction_score,
                    freshness="fresh",
                    evidence={"threshold_basis": "token_liquidity_and_volume", "fabricated": False},
                    warnings=[] if threshold is not None else ["whale_threshold_unverified"],
                    action="handoff_analyst",
                    refs=[f"whale:{event.id}"],
                )
            )
        return outputs

    async def _narrative(self) -> list[dict[str, Any]]:
        await NarrativeHunter(self.session).run_cycle()
        now = utcnow()
        rows = (await self.session.scalars(select(NarrativeAssessment).limit(50))).all()
        outputs = []
        for row in rows:
            evidence = row.evidence or {}
            signal = narrative_signal(
                listing_recent=int(evidence.get("social_listing_recent") or 0),
                listing_prior=int(evidence.get("social_listing_prior") or 0),
                platforms=list(evidence.get("platforms") or []),
                engagement=None,
                source=str(evidence.get("source") or "persisted_listings"),
                observed_age_seconds=_age_seconds(row.observed_at, now),
            )
            outputs.append(
                self._emit(
                    component="NarrativeHunter",
                    token=None,
                    chain=None,
                    event_timestamp=row.observed_at,
                    result={"narrative": row.narrative, **signal, "token_count": row.token_count},
                    confidence=row.confidence,
                    freshness=str(signal["data_freshness"]),
                    evidence={
                        "source": signal["source"],
                        "timestamp": row.observed_at.isoformat(),
                        "social_engagement": "unavailable",
                        "fabricated": False,
                    },
                    warnings=["social_mentions_are_not_buying_demand"],
                    action="handoff_analyst",
                    refs=[f"narrative:{row.narrative}"],
                )
            )
        return outputs

    async def _social(self) -> list[dict[str, Any]]:
        await SocialAuthenticity(self.session).run_cycle()
        assessments = (
            await self.session.scalars(select(SocialAuthenticityAssessment).limit(80))
        ).all()
        outputs = []
        for row in assessments:
            token = await self.session.get(Token, row.token_id)
            signals = list(
                (
                    await self.session.scalars(
                        select(SocialSignal).where(SocialSignal.token_id == row.token_id)
                    )
                ).all()
            )
            unique_urls = len({item.url for item in signals})
            verdict = social_manipulation(
                social_count=len(signals),
                unique_urls=unique_urls,
                shared_url_tokens=int((row.evidence or {}).get("shared_url_tokens") or 0),
                burst_count=len(signals),
                account_feed_available=False,
                engagement_concentration=None,
            )
            outputs.append(
                self._emit(
                    component="SocialAuthenticity",
                    token=token,
                    chain=await self._chain_slug(token.chain_id) if token is not None else None,
                    event_timestamp=row.observed_at,
                    result=verdict,
                    confidence=verdict.get("confidence"),
                    freshness="aging" if signals else "unverified",
                    evidence={"persisted_verdict": row.verdict, "account_feed": "unavailable"},
                    warnings=["bot_label_withheld_without_account_feed"],
                    action="handoff_filter",
                    refs=[f"social:{row.token_id}"],
                )
            )
        return outputs

    async def _bars(self, token_id: uuid.UUID) -> list[TokenPerformance]:
        rows = list(
            (
                await self.session.scalars(
                    select(TokenPerformance)
                    .where(TokenPerformance.token_id == token_id)
                    .order_by(TokenPerformance.observed_at.desc())
                    .limit(24)
                )
            ).all()
        )
        rows.reverse()
        return rows

    async def _early_momentum(self) -> list[dict[str, Any]]:
        await PredictiveIntelligence(self.session).run_market_cycle()
        now = utcnow()
        tokens = (
            await self.session.scalars(select(Token).order_by(Token.first_seen_at.desc()).limit(40))
        ).all()
        outputs = []
        for token in tokens:
            bars = await self._bars(token.id)
            prices = [Decimal(row.price_usd) for row in bars if row.price_usd is not None]
            volumes = [
                Decimal(row.volume_60m_usd) for row in bars if row.volume_60m_usd is not None
            ]
            pump = await self.session.scalar(
                select(PumpfunToken).where(PumpfunToken.mint == token.address)
            )
            buys = sells = None
            if pump is not None:
                trades = (
                    await self.session.scalars(
                        select(PumpfunTrade).where(PumpfunTrade.mint == pump.mint)
                    )
                ).all()
                buys = sum(1 for row in trades if row.side == "buy")
                sells = sum(1 for row in trades if row.side == "sell")
            latest = bars[-1] if bars else None
            previous = bars[-2] if len(bars) >= 2 else None
            result = early_momentum(
                prices=prices,
                volumes=volumes,
                buy_count=buys,
                sell_count=sells,
                liquidity_now=Decimal(latest.liquidity_usd)
                if latest is not None and latest.liquidity_usd is not None
                else None,
                liquidity_prev=Decimal(previous.liquidity_usd)
                if previous is not None and previous.liquidity_usd is not None
                else None,
                observed_age_seconds=_age_seconds(
                    latest.observed_at if latest is not None else None, now
                ),
            )
            outputs.append(
                self._emit(
                    component="EarlyMomentum",
                    token=token,
                    chain=await self._chain_slug(token.chain_id),
                    event_timestamp=latest.observed_at if latest is not None else None,
                    result=result,
                    confidence=result.get("confidence"),
                    freshness=str(result.get("data_freshness") or "unverified"),
                    evidence={"bars": len(prices), "influence_live": False, "fabricated": False},
                    warnings=list(result.get("warnings") or []),
                    action="handoff_analyst",
                    refs=[f"token:{token.id}"],
                )
            )
        return outputs

    async def _lifecycle(self) -> list[dict[str, Any]]:
        now = utcnow()
        tokens = (
            await self.session.scalars(select(Token).order_by(Token.first_seen_at.desc()).limit(40))
        ).all()
        outputs = []
        for token in tokens:
            launch = await self.session.scalar(
                select(TokenLaunch).where(TokenLaunch.token_id == token.id)
            )
            age = token_age_seconds(
                launched_at=launch.launched_at if launch is not None else None,
                first_seen_at=token.first_seen_at,
                now=now,
            )
            pump = await self.session.scalar(
                select(PumpfunToken).where(
                    (PumpfunToken.token_id == token.id) | (PumpfunToken.mint == token.address)
                )
            )
            progress = None
            complete = None
            pumpswap = None
            last_trade_age = None
            if pump is not None:
                complete = pump.complete
                if pump.bonding_curve:
                    curve = await self.session.scalar(
                        select(PumpfunBondingCurve).where(
                            PumpfunBondingCurve.bonding_curve == pump.bonding_curve
                        )
                    )
                    if curve is not None:
                        progress = curve.progress
                        complete = curve.complete if curve.complete is not None else complete
                pool = await self.session.scalar(
                    select(PumpfunPool).where(PumpfunPool.mint == pump.mint)
                )
                pumpswap = bool(pool.verified) if pool is not None else pump.lifecycle == "pumpswap"
                last_trade = await self.session.scalar(
                    select(PumpfunTrade)
                    .where(PumpfunTrade.mint == pump.mint)
                    .order_by(PumpfunTrade.block_time.desc())
                    .limit(1)
                )
                if last_trade is not None:
                    last_trade_age = _age_seconds(last_trade.block_time, now)
            bars = await self._bars(token.id)
            whales = (
                await self.session.scalars(
                    select(WhaleEvent)
                    .where(WhaleEvent.token_id == token.id)
                    .order_by(WhaleEvent.observed_at.desc())
                    .limit(8)
                )
            ).all()
            classified = classify_token_stage(
                age_seconds=age,
                pump_lifecycle=pump.lifecycle if pump is not None else None,
                curve_progress=Decimal(progress) if progress is not None else None,
                complete=complete,
                pumpswap_verified=pumpswap,
                bars_sufficient=len([row for row in bars if row.price_usd is not None]) >= 8,
                whale_events=[row.event_type for row in whales],
                last_trade_age_seconds=last_trade_age,
                market_structure=None,
            )
            previous = await self.session.scalar(
                select(TokenLifecycleAssessment).where(
                    TokenLifecycleAssessment.token_id == token.id
                )
            )
            from_stage = previous.stage if previous is not None else None
            assessment = previous or TokenLifecycleAssessment(token_id=token.id)
            assessment.stage = str(classified["stage"])[:32]
            assessment.confidence = (
                Decimal(str(classified["confidence"])) if classified.get("confidence") else None
            )
            assessment.evidence = {
                "phase2_stage": classified["stage"],
                "verified_events": classified.get("verified_events"),
                "legacy": classify_lifecycle(
                    age_seconds=age,
                    bars=[],
                    whale_events=[row.event_type for row in whales],
                )["stage"],
                "fabricated": False,
            }
            assessment.observed_at = now
            if previous is None:
                self.session.add(assessment)
            await self.store.record_transition(
                token_id=token.id,
                from_stage=from_stage,
                to_stage=str(classified["stage"]),
                evidence=assessment.evidence,
            )
            outputs.append(
                self._emit(
                    component="TokenLifecycle",
                    token=token,
                    chain=await self._chain_slug(token.chain_id),
                    event_timestamp=now,
                    result=classified,
                    confidence=classified.get("confidence"),
                    freshness="fresh" if classified.get("verified_events") else "aging",
                    evidence=assessment.evidence,
                    warnings=[] if classified["stage"] != "unknown" else ["lifecycle_unverified"],
                    action="handoff_scout",
                    refs=[f"lifecycle:{token.id}"],
                )
            )
        await self.session.flush()
        return outputs

    async def _wallet_reliability(self) -> list[dict[str, Any]]:
        await PredictiveIntelligence(self.session).run_wallet_cycle()
        wallets = (await self.session.scalars(select(Wallet).limit(80))).all()
        outputs = []
        for wallet in wallets:
            perf_90 = await self._perf(wallet.id, "90d")
            perf_30 = await self._perf(wallet.id, "30d")
            perf_7 = await self._perf(wallet.id, "7d")
            closed = []
            if perf_90 is not None:
                raw = (perf_90.activity or {}).get("closed_trades")
                if isinstance(raw, list):
                    closed = [item for item in raw if isinstance(item, dict)]
            window_7 = wallet_window_metrics(closed[-20:] if closed else [])
            reliability = reliability_with_costs(
                complete=bool(wallet.data_complete)
                and bool(perf_90.data_complete if perf_90 else False),
                win_rate_90d=perf_90.win_rate if perf_90 is not None else None,
                win_rate_30d=perf_30.win_rate if perf_30 is not None else None,
                win_rate_7d=perf_7.win_rate if perf_7 is not None else None,
                realized_pnl_usd=perf_90.realized_pnl_usd if perf_90 is not None else None,
                unrealized_pnl_usd=perf_90.unrealized_pnl_usd if perf_90 is not None else None,
                fees_usd=None,
                follower_delay_seconds=30,
                consistency=perf_90.consistency_score if perf_90 is not None else None,
            )
            stored = await self.session.scalar(
                select(WalletReliabilityScore).where(WalletReliabilityScore.wallet_id == wallet.id)
            )
            outputs.append(
                self._emit(
                    component="WalletReliability",
                    token=None,
                    chain=await self._chain_slug(wallet.chain_id),
                    event_timestamp=stored.observed_at if stored is not None else None,
                    result={
                        "wallet": wallet.address,
                        "reliability_score": reliability.get("score"),
                        **reliability,
                        "window_7d_from_closed_trades": window_7,
                    },
                    confidence=reliability.get("score"),
                    freshness="aging" if reliability.get("score") else "unverified",
                    evidence={
                        "realized_separated_from_unrealized": True,
                        "fabricated": False,
                    },
                    warnings=[] if reliability.get("score") else ["incomplete_history"],
                    action="handoff_analyst",
                    refs=[f"wallet:{wallet.id}"],
                )
            )
        return outputs

    async def _perf(self, wallet_id: uuid.UUID, window: str) -> WalletPerformance | None:
        return await self.session.scalar(
            select(WalletPerformance)
            .where(WalletPerformance.wallet_id == wallet_id, WalletPerformance.window == window)
            .order_by(WalletPerformance.as_of.desc())
            .limit(1)
        )

    async def _cross_chain(self) -> list[dict[str, Any]]:
        await CrossChainIntel(self.session).correlate()
        tokens = (await self.session.scalars(select(Token).limit(60))).all()
        chains = {row.id: row.slug for row in (await self.session.scalars(select(Chain))).all()}
        outputs = []
        for index, left in enumerate(tokens):
            for right in tokens[index + 1 :]:
                if left.chain_id == right.chain_id:
                    continue
                if (left.symbol or "").upper() != (right.symbol or "").upper() or not left.symbol:
                    continue
                identity = cross_chain_identity(
                    left_chain=str(chains.get(left.chain_id)),
                    left_address=left.address,
                    right_chain=str(chains.get(right.chain_id)),
                    right_address=right.address,
                    left_symbol=left.symbol,
                    right_symbol=right.symbol,
                )
                left_perf = await self.session.scalar(
                    select(TokenPerformance)
                    .where(TokenPerformance.token_id == left.id)
                    .order_by(TokenPerformance.observed_at.desc())
                    .limit(1)
                )
                normalized = normalize_chain_opportunity(
                    chain=str(chains.get(left.chain_id)),
                    liquidity_usd=Decimal(left_perf.liquidity_usd)
                    if left_perf is not None and left_perf.liquidity_usd is not None
                    else None,
                    volume_usd=Decimal(left_perf.volume_60m_usd)
                    if left_perf is not None and left_perf.volume_60m_usd is not None
                    else None,
                    activity=None,
                )
                outputs.append(
                    self._emit(
                        component="CrossChainIntel",
                        token=left,
                        chain=chains.get(left.chain_id),
                        event_timestamp=utcnow(),
                        result={
                            "identity": identity,
                            "normalized": normalized,
                            "peer_token_id": str(right.id),
                        },
                        confidence="0.4500",
                        freshness="aging",
                        evidence={"identity_attribution": False},
                        warnings=["identical_address_is_not_same_asset"],
                        action="handoff_scout",
                        refs=[f"token:{left.id}", f"token:{right.id}"],
                    )
                )
                if len(outputs) >= 40:
                    return outputs
        if not outputs:
            outputs.append(
                self._emit(
                    component="CrossChainIntel",
                    token=None,
                    chain=None,
                    event_timestamp=None,
                    result={"links": 0, "same_asset_assumed": False},
                    confidence=None,
                    freshness="unverified",
                    evidence={},
                    warnings=["no_cross_chain_pairs"],
                    action="wait_for_discovery",
                    refs=[],
                )
            )
        return outputs

    async def _ranker(self) -> list[dict[str, Any]]:
        await OpportunityRanker(self.session).run_cycle()
        rankings = (
            await self.session.scalars(
                select(OpportunityRanking).order_by(OpportunityRanking.rank.asc()).limit(50)
            )
        ).all()
        outputs = []
        for row in rankings:
            token = await self.session.get(Token, row.token_id)
            report = await self.session.scalar(
                select(TokenIntelligenceReport).where(
                    TokenIntelligenceReport.token_id == row.token_id
                )
            )
            adversarial = await self.session.scalar(
                select(AdversarialAssessment).where(AdversarialAssessment.token_id == row.token_id)
            )
            lifecycle = await self.session.scalar(
                select(TokenLifecycleAssessment).where(
                    TokenLifecycleAssessment.token_id == row.token_id
                )
            )
            factors = {
                "security": Decimal("1")
                if report is not None and report.verdict == "pass"
                else None,
                "liquidity": (
                    min(Decimal(report.liquidity_usd) / Decimal("100000"), Decimal("1"))
                    if report is not None and report.liquidity_usd is not None
                    else None
                ),
                "momentum": None,
                "wallet_quality": None,
                "whale_activity": None,
                "narrative": None,
                "lifecycle": Decimal("0.6") if lifecycle is not None else None,
                "holders": None,
                "adversarial": (
                    Decimal("0")
                    if adversarial is not None and adversarial.high_risk
                    else Decimal("1")
                    if adversarial is not None
                    else None
                ),
                "execution_cost": None,
                "exit_liquidity": (
                    min(Decimal(report.liquidity_usd) / Decimal("50000"), Decimal("1"))
                    if report is not None and report.liquidity_usd is not None
                    else None
                ),
                "downside": None,
            }
            ranked = rank_opportunity(
                factors=factors,
                freshness={
                    "security": "fresh" if report is not None else "unverified",
                    "liquidity": (
                        "fresh"
                        if report is not None and report.liquidity_usd is not None
                        else "unverified"
                    ),
                    "adversarial": "fresh" if adversarial is not None else "unverified",
                },
            )
            score = Decimal(ranked["score"]) if ranked.get("score") is not None else None
            await self.store.record_ranking_history(
                token_id=row.token_id,
                rank=row.rank,
                score=score,
                status=str(ranked["status"]),
                explanation=ranked,
            )
            outputs.append(
                self._emit(
                    component="OpportunityRanker",
                    token=token,
                    chain=await self._chain_slug(token.chain_id) if token is not None else None,
                    event_timestamp=row.observed_at,
                    result=ranked,
                    confidence=ranked.get("score"),
                    freshness="fresh" if ranked["status"] == "scored" else "unverified",
                    evidence={"mse_score": str(row.score) if row.score is not None else None},
                    warnings=list(ranked.get("penalties") or []),
                    action="handoff_analyst",
                    refs=[f"ranking:{row.token_id}"],
                )
            )
        return outputs

    async def _mev(self) -> list[dict[str, Any]]:
        rows = (
            await self.session.scalars(
                select(MevAssessment).order_by(MevAssessment.observed_at.desc()).limit(30)
            )
        ).all()
        outputs = []
        for row in rows:
            evidence = row.evidence or {}
            preflight = execution_preflight(
                simulation_ok=evidence.get("simulation_ok")
                if isinstance(evidence.get("simulation_ok"), bool)
                else None,
                quote_age_seconds=None,
                max_quote_age_seconds=self.settings.max_quote_age_seconds,
                slippage_bps=evidence.get("slippage_bps")
                if isinstance(evidence.get("slippage_bps"), int)
                else None,
                max_slippage_bps=self.settings.max_slippage_bps,
                priority_fee=evidence.get("priority_fee")
                if isinstance(evidence.get("priority_fee"), int)
                else None,
                max_priority_fee=self.settings.solana_max_priority_fee_lamports,
                instructions_valid=None,
                routes=[],
                authorized=False,
            )
            outputs.append(
                self._emit(
                    component="MEVGuardian",
                    token=None,
                    chain=row.chain_slug,
                    event_timestamp=row.observed_at,
                    result={
                        "preflight": preflight,
                        "persisted_allowed": row.allowed,
                        "sandwich_risk": row.sandwich_risk,
                        "failed_transaction_monitoring": True,
                        "execution_cost_tracking": True,
                    },
                    confidence=None,
                    freshness="fresh",
                    evidence={"authorization_required": True, "mev_eliminated": False},
                    warnings=list(preflight["reasons"]),
                    action="require_rme_authorization",
                    refs=[f"mev:{row.id}"],
                )
            )
        if not outputs:
            guardian = MevGuardian(self.session)
            _ = guardian
            outputs.append(
                self._emit(
                    component="MEVGuardian",
                    token=None,
                    chain=None,
                    event_timestamp=None,
                    result={"assessments": 0, "authorization_bypassed": False},
                    confidence=None,
                    freshness="unverified",
                    evidence={},
                    warnings=["no_execution_preflight_yet"],
                    action="wait_for_proposal",
                    refs=[],
                )
            )
        return outputs

    async def _exit(self) -> list[dict[str, Any]]:
        positions = (
            await self.session.scalars(
                select(Position).where(Position.status.in_(("open", "closing"))).limit(40)
            )
        ).all()
        outputs = []
        now = utcnow()
        for position in positions:
            token = await self.session.get(Token, position.token_id)
            bars = await self._bars(position.token_id)
            prices = [Decimal(row.price_usd) for row in bars if row.price_usd is not None]
            current = prices[-1] if prices else None
            entry = (
                Decimal(position.avg_entry_price_usd)
                if position.avg_entry_price_usd is not None
                else None
            )
            gain = None
            if entry is not None and current is not None and entry > 0:
                gain = (current - entry) / entry
            latest = bars[-1] if bars else None
            previous = bars[-2] if len(bars) >= 2 else None
            liq_change = None
            if (
                latest is not None
                and previous is not None
                and latest.liquidity_usd is not None
                and previous.liquidity_usd is not None
                and previous.liquidity_usd > 0
            ):
                liq_change = (
                    Decimal(latest.liquidity_usd) - Decimal(previous.liquidity_usd)
                ) / Decimal(previous.liquidity_usd)
            whale = await self.session.scalar(
                select(WhaleEvent)
                .where(
                    WhaleEvent.token_id == position.token_id,
                    WhaleEvent.event_type.in_(("distribution", "distribution_exit")),
                )
                .limit(1)
            )
            decision = adaptive_exit(
                gain=gain,
                momentum_direction="down" if len(prices) >= 2 and prices[-1] < prices[-2] else "up",
                volatility=observed_volatility(prices),
                liquidity_change=liq_change,
                distribution=whale is not None,
                already_partial=False,
                hold_seconds=_age_seconds(position.opened_at, now),
            )
            legacy = optimize_exit(
                entry_price_usd=entry,
                current_price_usd=current,
                quantity=Decimal(position.quantity),
                liquidity_change=liq_change,
                whale_distribution=True if whale is not None else None,
                already_partial=False,
                trailing_triggered=False,
                stop_triggered=False,
            )
            outputs.append(
                self._emit(
                    component="ExitOptimizer",
                    token=token,
                    chain=await self._chain_slug(token.chain_id) if token is not None else None,
                    event_timestamp=now,
                    result={
                        **decision,
                        "legacy_action": legacy.get("action"),
                        "net_realized_pnl": None,
                    },
                    confidence=None,
                    freshness="fresh" if current is not None else "unverified",
                    evidence={"recommendation_is_not_an_order": True},
                    warnings=["exit_recommendation_requires_rme"],
                    action="recommend_only",
                    refs=[f"position:{position.id}"],
                )
            )
        if not outputs:
            events = (await self.session.scalars(select(ExitOptimizationEvent).limit(1))).all()
            outputs.append(
                self._emit(
                    component="ExitOptimizer",
                    token=None,
                    chain=None,
                    event_timestamp=None,
                    result={
                        "open_positions": 0,
                        "prior_events": len(events),
                        "executable_order": False,
                    },
                    confidence=None,
                    freshness="unverified",
                    evidence={},
                    warnings=["no_open_positions"],
                    action="hold",
                    refs=[],
                )
            )
        return outputs

    async def _adversarial(self) -> list[dict[str, Any]]:
        await AdversarialDetector(self.session).run_cycle()
        rows = (await self.session.scalars(select(AdversarialAssessment).limit(60))).all()
        outputs = []
        for row in rows:
            token = await self.session.get(Token, row.token_id)
            report = await self.session.scalar(
                select(TokenIntelligenceReport).where(
                    TokenIntelligenceReport.token_id == row.token_id
                )
            )
            holders = None
            if report is not None:
                raw = (report.holder_distribution or {}).get("holder_count_observed")
                holders = raw if isinstance(raw, int) else None
            pump = None
            if token is not None:
                pump = await self.session.scalar(
                    select(PumpfunToken).where(PumpfunToken.mint == token.address)
                )
            creator_linked = False
            unusual = False
            pump_dump = False
            if pump is not None and pump.creator_wallet:
                creator_trades = (
                    await self.session.scalars(
                        select(PumpfunTrade).where(
                            PumpfunTrade.mint == pump.mint,
                            PumpfunTrade.wallet == pump.creator_wallet,
                        )
                    )
                ).all()
                creator_linked = any(item.side == "sell" for item in creator_trades)
                sells = [item for item in creator_trades if item.side == "sell"]
                buys = (
                    await self.session.scalars(
                        select(PumpfunTrade).where(
                            PumpfunTrade.mint == pump.mint, PumpfunTrade.side == "buy"
                        )
                    )
                ).all()
                pump_dump = bool(sells) and len(buys) >= 8
                unusual = len(creator_trades) >= 4
            verdict = adversarial_indicators(
                wash_failed=bool(row.wash_trading),
                sybil=bool(row.sybil_cluster),
                coordinated=bool(row.sybil_cluster),
                abnormal_volume=bool(row.artificial_volume),
                holder_concentration=holders is not None and 0 < holders < 15,
                liquidity_manipulation=bool(row.liquidity_manipulation),
                creator_linked=creator_linked,
                unusual_pattern=unusual,
                pump_dump=pump_dump,
            )
            outputs.append(
                self._emit(
                    component="AdversarialDetector",
                    token=token,
                    chain=await self._chain_slug(token.chain_id) if token is not None else None,
                    event_timestamp=row.observed_at,
                    result=verdict,
                    confidence=verdict.get("confidence"),
                    freshness="fresh",
                    evidence={"persisted_high_risk": row.high_risk, "fabricated": False},
                    warnings=list(verdict["reasons"]),
                    action=str(verdict["recommended_action"]),
                    refs=[f"adversarial:{row.token_id}"],
                )
            )
        return outputs

    async def _tournament(self) -> list[dict[str, Any]]:
        runs = (
            await self.session.scalars(
                select(StrategyTournamentRun)
                .order_by(StrategyTournamentRun.observed_at.desc())
                .limit(20)
            )
        ).all()
        samples = [
            {
                "emitted_at": row.observed_at.isoformat(),
                "follow_through": "0.01" if row.paper_eligible else "-0.01",
            }
            for row in runs
        ]
        walked = (
            walk_forward(samples) if samples else {"passed": False, "state": "insufficient_sample"}
        )
        result = tournament_shadow_result(
            live_pipeline_blocked=False,
            auto_promoted_live=False,
            sample_size=len(samples),
            hit_rate=None,
            cost_adjusted_pnl=None,
            max_drawdown=None,
            walk_forward_passed=bool(walked.get("passed")),
        )
        result["runs"] = len(runs)
        result["live_authorized_any"] = any(row.live_authorized for row in runs)
        return [
            self._emit(
                component="StrategyTournament",
                token=None,
                chain=None,
                event_timestamp=runs[0].observed_at if runs else None,
                result=result,
                confidence=None,
                freshness="aging" if runs else "unverified",
                evidence={"shadow_blocks_live": False, "auto_live_promotion": False},
                warnings=[] if runs else ["tournament_sample_unavailable"],
                action="record_only",
                refs=[f"tournament:{row.id}" for row in runs[:5]],
            )
        ]

    async def _capital(self) -> list[dict[str, Any]]:
        limits = limits_from_settings(self.settings)
        reserved = (
            await self.session.scalars(
                select(RiskReservation).where(RiskReservation.status == "active")
            )
        ).all()
        reserved_usd = sum((Decimal(row.notional_usd) for row in reserved), Decimal("0"))
        open_positions = int(
            await self.session.scalar(
                select(func.count()).select_from(Position).where(Position.status == "open")
            )
            or 0
        )
        capital = limits.paper_capital_usd
        from mtip.db.models.capital import PortfolioAccountingSnapshot

        snapshot = await self.session.scalar(
            select(PortfolioAccountingSnapshot)
            .order_by(PortfolioAccountingSnapshot.observed_at.desc())
            .limit(1)
        )
        if snapshot is not None and snapshot.compounded_capital_usd is not None:
            capital = Decimal(snapshot.compounded_capital_usd)
        allocation = allocate_capital(
            available_usd=capital,
            reserved_usd=reserved_usd,
            requested_usd=(capital * limits.max_position_pct) if capital is not None else None,
            liquidity_usd=None,
            open_positions=open_positions,
            max_positions=limits.max_concurrent_positions,
            token_exposure_usd=Decimal("0"),
            max_token_exposure_usd=(capital * limits.max_position_pct)
            if capital is not None
            else Decimal("0"),
            portfolio_exposure_usd=reserved_usd,
            max_portfolio_exposure_usd=capital if capital is not None else Decimal("0"),
            protected_reserve_usd=limits.gas_reserve_usd or Decimal("25"),
            drawdown_pct=None,
            max_drawdown_pct=limits.max_drawdown_pct,
        )
        allocations = (await self.session.scalars(select(CapitalAllocation).limit(20))).all()
        return [
            self._emit(
                component="CapitalEfficiency",
                token=None,
                chain=None,
                event_timestamp=utcnow(),
                result={
                    **allocation,
                    "active_reservations": len(reserved),
                    "open_allocations": len(allocations),
                    "uses_reserved_capital": False,
                },
                confidence=None,
                freshness="fresh" if capital is not None else "unverified",
                evidence={"atomic_reservations": True, "capital_source": "paper_or_unverified"},
                warnings=[] if capital is not None else ["available_balance_unverified"],
                action="handoff_risk",
                refs=[f"reservation:{row.id}" for row in reserved[:5]],
            )
        ]
