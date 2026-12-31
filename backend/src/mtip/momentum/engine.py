"""Evaluate token and position momentum from persisted market and trade evidence."""

from __future__ import annotations

from decimal import Decimal
from time import perf_counter
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.copytrade import CopyWalletPosition, FollowerCopyPosition
from mtip.db.models.intel import (
    AdversarialAssessment,
    OpportunityRanking,
    TokenHolderSnapshot,
    TokenLifecycleAssessment,
    WalletReliabilityScore,
    WhaleEvent,
)
from mtip.db.models.market import Token, TokenPerformance
from mtip.db.models.mcie import TokenIntelligenceReport
from mtip.db.models.momentum import (
    MomentumContinuationAssessment,
    MomentumContinuationConfig,
    MomentumDecisionEvent,
    MomentumOutcomeReview,
)
from mtip.db.models.mse import MarketRegimeSnapshot
from mtip.db.models.profit import ExecutableSellQuote, PositionProfitState
from mtip.db.models.pumpfun import PumpfunBondingCurve, PumpfunToken, PumpfunTrade
from mtip.db.models.trading import Position
from mtip.db.models.wallets import Wallet, WalletClusterMember
from mtip.momentum.engines import (
    buying_pressure,
    calibrate_from_reviews,
    classify_momentum,
    classify_regime,
    copy_momentum_divergence,
    exit_capacity,
    holding_decision,
    liquidity_health,
    market_regime,
    momentum_score,
    monotonic_trail,
    multi_timeframe,
    outcome_review,
    propose_trail,
    reentry_allowed,
    selling_pressure,
    shadow_compare,
    structure,
    validate_freshness,
    whale_flow,
)
from mtip.profit.engines import net_pnl
from mtip.rme.capital import LIQUIDITY_CAP_PCT, observed_volatility


