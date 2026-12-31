"""One MSE cycle: regime, strategies, opportunity scores, comparison, events."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.cache.redis import RedisClient
from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.market import Token, TokenPerformance
from mtip.db.models.mcie import TokenIntelligenceReport
from mtip.db.models.trading import StrategySignal, TradingStrategy
from mtip.db.models.wallets import Wallet, WalletCluster, WalletClusterMember, WalletPerformance
from mtip.db.models.wie import WalletTokenLink
from mtip.htis.types import QUOTE_MINTS
from mtip.ingestion.publisher import IngestionPublisher
from mtip.logging import get_logger
from mtip.mse.comparison import evaluate_strategy_sample, rank_strategies
from mtip.mse.hybrid import evaluate_hybrid
from mtip.mse.independent import evaluate_independent
from mtip.mse.persist import MseStore
from mtip.mse.regime import classify_regime
from mtip.mse.scoring import score_opportunity
from mtip.mse.smart_money import (
    evaluate_smart_money_entry,
    evaluate_smart_money_exit,
    risk_adjusted_size,
    wallet_is_qualified,
)
from mtip.mse.types import PURCHASE_ROLES
from mtip.providers.integrity import IntegrityStore

logger = get_logger(__name__)


def _decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _parse_time(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed


class MseEngine:
    def __init__(
        self,
        settings: Settings,
        session: AsyncSession,
        publisher: IngestionPublisher,
        redis: RedisClient,
    ) -> None:
        self.settings = settings
        self.session = session
        self.publisher = publisher
        self.redis = redis
        self.store = MseStore(session)

    async def run_cycle(self) -> dict[str, Any]:
        correlation_id = uuid.uuid4()
        cycle_key = utcnow().strftime("%Y%m%d%H%M")
        chain = await self.store.chain("solana")
        strategies = await self.store.ensure_strategies(self.settings)
        by_family = {row.family: row for row in strategies}

        integrity = await IntegrityStore(self.redis).load()
        market_reliable = bool(integrity and integrity.market_data_reliable)

        reports = (
            await self.session.execute(
                select(TokenIntelligenceReport, Token)
                .join(Token, Token.id == TokenIntelligenceReport.token_id)
                .where(Token.address.notin_(QUOTE_MINTS))
                .order_by(TokenIntelligenceReport.assessed_at.desc())
                .limit(self.settings.mse_token_limit)
            )
        ).all()

        series_by_token: dict[str, list[dict[str, Any]]] = {}
        token_bars: dict[uuid.UUID, list[dict[str, Any]]] = {}
        for _report, token in reports:
            bars = await self._load_bars(token.id)
            token_bars[token.id] = bars
            if token.chain_id == chain.id:
                series_by_token[str(token.id)] = bars

        regime = classify_regime(series_by_token)
        await self.store.save_regime(
            chain_id=chain.id,
            regime=str(regime["regime"]),
            confidence=_decimal(regime.get("confidence")),
            detail=dict(regime.get("detail") or {}),
        )
        await self.publisher.publish(
            "mse.regime.classified",
            {
                "chain": "solana",
                "regime": regime["regime"],
                "confidence": str(regime["confidence"]) if regime.get("confidence") else None,
                "detail": regime.get("detail"),
            },
            idempotency_key=f"mse.regime.classified:{cycle_key}",
            correlation_id=correlation_id,
        )

        qualified = await self._qualified_wallets()
        cluster_risk_tokens = await self._cluster_risk_tokens()
        signals_emitted = 0
        scored = 0
        blocked = 0

        for report, token in reports:
            bars = token_bars.get(token.id) or []
            latest = bars[-1] if bars else {}
            price = _decimal(latest.get("price_usd"))
            liquidity = report.liquidity_usd
            volume = report.volume_60m_usd
            top10 = _decimal((report.holder_distribution or {}).get("top10_pct_ex_infra"))
            smart = await self._evaluate_token_smart_money(
                token=token,
                report=report,
                qualified=qualified,
                market_reliable=market_reliable,
                price=price,
                liquidity=liquidity,
            )
            independent = evaluate_independent(
                bars,
                mcie_verdict=report.verdict,
                market_data_reliable=market_reliable,
            )
            hybrid = evaluate_hybrid(
                mcie_verdict=report.verdict,
                market_data_reliable=market_reliable,
                liquidity_usd=liquidity,
                volume_60m_usd=volume,
                smart_money=smart,
                independent=independent,
                top10_pct_ex_infra=top10,
                top10_max_pct=self.settings.screen_top10_holder_max_pct,
                wie_cluster_risk=token.id in cluster_risk_tokens,
                htis_trader_quality=_decimal(smart.get("htis_quality")),
            )
            momentum = None
            if independent.get("indicators", {}).get("last_price_usd") and len(bars) >= 2:
                first = _decimal(bars[0].get("price_usd"))
                last = _decimal(bars[-1].get("price_usd"))
                if first is not None and last is not None and first > 0:
                    momentum = (last - first) / first
            from mtip.db.models.intel import (
                AdversarialAssessment,
                SocialAuthenticityAssessment,
                TokenLifecycleAssessment,
                WalletReliabilityScore,
            )

            social = await self.session.scalar(
                select(SocialAuthenticityAssessment).where(
                    SocialAuthenticityAssessment.token_id == token.id
                )
            )
            lifecycle = await self.session.scalar(
                select(TokenLifecycleAssessment).where(
                    TokenLifecycleAssessment.token_id == token.id
                )
            )
            adversarial = await self.session.scalar(
                select(AdversarialAssessment).where(AdversarialAssessment.token_id == token.id)
            )
            wallet_reliability = None
            wallet_id = smart.get("wallet_id")
            if isinstance(wallet_id, str):
                reliability = await self.session.scalar(
                    select(WalletReliabilityScore).where(
                        WalletReliabilityScore.wallet_id == uuid.UUID(wallet_id)
                    )
                )
                if reliability is not None:
                    wallet_reliability = reliability.score
            opportunity = score_opportunity(
                mcie_verdict=report.verdict,
                market_data_reliable=market_reliable,
                price_usd=price,
                liquidity_usd=liquidity,
                volume_60m_usd=volume,
                min_volume_usd=self.settings.screen_min_volume_60m_usd,
                top10_pct_ex_infra=top10,
                top10_max_pct=self.settings.screen_top10_holder_max_pct,
                momentum=momentum,
                qualified_smart_money=bool(smart.get("viable")),
                wie_cluster_risk=token.id in cluster_risk_tokens,
                htis_quality=_decimal(smart.get("htis_quality")),
                social_verdict=social.verdict if social is not None else None,
                lifecycle_stage=lifecycle.stage if lifecycle is not None else None,
                wallet_reliability=wallet_reliability,
                exit_liquidity_usd=liquidity,
                adversarial_high_risk=bool(adversarial.high_risk) if adversarial else True,
                adversarial_assessed=adversarial is not None,
                weights=self.settings.opportunity_score_weights,
            )
            await self.store.save_opportunity(
                report,
                score=_decimal(opportunity.get("score")),
                status=str(opportunity["status"]),
                detail=opportunity,
            )
            if opportunity["status"] == "scored":
                scored += 1
            else:
                blocked += 1
            await self.publisher.publish(
                "mse.opportunity.scored",
                {
                    "token_id": str(token.id),
                    "address": token.address,
                    "score": opportunity.get("score"),
                    "status": opportunity.get("status"),
                    "reasons": opportunity.get("reasons"),
                },
                idempotency_key=f"mse.opportunity.scored:{cycle_key}:{token.id}",
                correlation_id=correlation_id,
            )

            family_payloads = {
                "smart_money": {
                    **smart,
                    "sizing": risk_adjusted_size(
                        max_position_pct=self.settings.max_position_pct,
                        liquidity_usd=liquidity,
                        confidence=_decimal(smart.get("htis_quality")),
                    ),
                    "opportunity_status": opportunity["status"],
                    "regime": regime["regime"],
                },
                "independent": {
                    **independent,
                    "opportunity_status": opportunity["status"],
                    "regime": regime["regime"],
                },
                "hybrid": {
                    **hybrid,
                    "opportunity_status": opportunity["status"],
                    "regime": regime["regime"],
                },
            }
            from mtip.mse.adaptive import (
                ADAPTIVE_FAMILIES,
                evaluate_adaptive,
                selected_families,
                venue_supports_short,
            )

            short_supported = venue_supports_short("solana")
            chosen = selected_families(str(regime["regime"]), short_supported=short_supported)
            await self._persist_selection(
                token_id=token.id,
                regime=str(regime["regime"]),
                chosen=chosen,
                short_supported=short_supported,
            )
            for family, payload in family_payloads.items():
                strategy = by_family.get(family)
                if strategy is None or not strategy.is_enabled:
                    continue
                direction = str(payload.get("direction") or "watch")
                if direction == "buy" and family not in chosen:
                    continue
                if family == "smart_money" and not payload.get("purchase_observed"):
                    continue
                indicators = payload.get("indicators") or {}
                if family == "independent" and not indicators.get("sufficient"):
                    continue
                if family == "independent" and direction == "watch" and not payload.get("entry"):
                    continue
                if family == "hybrid" and direction == "blocked" and report.verdict != "pass":
                    # Persist fail-closed hybrid blocks only when a candidate existed.
                    if not payload.get("smart_money_viable") and not payload.get(
                        "independent_trade_candidate"
                    ):
                        continue
                confidence = _decimal(payload.get("confidence") or payload.get("htis_quality"))
                emitted = await self.store.emit_signal(
                    strategy=strategy,
                    token_id=token.id,
                    direction=direction,
                    confidence=confidence,
                    payload=payload,
                )
                if emitted is None:
                    continue
                signals_emitted += 1
                await self.publisher.publish(
                    "mse.signal.emitted",
                    {
                        "strategy": strategy.name,
                        "family": family,
                        "token_id": str(token.id),
                        "direction": direction,
                        "confidence": str(confidence) if confidence is not None else None,
                    },
                    idempotency_key=f"mse.signal.emitted:{emitted.id}",
                    correlation_id=correlation_id,
                )
            for family in ADAPTIVE_FAMILIES:
                strategy = by_family.get(family)
                if strategy is None or not strategy.is_enabled:
                    continue
                payload = evaluate_adaptive(
                    family,
                    bars,
                    regime=str(regime["regime"]),
                    mcie_verdict=report.verdict,
                    market_data_reliable=market_reliable,
                    short_supported=short_supported,
                )
                direction = str(payload.get("direction") or "watch")
                if direction not in {"buy", "sell", "exit"}:
                    continue
                emitted = await self.store.emit_signal(
                    strategy=strategy,
                    token_id=token.id,
                    direction=direction,
                    confidence=None,
                    payload=payload,
                )
                if emitted is None:
                    continue
                signals_emitted += 1

        comparison = await self._compare_strategies(strategies, str(regime["regime"]))
        tournament = await self._run_tournament(strategies)
        await self.publisher.publish(
            "mse.strategy.compared",
            {
                "regime": regime["regime"],
                "strategies": [
                    {
                        "name": item["name"],
                        "evaluation_state": item["evaluation_state"],
                        "comparison_rank": item.get("comparison_rank"),
                        "sample_size": item.get("sample_size"),
                    }
                    for item in comparison
                ],
            },
            idempotency_key=f"mse.strategy.compared:{cycle_key}",
            correlation_id=correlation_id,
        )
        await self.store.ingest.save_checkpoint(
            worker_name="mse",
            chain_slug="solana",
            cursor=cycle_key,
            detail={
                "regime": regime["regime"],
                "signals_emitted": signals_emitted,
                "scored": scored,
                "blocked": blocked,
                "qualified_wallets": len(qualified),
            },
        )
        from mtip.intel.cross_chain import CrossChainIntel, OpportunityRanker
        from mtip.intel.predictive import PredictiveIntelligence

        predictive = await PredictiveIntelligence(self.session).run_market_cycle()
        ranked = await OpportunityRanker(self.session).run_cycle()
        cross_chain = await CrossChainIntel(self.session).correlate()
        await self.session.commit()
        summary = {
            "regime": regime["regime"],
            "predictive": predictive,
            "ranked": ranked,
            "tournament": tournament,
            "cross_chain": cross_chain,
            "tokens": len(reports),
            "signals_emitted": signals_emitted,
            "scored": scored,
            "blocked": blocked,
            "qualified_wallets": len(qualified),
        }
        logger.info("mse_cycle_complete", **summary)
        return summary

    async def _persist_selection(
        self,
        *,
        token_id: uuid.UUID,
        regime: str,
        chosen: tuple[str, ...],
        short_supported: bool,
    ) -> None:
        from mtip.db.models.trading import StrategySelection
        from mtip.mse.types import STRATEGY_FAMILIES

        existing = await self.session.scalar(
            select(StrategySelection).where(StrategySelection.token_id == token_id)
        )
        row = existing or StrategySelection(token_id=token_id)
        row.regime = regime
        row.selected_families = list(chosen)
        row.blocked_families = [family for family in STRATEGY_FAMILIES if family not in chosen]
        row.short_supported = short_supported
        row.reasons = (
            ["no_strategy_selected_for_regime"] if not chosen else ["regime_selection_applied"]
        )
        if not short_supported:
            row.reasons.append("spot_venue_blocks_short_strategies")
        row.observed_at = utcnow()
        if existing is None:
            self.session.add(row)

    async def _load_bars(self, token_id: uuid.UUID) -> list[dict[str, Any]]:
        rows = list(
            (
                await self.session.scalars(
                    select(TokenPerformance)
                    .where(TokenPerformance.token_id == token_id)
                    .order_by(TokenPerformance.observed_at.desc())
                    .limit(48)
                )
            ).all()
        )
        rows.reverse()
        return [
            {
                "observed_at": row.observed_at.isoformat(),
                "price_usd": str(row.price_usd) if row.price_usd is not None else None,
                "liquidity_usd": str(row.liquidity_usd) if row.liquidity_usd is not None else None,
                "volume_60m_usd": (
                    str(row.volume_60m_usd) if row.volume_60m_usd is not None else None
                ),
            }
            for row in rows
        ]

    async def _qualified_wallets(self) -> list[dict[str, Any]]:
        rows = (
            await self.session.execute(
                select(Wallet, WalletPerformance)
                .join(WalletPerformance, WalletPerformance.wallet_id == Wallet.id)
                .where(
                    Wallet.data_complete.is_(True),
                    WalletPerformance.window == "90d",
                    WalletPerformance.data_complete.is_(True),
                    WalletPerformance.profitable.is_(True),
                    WalletPerformance.includes_unrealized_only.is_(False),
                )
                .order_by(WalletPerformance.as_of.desc())
            )
        ).all()
        latest: dict[uuid.UUID, dict[str, Any]] = {}
        for wallet, performance in rows:
            if wallet.id in latest:
                continue
            classifications = [
                str(item) for item in (wallet.classifications or performance.classifications or [])
            ]
            if not wallet_is_qualified(
                wallet_complete=wallet.data_complete,
                performance_complete=performance.data_complete,
                profitable=performance.profitable,
                includes_unrealized_only=performance.includes_unrealized_only,
                classifications=classifications,
            ):
                continue
            latest[wallet.id] = {
                "wallet": wallet,
                "performance": performance,
                "classifications": classifications,
            }
        return list(latest.values())

    async def _cluster_risk_tokens(self) -> set[uuid.UUID]:
        rows = (
            await self.session.execute(
                select(
                    WalletTokenLink.token_id,
                    WalletCluster.cluster_type,
                    WalletCluster.confidence,
                )
                .join(
                    WalletClusterMember,
                    WalletClusterMember.wallet_id == WalletTokenLink.wallet_id,
                )
                .join(WalletCluster, WalletCluster.id == WalletClusterMember.cluster_id)
                .where(
                    WalletCluster.cluster_type.in_(
                        ("coordinated_trading", "repeated_launch", "funding_cohort")
                    ),
                    WalletCluster.confidence.in_(("verified", "probable")),
                )
            )
        ).all()
        return {token_id for token_id, _type, _confidence in rows}

    async def _evaluate_token_smart_money(
        self,
        *,
        token: Token,
        report: TokenIntelligenceReport,
        qualified: list[dict[str, Any]],
        market_reliable: bool,
        price: Decimal | None,
        liquidity: Decimal | None,
    ) -> dict[str, Any]:
        if not qualified:
            return {
                "family": "smart_money",
                "qualified": False,
                "purchase_observed": False,
                "viable": False,
                "direction": "blocked",
                "blind_copy": False,
                "reasons": [
                    "no complete realized-profitable qualified wallets are currently available"
                ],
                "htis_quality": None,
            }
        best: dict[str, Any] | None = None
        viable: dict[str, Any] | None = None
        exit_signal: dict[str, Any] | None = None
        for item in qualified:
            wallet: Wallet = item["wallet"]
            performance: WalletPerformance = item["performance"]
            purchase = await self._purchase_for_wallet(wallet.id, token)
            evaluation = evaluate_smart_money_entry(
                qualified=True,
                purchase_observed=purchase is not None,
                purchased_at=purchase.get("purchased_at") if purchase else None,
                mcie_verdict=report.verdict,
                market_data_reliable=market_reliable,
                liquidity_usd=liquidity,
                price_usd=price,
                entry_price_usd=purchase.get("entry_price_usd") if purchase else None,
            )
            quality = performance.consistency_score or performance.win_rate
            evaluation["wallet_id"] = str(wallet.id)
            evaluation["wallet_address"] = wallet.address
            evaluation["htis_quality"] = str(quality) if quality is not None else None
            evaluation["purchase"] = purchase
            closed_at = purchase.get("closed_at") if purchase else None
            sold = bool(
                isinstance(closed_at, datetime) and utcnow() - closed_at <= timedelta(hours=24)
            )
            exit_eval = evaluate_smart_money_exit(
                purchase_observed=purchase is not None,
                qualified_wallet_sold=sold,
                mcie_verdict=report.verdict,
                liquidity_usd=liquidity,
            )
            evaluation["exit"] = exit_eval["exit"]
            evaluation["exit_reasons"] = exit_eval["reasons"]
            if exit_eval["exit"]:
                evaluation["direction"] = "exit"
                evaluation["viable"] = False
                exit_signal = evaluation
                continue
            if evaluation.get("viable") and viable is None:
                viable = evaluation
            if best is None or evaluation.get("purchase_observed"):
                best = evaluation
        if exit_signal is not None:
            return exit_signal
        if viable is not None:
            return viable
        return best or {
            "family": "smart_money",
            "qualified": True,
            "purchase_observed": False,
            "viable": False,
            "direction": "blocked",
            "blind_copy": False,
            "reasons": ["qualified wallets have no verified purchase of this token"],
            "htis_quality": None,
        }

    async def _purchase_for_wallet(
        self, wallet_id: uuid.UUID, token: Token
    ) -> dict[str, Any] | None:
        performance = await self.session.scalar(
            select(WalletPerformance)
            .where(
                WalletPerformance.wallet_id == wallet_id,
                WalletPerformance.window == "90d",
            )
            .order_by(WalletPerformance.as_of.desc())
            .limit(1)
        )
        if performance is not None:
            trades = (performance.activity or {}).get("closed_trades") or []
            latest: dict[str, Any] | None = None
            for trade in trades:
                if not isinstance(trade, dict) or trade.get("mint") != token.address:
                    continue
                opened = _parse_time(trade.get("opened_at"))
                closed = _parse_time(trade.get("closed_at"))
                cost = _decimal(trade.get("cost_usd"))
                qty = _decimal(trade.get("quantity"))
                entry_price = None
                if cost is not None and qty is not None and qty > 0:
                    entry_price = cost / qty
                candidate = {
                    "source": "htis_closed_trade",
                    "purchased_at": opened,
                    "closed_at": closed,
                    "entry_price_usd": entry_price,
                    "mint": token.address,
                }
                if latest is None:
                    latest = candidate
                    continue
                latest_closed = latest.get("closed_at")
                if isinstance(closed, datetime) and (
                    not isinstance(latest_closed, datetime) or closed > latest_closed
                ):
                    latest = candidate
            if latest is not None:
                return latest
        link = await self.session.scalar(
            select(WalletTokenLink)
            .where(
                WalletTokenLink.wallet_id == wallet_id,
                WalletTokenLink.token_id == token.id,
                WalletTokenLink.role.in_(tuple(PURCHASE_ROLES)),
            )
            .order_by(WalletTokenLink.last_observed_at.desc().nulls_last())
            .limit(1)
        )
        if link is None:
            return None
        return {
            "source": "wie_token_link",
            "purchased_at": link.first_observed_at or link.last_observed_at,
            "entry_price_usd": None,
            "mint": token.address,
            "role": link.role,
            "strength": link.strength,
        }

    async def _compare_strategies(
        self, strategies: list[TradingStrategy], regime: str
    ) -> list[dict[str, Any]]:
        evaluations: list[dict[str, Any]] = []
        lookback = utcnow() - timedelta(days=30)
        for strategy in strategies:
            signals = (
                await self.session.scalars(
                    select(StrategySignal)
                    .where(
                        StrategySignal.strategy_id == strategy.id,
                        StrategySignal.emitted_at >= lookback,
                        StrategySignal.direction.in_(("buy", "watch")),
                    )
                    .order_by(StrategySignal.emitted_at.asc())
                )
            ).all()
            samples: list[dict[str, Any]] = []
            for signal in signals:
                if signal.token_id is None:
                    continue
                start_price = await self._price_at_or_before(signal.token_id, signal.emitted_at)
                later_price = await self._price_after(
                    signal.token_id, signal.emitted_at + timedelta(minutes=30)
                )
                if start_price is None or later_price is None or start_price <= 0:
                    continue
                samples.append(
                    {
                        "emitted_at": signal.emitted_at.isoformat(),
                        "follow_through": str((later_price - start_price) / start_price),
                    }
                )
            evaluation = evaluate_strategy_sample(samples)
            evaluation["name"] = strategy.name
            evaluation["family"] = strategy.family
            evaluation["strategy_id"] = str(strategy.id)
            evaluations.append(evaluation)
        ranked = rank_strategies(evaluations)
        rank_by_id = {item["strategy_id"]: item.get("comparison_rank") for item in ranked}
        eval_by_id = {item["strategy_id"]: item for item in ranked}
        for strategy in strategies:
            evaluation = eval_by_id[str(strategy.id)]
            await self.store.update_strategy_evaluation(
                strategy,
                regime=regime,
                evaluation=evaluation,
                rank=rank_by_id.get(str(strategy.id)),
            )
        return ranked

    async def _run_tournament(self, strategies: list[TradingStrategy]) -> dict[str, Any]:
        from mtip.db.models.trading import StrategyTournamentRun
        from mtip.mse.catalog import strategy_definitions
        from mtip.mse.tournament import (
            degradation,
            promotion_state,
            research_parameter_suggestion,
            walk_forward,
        )

        catalog = {item["name"]: item for item in strategy_definitions(self.settings)}
        lookback = utcnow() - timedelta(days=30)
        suspended = 0
        paper_eligible = 0
        for strategy in strategies:
            signals = (
                await self.session.scalars(
                    select(StrategySignal)
                    .where(
                        StrategySignal.strategy_id == strategy.id,
                        StrategySignal.emitted_at >= lookback,
                        StrategySignal.direction == "buy",
                    )
                    .order_by(StrategySignal.emitted_at.asc())
                )
            ).all()
            samples: list[dict[str, Any]] = []
            for signal in signals:
                if signal.token_id is None:
                    continue
                start_price = await self._price_at_or_before(signal.token_id, signal.emitted_at)
                later_price = await self._price_after(
                    signal.token_id, signal.emitted_at + timedelta(minutes=30)
                )
                if start_price is None or later_price is None or start_price <= 0:
                    continue
                samples.append(
                    {
                        "emitted_at": signal.emitted_at.isoformat(),
                        "follow_through": str((later_price - start_price) / start_price),
                    }
                )
            walk = walk_forward(samples)
            decay = degradation(evaluation_state=strategy.evaluation_state, walk=walk)
            expected = catalog.get(strategy.name) or {}
            current_risk = strategy.risk_params or {}
            expected_risk = expected.get("risk_params") or {}
            risk_unchanged = current_risk.get("max_position_pct") == expected_risk.get(
                "max_position_pct"
            ) and current_risk.get("strategy_max_position_pct") == expected_risk.get(
                "strategy_max_position_pct"
            )
            promotion = promotion_state(
                evaluation_state=strategy.evaluation_state,
                walk_passed=bool(walk.get("passed")),
                degraded=bool(decay["degraded"]),
                risk_limits_unchanged=risk_unchanged,
            )
            if decay["degraded"] and strategy.is_enabled:
                strategy.is_enabled = False
                suspended += 1
            if promotion["paper_eligible"]:
                paper_eligible += 1
            history = dict(strategy.performance_history or {})
            prior_live = bool((history.get("live_promotion") or {}).get("authorized"))
            live_authorized = bool(
                prior_live and promotion["paper_eligible"] and not decay["degraded"]
            )
            history["tournament"] = {
                "stage": promotion["stage"],
                "paper_eligible": promotion["paper_eligible"],
                "live_authorized": live_authorized,
                "walk_forward": walk,
                "degradation": decay,
                "parameter_suggestion": research_parameter_suggestion(samples),
            }
            strategy.performance_history = history
            self.session.add(
                StrategyTournamentRun(
                    strategy_id=strategy.id,
                    stage=str(promotion["stage"]),
                    paper_eligible=bool(promotion["paper_eligible"]),
                    live_authorized=live_authorized,
                    degraded=bool(decay["degraded"]),
                    suspended=bool(decay["degraded"]),
                    evidence={
                        "walk_forward": walk,
                        "promotion": promotion,
                        "risk_limits_unchanged": risk_unchanged,
                        "sample_size": len(samples),
                        "realized_pnl": None,
                    },
                    observed_at=utcnow(),
                )
            )
        await self.session.flush()
        return {
            "evaluated": len(strategies),
            "paper_eligible": paper_eligible,
            "suspended": suspended,
            "live_authorized": sum(
                1
                for strategy in strategies
                if bool(
                    ((strategy.performance_history or {}).get("tournament") or {}).get(
                        "live_authorized"
                    )
                )
            ),
        }

    async def _price_at_or_before(self, token_id: uuid.UUID, when: datetime) -> Decimal | None:
        return await self.session.scalar(
            select(TokenPerformance.price_usd)
            .where(
                TokenPerformance.token_id == token_id,
                TokenPerformance.observed_at <= when,
                TokenPerformance.price_usd.is_not(None),
            )
            .order_by(TokenPerformance.observed_at.desc())
            .limit(1)
        )

    async def _price_after(self, token_id: uuid.UUID, when: datetime) -> Decimal | None:
        return await self.session.scalar(
            select(TokenPerformance.price_usd)
            .where(
                TokenPerformance.token_id == token_id,
                TokenPerformance.observed_at >= when,
                TokenPerformance.price_usd.is_not(None),
            )
            .order_by(TokenPerformance.observed_at.asc())
            .limit(1)
        )