class MomentumEngine:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    async def run_cycle(self) -> dict[str, Any]:
        started = perf_counter()
        config = await self._config()
        tokens = await self._tokens()
        written = 0
        regimes: list[str] = []
        for token in tokens:
            assessment = await self._assess(token, config)
            if assessment is not None and assessment.regime:
                regimes.append(assessment.regime)
            written += 1
        mse = await self.session.scalar(
            select(MarketRegimeSnapshot).order_by(MarketRegimeSnapshot.observed_at.desc()).limit(1)
        )
        reviews = await self._review_outcomes()
        await self.session.flush()
        elapsed_ms = int((perf_counter() - started) * 1000)
        return {
            "assessed": written,
            "reviews": reviews,
            "market_regime": market_regime(regimes, mse.regime if mse is not None else None),
            "cycle_latency_ms": elapsed_ms,
            "live_execution": False,
            "authorizes_trade": False,
        }

    async def _config(self) -> MomentumContinuationConfig:
        row = await self.session.scalar(
            select(MomentumContinuationConfig).where(
                MomentumContinuationConfig.profile == "default"
            )
        )
        if row is None:
            row = MomentumContinuationConfig(profile="default")
            self.session.add(row)
            await self.session.flush()
        return row

    async def _tokens(self) -> list[Token]:
        open_ids = (
            await self.session.scalars(
                select(Position.token_id).where(Position.status.in_(("open", "closing")))
            )
        ).all()
        recent = (
            await self.session.scalars(select(Token).order_by(Token.first_seen_at.desc()).limit(40))
        ).all()
        by_id = {token.id: token for token in recent}
        for token_id in open_ids:
            if token_id not in by_id:
                token = await self.session.get(Token, token_id)
                if token is not None:
                    by_id[token.id] = token
        return list(by_id.values())

    async def _assess(
        self, token: Token, config: MomentumContinuationConfig
    ) -> MomentumContinuationAssessment | None:
        now = utcnow()
        bars = list(
            (
                await self.session.scalars(
                    select(TokenPerformance)
                    .where(TokenPerformance.token_id == token.id)
                    .order_by(TokenPerformance.observed_at.asc())
                    .limit(96)
                )
            ).all()
        )
        aligned = [row for row in bars if row.price_usd is not None]
        timestamps = [row.observed_at for row in aligned]
        prices = [Decimal(row.price_usd) for row in aligned if row.price_usd is not None]
        volumes = [
            Decimal(row.volume_60m_usd) if row.volume_60m_usd is not None else Decimal("0")
            for row in aligned
        ]
        frames = multi_timeframe(timestamps=timestamps, prices=prices, volumes=volumes)
        latest = aligned[-1] if aligned else (bars[-1] if bars else None)
        previous = aligned[-2] if len(aligned) >= 2 else None
        bar_freshness = validate_freshness(
            observed_at=latest.observed_at if latest is not None else None,
            now=now,
            max_age_seconds=config.max_data_age_seconds,
        )
        trades = list(
            (
                await self.session.scalars(
                    select(PumpfunTrade)
                    .where(PumpfunTrade.mint == token.address, PumpfunTrade.status == "confirmed")
                    .order_by(PumpfunTrade.block_time.desc())
                    .limit(80)
                )
            ).all()
        )
        trade_freshness = validate_freshness(
            observed_at=trades[0].block_time if trades and trades[0].block_time else None,
            now=now,
            max_age_seconds=config.max_data_age_seconds,
        )
        liquidity = (
            Decimal(latest.liquidity_usd)
            if latest is not None and latest.liquidity_usd is not None
            else None
        )
        previous_liquidity = (
            Decimal(previous.liquidity_usd)
            if previous is not None and previous.liquidity_usd is not None
            else None
        )
        pressure = buying_pressure(
            [
                {
                    "side": row.side,
                    "wallet": row.wallet,
                    "volume": row.sol_amount_lamports,
                    "large": row.large_trade is True,
                }
                for row in trades
            ],
            liquidity_usd=liquidity,
        )
        sells = selling_pressure(pressure)
        whale = await self._whale(token, trades, pressure)
        quote = await self.session.scalar(
            select(ExecutableSellQuote)
            .where(ExecutableSellQuote.token_id == token.id)
            .order_by(ExecutableSellQuote.observed_at.desc())
            .limit(1)
        )
        position = await self.session.scalar(
            select(Position).where(
                Position.token_id == token.id, Position.status.in_(("open", "closing"))
            )
        )
        quote_freshness = validate_freshness(
            observed_at=quote.observed_at if quote is not None else None,
            now=now,
            max_age_seconds=min(config.max_data_age_seconds, self.settings.max_quote_age_seconds),
        )
        quote_fresh = bool(quote is not None and not quote.stale and quote_freshness["fresh"])
        impact = None
        if quote is not None and isinstance(quote.evidence, dict):
            raw_impact = quote.evidence.get("price_impact_bps")
            if raw_impact is not None:
                try:
                    impact = int(raw_impact)
                except (TypeError, ValueError):
                    impact = None
        capacity = exit_capacity(
            position_quantity=Decimal(position.quantity) if position is not None else None,
            executable_proceeds_usd=(
                Decimal(quote.proceeds_usd)
                if quote is not None and quote.proceeds_usd is not None
                else None
            ),
            max_slippage_bps=self.settings.max_slippage_bps,
            liquidity_usd=liquidity,
            quote_fresh=quote_fresh,
            price_impact_bps=impact,
        )
        reserve_change = await self._reserve_change(token)
        health = liquidity_health(
            liquidity_usd=liquidity,
            previous_liquidity_usd=previous_liquidity,
            reserve_change=reserve_change,
            quote_fresh=quote_fresh or position is None,
        )
        struct = structure(prices)
        lifecycle = await self.session.scalar(
            select(TokenLifecycleAssessment).where(TokenLifecycleAssessment.token_id == token.id)
        )
        liquidity_change = (
            Decimal(str(health["liquidity_change"])) if health.get("liquidity_change") else None
        )
        regime = classify_regime(
            lifecycle=lifecycle.stage if lifecycle is not None else None,
            direction=frames.get("direction"),
            volatility=observed_volatility(prices),
            liquidity_change=liquidity_change,
            trade_count=len(trades) if trades else (0 if bar_freshness["fresh"] else None),
        )
        adversarial = await self.session.scalar(
            select(AdversarialAssessment).where(AdversarialAssessment.token_id == token.id)
        )
        report = await self.session.scalar(
            select(TokenIntelligenceReport).where(TokenIntelligenceReport.token_id == token.id)
        )
        ranking = await self.session.scalar(
            select(OpportunityRanking).where(OpportunityRanking.token_id == token.id)
        )
        reliability = await self._wallet_quality(trades)
        forecast_direction = frames.get("direction")
        factors = {
            "price_acceleration": (
                Decimal("0.7")
                if forecast_direction == "up"
                else Decimal("0.3")
                if forecast_direction
                else None
            ),
            "volume_acceleration": _signed_factor(frames.get("volume_acceleration")),
            "imbalance": (
                (Decimal(str(pressure["imbalance"])) + Decimal("1")) / Decimal("2")
                if pressure.get("imbalance") is not None
                else None
            ),
            "structure": (
                Decimal("0.8")
                if struct.get("higher_high")
                else Decimal("0.4")
                if struct.get("higher_high") is not None
                else None
            ),
            "liquidity": (
                Decimal("0.8")
                if health["status"] == "healthy"
                else Decimal("0.2")
                if health["status"] in {"deteriorating", "failed"}
                else None
            ),
            "whale": (
                Decimal("0.7")
                if whale.get("independent_accumulation")
                else Decimal("0.3")
                if whale.get("distribution_events")
                else None
            ),
            "wallet_quality": reliability,
            "lifecycle": Decimal("0.6") if lifecycle is not None else None,
            "adversarial": (
                Decimal("0")
                if adversarial is not None and adversarial.high_risk
                else Decimal("1")
                if adversarial is not None
                else None
            ),
            "regime": _regime_factor(regime),
        }
        if health["status"] in {"deteriorating", "failed"} and factors["liquidity"] is not None:
            factors["liquidity"] = min(factors["liquidity"], Decimal("0.25"))
        scored = momentum_score(
            factors=factors,
            freshness={
                "price_acceleration": str(bar_freshness["state"]),
                "liquidity": "fresh" if liquidity is not None else "unverified",
                "imbalance": str(trade_freshness["state"]) if trades else "unverified",
            },
        )
        profit_state = None
        net_return = None
        hold_seconds = None
        trail_pct = None
        if position is not None:
            hold_seconds = max(int((now - position.opened_at).total_seconds()), 0)
            profit_state = await self.session.scalar(
                select(PositionProfitState).where(PositionProfitState.position_id == position.id)
            )
            trail_pct = (
                Decimal(profit_state.trail_pct)
                if profit_state is not None and profit_state.trail_pct is not None
                else None
            )
            entry_cost = None
            if position.avg_entry_price_usd is not None:
                entry_cost = Decimal(position.avg_entry_price_usd) * Decimal(position.quantity)
            proceeds = (
                Decimal(quote.proceeds_usd)
                if quote is not None and quote.proceeds_usd is not None and quote_fresh
                else None
            )
            pnl = net_pnl(
                exit_proceeds_usd=proceeds,
                entry_cost_usd=entry_cost,
                entry_fees_usd=Decimal("0"),
                exit_fees_usd=Decimal("0") if proceeds is not None else None,
                priority_fees_usd=Decimal("0"),
                network_costs_usd=Decimal("0"),
                other_costs_usd=Decimal("0"),
                realized=False,
            )
            if pnl.get("net_pnl_usd") is not None and entry_cost not in {None, Decimal("0")}:
                net_return = Decimal(str(pnl["net_pnl_usd"])) / entry_cost
        classified = classify_momentum(
            score=Decimal(scored["score"]) if scored.get("score") else None,
            direction=frames.get("direction"),
            pressure=pressure,
            whale=whale,
            liquidity_status=str(health["status"]),
            adversarial_high_risk=bool(adversarial.high_risk) if adversarial else None,
            security_failed=report is not None and report.verdict == "reject",
            exit_executable=(
                capacity.get("sellable_quantity") not in {None, "0"} or position is None
            ),
            structure_state=struct,
            confidence=Decimal(scored["confidence"]) if scored.get("confidence") else None,
            data_fresh=bool(bar_freshness["fresh"]),
            acceleration=(
                Decimal(str(frames["acceleration"])) if frames.get("acceleration") else None
            ),
            net_return=net_return,
        )
        held = holding_decision(
            classification=str(classified["classification"]),
            action=str(classified["action"]),
            hold_seconds=hold_seconds,
            net_return=net_return,
            strategy_expiry_seconds=config.strategy_expiry_seconds,
            max_monitor_seconds=config.max_monitor_seconds,
        )
        proposed = propose_trail(
            volatility=observed_volatility(prices),
            classification=str(classified["classification"]),
            liquidity_status=str(health["status"]),
            unrealized_return=net_return,
        )
        tightened = monotonic_trail(trail_pct, proposed)
        follower = await self.session.scalar(
            select(FollowerCopyPosition).where(
                FollowerCopyPosition.token_id == token.id,
                FollowerCopyPosition.status == "open",
            )
        )
        divergence = None
        if follower is not None:
            source_exited = False
            if follower.source_wallet_id is not None:
                source = await self.session.scalar(
                    select(CopyWalletPosition).where(
                        CopyWalletPosition.wallet_id == follower.source_wallet_id,
                        CopyWalletPosition.token_id == token.id,
                    )
                )
                source_exited = source is not None and source.status == "closed"
            divergence = copy_momentum_divergence(
                source_exited=source_exited,
                mt_action=str(held["action"]),
                source_momentum=None,
                mt_momentum=str(classified["classification"]),
            )
        closed = await self.session.scalar(
            select(Position)
            .where(Position.token_id == token.id, Position.status == "closed")
            .order_by(Position.closed_at.desc())
            .limit(1)
        )
        reentry = reentry_allowed(
            fresh_quote=quote_fresh,
            liquidity_ok=health["status"] == "healthy",
            momentum_ok=classified["classification"] == "STRONG_BULLISH_CONTINUATION",
            security_pass=report is not None and report.verdict == "pass",
            risk_authorized=False,
            duplicate_event=position is not None,
            prior_profit_only=closed is not None
            and classified["classification"] != "STRONG_BULLISH_CONTINUATION",
            wallet_reassessed=reliability is not None,
        )
        existing = await self.session.scalar(
            select(MomentumContinuationAssessment).where(
                MomentumContinuationAssessment.token_id == token.id
            )
        )
        previous_action = existing.action if existing is not None else None
        row = existing or MomentumContinuationAssessment(token_id=token.id)
        row.position_id = position.id if position is not None else None
        row.score = Decimal(scored["score"]) if scored.get("score") else None
        row.confidence = Decimal(scored["confidence"]) if scored.get("confidence") else None
        row.classification = str(classified["classification"])
        row.action = str(held["action"])
        row.direction = frames.get("direction")
        row.regime = regime
        row.evidence = {
            "timeframes": frames,
            "pressure": pressure,
            "selling_pressure": sells,
            "whale": whale,
            "capacity": capacity,
            "structure": struct,
            "score": scored,
            "liquidity": health,
            "freshness": {
                "bars": bar_freshness,
                "trades": trade_freshness,
                "quote": quote_freshness,
            },
            "holding": held,
            "trail_pct": str(tightened) if tightened is not None else None,
            "net_return": str(net_return) if net_return is not None else None,
            "copy_divergence": divergence,
            "reentry": reentry,
            "opportunity_status": ranking.status if ranking is not None else None,
            "capital_efficiency_liquidity_cap_pct": str(LIQUIDITY_CAP_PCT),
            "hold_not_from_rising_mark_alone": True,
            "authorizes_trade": False,
            "fabricated": False,
            "invalidation_conditions": classified.get("invalidation_conditions"),
        }
        row.observed_at = now
        if existing is None:
            self.session.add(row)
        if position is not None or previous_action != row.action:
            self.session.add(
                MomentumDecisionEvent(
                    token_id=token.id,
                    position_id=row.position_id,
                    action=row.action,
                    classification=row.classification,
                    confidence=row.confidence,
                    evidence={
                        "score": scored,
                        "holding": held,
                        "freshness": row.evidence["freshness"],
                        "copy_divergence": divergence,
                    },
                    observed_at=now,
                )
            )
        if profit_state is not None and tightened is not None:
            profit_state.trail_pct = tightened
        return row

    async def _whale(
        self,
        token: Token,
        trades: list[PumpfunTrade],
        pressure: dict[str, Any],
    ) -> dict[str, Any]:
        accum = (
            await self.session.scalars(
                select(WhaleEvent).where(
                    WhaleEvent.token_id == token.id, WhaleEvent.event_type == "accumulation"
                )
            )
        ).all()
        dist = (
            await self.session.scalars(
                select(WhaleEvent).where(
                    WhaleEvent.token_id == token.id,
                    WhaleEvent.event_type.in_(("distribution", "distribution_exit")),
                )
            )
        ).all()
        addresses = [row.wallet for row in trades if row.wallet]
        cluster_linked = False
        if addresses:
            wallets = (
                await self.session.scalars(select(Wallet).where(Wallet.address.in_(addresses)))
            ).all()
            wallet_ids = [row.id for row in wallets]
            if wallet_ids:
                member = await self.session.scalar(
                    select(WalletClusterMember).where(WalletClusterMember.wallet_id.in_(wallet_ids))
                )
                cluster_linked = member is not None
        holder = await self.session.scalar(
            select(TokenHolderSnapshot)
            .where(
                TokenHolderSnapshot.token_id == token.id,
                TokenHolderSnapshot.is_infrastructure.is_(False),
            )
            .order_by(TokenHolderSnapshot.share.desc())
            .limit(1)
        )
        buys_by_wallet: dict[str, int] = {}
        sells_by_wallet: dict[str, int] = {}
        for trade in trades:
            if not trade.wallet:
                continue
            if trade.side == "buy":
                buys_by_wallet[trade.wallet] = buys_by_wallet.get(trade.wallet, 0) + 1
            elif trade.side == "sell":
                sells_by_wallet[trade.wallet] = sells_by_wallet.get(trade.wallet, 0) + 1
        return whale_flow(
            accumulation_events=len(accum),
            distribution_events=len(dist),
            cluster_linked=cluster_linked,
            creator_selling=any(row.creator_trade and row.side == "sell" for row in trades),
            independent_buyers=pressure.get("unique_buyers"),
            concentrated_share=(
                Decimal(holder.share) if holder is not None and holder.share else None
            ),
            repeated_purchases=sum(1 for count in buys_by_wallet.values() if count > 1),
            repeated_sales=sum(1 for count in sells_by_wallet.values() if count > 1),
        )

    async def _reserve_change(self, token: Token) -> Decimal | None:
        pump = await self.session.scalar(
            select(PumpfunToken).where(PumpfunToken.mint == token.address)
        )
        if pump is None or not pump.bonding_curve:
            return None
        curve = await self.session.scalar(
            select(PumpfunBondingCurve).where(
                PumpfunBondingCurve.bonding_curve == pump.bonding_curve
            )
        )
        if curve is None or curve.real_sol_reserves is None:
            return None
        previous = curve.virtual_sol_reserves
        if previous is None or previous <= 0:
            return None
        change = (Decimal(curve.real_sol_reserves) - Decimal(previous)) / Decimal(previous)
        return change.quantize(Decimal("0.000001"))

    async def _wallet_quality(self, trades: list[PumpfunTrade]) -> Decimal | None:
        addresses = [row.wallet for row in trades if row.wallet and row.side == "buy"]
        if not addresses:
            return None
        wallets = (
            await self.session.scalars(select(Wallet).where(Wallet.address.in_(addresses)))
        ).all()
        if not wallets:
            return None
        scores = (
            await self.session.scalars(
                select(WalletReliabilityScore).where(
                    WalletReliabilityScore.wallet_id.in_([row.id for row in wallets])
                )
            )
        ).all()
        values = [Decimal(row.score) for row in scores if row.score is not None]
        if not values:
            return None
        return (sum(values, Decimal("0")) / Decimal(len(values))).quantize(Decimal("0.0001"))

    async def _review_outcomes(self) -> int:
        rows = (await self.session.scalars(select(MomentumContinuationAssessment).limit(40))).all()
        written = 0
        calibration_rows: list[dict[str, Any]] = []
        for row in rows:
            later = await self.session.scalar(
                select(TokenPerformance)
                .where(
                    TokenPerformance.token_id == row.token_id,
                    TokenPerformance.price_usd.is_not(None),
                    TokenPerformance.observed_at > row.observed_at,
                )
                .order_by(TokenPerformance.observed_at.asc())
                .limit(1)
            )
            later_return = None
            if later is not None and later.price_usd is not None:
                earlier = await self.session.scalar(
                    select(TokenPerformance)
                    .where(
                        TokenPerformance.token_id == row.token_id,
                        TokenPerformance.price_usd.is_not(None),
                        TokenPerformance.observed_at <= row.observed_at,
                    )
                    .order_by(TokenPerformance.observed_at.desc())
                    .limit(1)
                )
                if earlier is not None and earlier.price_usd and Decimal(earlier.price_usd) > 0:
                    later_return = (
                        Decimal(later.price_usd) - Decimal(earlier.price_usd)
                    ) / Decimal(earlier.price_usd)
            existing = await self.session.scalar(
                select(MomentumOutcomeReview)
                .where(
                    MomentumOutcomeReview.token_id == row.token_id,
                    MomentumOutcomeReview.observed_at >= row.observed_at,
                )
                .limit(1)
            )
            if existing is not None or later_return is None:
                continue
            review = outcome_review(
                decision=row.action,
                later_return=later_return,
                mfe=later_return if later_return > 0 else None,
                mae=later_return if later_return < 0 else None,
            )
            review["shadow"] = shadow_compare(
                continuation_decision=row.action,
                baseline_decision="FULL_EXIT",
                later_return=later_return,
            )
            review["later_return"] = str(later_return)
            self.session.add(
                MomentumOutcomeReview(
                    token_id=row.token_id,
                    decision=row.action,
                    evidence=review,
                    observed_at=utcnow(),
                )
            )
            calibration_rows.append({"decision": row.action, "later_return": str(later_return)})
            written += 1
        _ = calibrate_from_reviews(calibration_rows)
        return written

    async def snapshot(self) -> dict[str, Any]:
        config = await self._config()
        rows = (
            await self.session.scalars(
                select(MomentumContinuationAssessment).order_by(
                    MomentumContinuationAssessment.observed_at.desc()
                )
            )
        ).all()
        reviews = (
            await self.session.scalars(
                select(MomentumOutcomeReview)
                .order_by(MomentumOutcomeReview.observed_at.desc())
                .limit(40)
            )
        ).all()
        decisions = (
            await self.session.scalars(
                select(MomentumDecisionEvent)
                .order_by(MomentumDecisionEvent.observed_at.desc())
                .limit(60)
            )
        ).all()
        payload = []
        regimes: list[str] = []
        for row in rows:
            token = await self.session.get(Token, row.token_id)
            if row.regime:
                regimes.append(row.regime)
            payload.append(
                {
                    "token_id": str(row.token_id),
                    "address": token.address if token is not None else None,
                    "position_id": str(row.position_id) if row.position_id else None,
                    "score": str(row.score) if row.score is not None else None,
                    "confidence": str(row.confidence) if row.confidence is not None else None,
                    "classification": row.classification,
                    "action": row.action,
                    "direction": row.direction,
                    "regime": row.regime,
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
            )
        mse = await self.session.scalar(
            select(MarketRegimeSnapshot).order_by(MarketRegimeSnapshot.observed_at.desc()).limit(1)
        )
        calibration = calibrate_from_reviews(
            [
                {
                    "decision": row.decision,
                    "later_return": (row.evidence or {}).get("later_return"),
                }
                for row in reviews
            ]
        )
        return {
            "config": {
                "max_data_age_seconds": config.max_data_age_seconds,
                "max_monitor_seconds": config.max_monitor_seconds,
                "strategy_expiry_seconds": config.strategy_expiry_seconds,
                "weights_statistically_proven": False,
            },
            "assessments": payload,
            "decisions": [
                {
                    "token_id": str(row.token_id),
                    "position_id": str(row.position_id) if row.position_id else None,
                    "action": row.action,
                    "classification": row.classification,
                    "confidence": str(row.confidence) if row.confidence is not None else None,
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in decisions
            ],
            "reviews": [
                {
                    "token_id": str(row.token_id),
                    "decision": row.decision,
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in reviews
            ],
            "market_regime": market_regime(regimes, mse.regime if mse is not None else None),
            "calibration": calibration,
            "live_execution": False,
            "authorizes_trade": False,
            "note": (
                "Momentum classifications use persisted bars, Pump.fun trades, whale events, and "
                "executable quotes. Unsupported intervals stay unavailable. Scores are not "
                "statistically proven trading edges. Re-entry still requires independent RME "
                "authorization."
            ),
        }


def _signed_factor(value: object) -> Decimal | None:
    if value is None:
        return None
    parsed = Decimal(str(value))
    if parsed > 0:
        return Decimal("0.7")
    if parsed < 0:
        return Decimal("0.3")
    return Decimal("0.5")


def _regime_factor(regime: str) -> Decimal:
    mapping = {
        "strong_bullish_momentum": Decimal("0.7"),
        "early_launch_expansion": Decimal("0.6"),
        "high_volatility_expansion": Decimal("0.5"),
        "consolidation": Decimal("0.4"),
        "declining_activity": Decimal("0.3"),
        "distribution": Decimal("0.2"),
        "liquidity_deterioration": Decimal("0.1"),
        "inactive_market": Decimal("0.1"),
    }
    return mapping.get(regime, Decimal("0.4"))
