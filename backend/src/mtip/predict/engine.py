"""Persist predictive momentum, lifecycle, alerts, and later outcomes."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.intel import (
    AdversarialAssessment,
    ModelValidationRun,
    TokenHolderSnapshot,
    WhaleEvent,
)
from mtip.db.models.market import Token, TokenLaunch, TokenPerformance
from mtip.db.models.mcie import TokenIntelligenceReport
from mtip.db.models.momentum import MomentumContinuationAssessment
from mtip.db.models.predict import (
    LifecyclePrediction,
    LifecyclePredictionTransition,
    MomentumAlert,
    MomentumIntelligenceScore,
    PredictionOutcome,
    PredictiveSignal,
)
from mtip.db.models.profit import ExecutableSellQuote
from mtip.db.models.pumpfun import PumpfunTrade
from mtip.db.models.trading import Position
from mtip.db.models.wallets import Wallet, WalletPerformance
from mtip.predict.engines import (
    LIFECYCLE_VERSION,
    MODEL_VERSION,
    buying_pressure,
    classify_lifecycle_stage,
    evaluate_prediction,
    exit_capacity,
    holder_growth,
    intelligence_score,
    leakage_safe_split,
    liquidity_health,
    mae_payloads,
    momentum_divergence,
    multi_timeframe,
    observed_volatility,
    position_recommendation,
    predict_transition,
    selling_pressure,
    structure,
    structured_predictions,
    validate_freshness,
    validation_report,
    volatility_state,
    volume_acceleration,
    volume_to_liquidity,
    whale_flow,
)


class PredictiveEngine:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    async def run_cycle(self) -> dict[str, Any]:
        tokens = (
            await self.session.scalars(select(Token).order_by(Token.first_seen_at.desc()).limit(40))
        ).all()
        written = 0
        prices_for_validation: list[Decimal] = []
        for token in tokens:
            prices = await self._assess(token)
            prices_for_validation.extend(prices)
            written += 1
        outcomes = await self._evaluate_outcomes()
        report = validation_report(prices_for_validation, outcomes)
        self.session.add(
            ModelValidationRun(
                model_name=MODEL_VERSION,
                sample_size=int(report["sample_size"]),
                oos_hit_rate=Decimal(report["hit_rate"]) if report.get("hit_rate") else None,
                baseline_hit_rate=(
                    report["walk_forward"].get("baseline_hit_rate")
                    if isinstance(report["walk_forward"].get("baseline_hit_rate"), Decimal)
                    else None
                ),
                validated=bool(report["validated"]),
                evidence=report,
                observed_at=utcnow(),
            )
        )
        await self.session.flush()
        return {
            "assessed": written,
            "outcomes": len(outcomes),
            "validated": report["validated"],
            "influence_live": False,
            "authorizes_trade": False,
        }

    async def _assess(self, token: Token) -> list[Decimal]:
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
        leakage = leakage_safe_split(timestamps, now)
        frames = multi_timeframe(timestamps=timestamps, prices=prices, volumes=volumes)
        latest = aligned[-1] if aligned else None
        previous = aligned[-2] if len(aligned) >= 2 else None
        freshness = validate_freshness(
            observed_at=latest.observed_at if latest is not None else None,
            now=now,
            max_age_seconds=self.settings.predict_max_data_age_seconds,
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
        health = liquidity_health(
            liquidity_usd=liquidity,
            previous_liquidity_usd=previous_liquidity,
            reserve_change=None,
            quote_fresh=True,
        )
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
        quote_fresh = False
        if quote is not None:
            quote_age = validate_freshness(
                observed_at=quote.observed_at,
                now=now,
                max_age_seconds=self.settings.max_quote_age_seconds,
            )
            quote_fresh = (not quote.stale) and bool(quote_age["fresh"])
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
        )
        whale_rows = (
            await self.session.scalars(select(WhaleEvent).where(WhaleEvent.token_id == token.id))
        ).all()
        whale = whale_flow(
            accumulation_events=sum(1 for row in whale_rows if row.event_type == "accumulation"),
            distribution_events=sum(
                1 for row in whale_rows if row.event_type in {"distribution", "distribution_exit"}
            ),
            cluster_linked=False,
            creator_selling=any(row.creator_trade and row.side == "sell" for row in trades),
            independent_buyers=pressure.get("unique_buyers"),
        )
        holders = await self._holder_stats(token)
        smart_money = await self._smart_money_participation(trades)
        vol_now = observed_volatility(prices)
        vol_prev = observed_volatility(prices[:-1]) if len(prices) > 3 else None
        mcap_change = None
        if (
            latest is not None
            and previous is not None
            and latest.market_cap_usd is not None
            and previous.market_cap_usd is not None
            and previous.market_cap_usd > 0
        ):
            mcap_change = (
                (Decimal(latest.market_cap_usd) - Decimal(previous.market_cap_usd))
                / Decimal(previous.market_cap_usd)
            ).quantize(Decimal("0.000001"))
        vol_liq = volume_to_liquidity(
            Decimal(latest.volume_60m_usd)
            if latest is not None and latest.volume_60m_usd is not None
            else None,
            liquidity,
        )
        accel = volume_acceleration(volumes)
        divergence = momentum_divergence(
            price_direction=frames.get("direction"),
            volume_acceleration_value=accel,
            buy_imbalance=_dec_or_none(pressure.get("imbalance")),
        )
        struct = structure(prices)
        continuation = await self.session.scalar(
            select(MomentumContinuationAssessment).where(
                MomentumContinuationAssessment.token_id == token.id
            )
        )
        positive: list[str] = []
        negative: list[str] = []
        if frames.get("direction") == "up":
            positive.append("price_direction_up")
        if frames.get("direction") == "down":
            negative.append("price_direction_down")
        if pressure.get("organic") is True and (pressure.get("buy_count") or 0) > (
            pressure.get("sell_count") or 0
        ):
            positive.append("organic_buying_pressure")
        if sells.get("sell_dominant"):
            negative.append("selling_pressure")
        if health["status"] == "healthy":
            positive.append("liquidity_healthy")
        if health["status"] in {"deteriorating", "failed"}:
            negative.append("liquidity_deterioration")
        if whale.get("independent_accumulation"):
            positive.append("independent_whale_accumulation")
        if whale.get("distribution_events"):
            negative.append("whale_distribution")
        if divergence.get("divergence") == "bearish":
            negative.append("bearish_momentum_divergence")
        factors = {
            "price_acceleration": Decimal("0.7")
            if frames.get("direction") == "up"
            else None
            if not frames.get("direction")
            else Decimal("0.3"),
            "volume_acceleration": Decimal("0.7")
            if accel is not None and accel > 0
            else None
            if accel is None
            else Decimal("0.3"),
            "imbalance": (
                (Decimal(str(pressure["imbalance"])) + Decimal("1")) / Decimal("2")
                if pressure.get("imbalance") is not None
                else None
            ),
            "structure": Decimal("0.8")
            if struct.get("higher_high")
            else None
            if struct.get("higher_high") is None
            else Decimal("0.4"),
            "liquidity": Decimal("0.8")
            if health["status"] == "healthy"
            else None
            if health["status"] == "unverified"
            else Decimal("0.2"),
            "whale": Decimal("0.7")
            if whale.get("independent_accumulation")
            else None
            if not whale.get("distribution_events")
            else Decimal("0.3"),
            "wallet_quality": smart_money,
            "lifecycle": Decimal("0.6") if continuation is not None else None,
            "adversarial": None,
            "regime": Decimal("0.5"),
        }
        adversarial = await self.session.scalar(
            select(AdversarialAssessment).where(AdversarialAssessment.token_id == token.id)
        )
        if adversarial is not None:
            factors["adversarial"] = Decimal("0") if adversarial.high_risk else Decimal("1")
            if adversarial.high_risk:
                negative.append("adversarial_high_risk")
        scored = intelligence_score(
            factors=factors,
            freshness={
                "price_acceleration": str(freshness["state"]),
                "liquidity": "fresh" if liquidity is not None else "unverified",
                "imbalance": "fresh" if trades else "unverified",
            },
            positive=positive,
            negative=negative,
        )
        scored["direction"] = frames.get("direction")
        scored["freshness"] = freshness
        scored["timeframes"] = frames
        scored["pressure"] = pressure
        scored["selling_pressure"] = sells
        scored["liquidity"] = health
        scored["whale"] = whale
        scored["holders"] = holders
        scored["smart_money_participation"] = str(smart_money) if smart_money is not None else None
        scored["volume_to_liquidity"] = str(vol_liq) if vol_liq is not None else None
        scored["market_cap_change"] = str(mcap_change) if mcap_change is not None else None
        scored["divergence"] = divergence
        scored["volatility"] = str(vol_now) if vol_now is not None else None
        scored["volatility_state"] = volatility_state(vol_now, vol_prev)
        scored["exit_capacity"] = capacity
        scored["structure"] = struct
        scored["leakage"] = leakage
        scored["fabricated"] = False
        launch = await self.session.scalar(
            select(TokenLaunch).where(TokenLaunch.token_id == token.id)
        )
        stamp = None
        if launch is not None:
            stamp = launch.launched_at or launch.created_at
        stamp = stamp or token.first_seen_at
        age = int((now - stamp).total_seconds()) if stamp is not None else None
        last_trade_age = None
        if trades and trades[0].block_time is not None:
            last_trade_age = max(int((now - trades[0].block_time).total_seconds()), 0)
        existing_life = await self.session.scalar(
            select(LifecyclePrediction).where(LifecyclePrediction.token_id == token.id)
        )
        classified = classify_lifecycle_stage(
            trade_count=len(trades) if trades else 0,
            bar_count=len(prices),
            age_seconds=age,
            last_trade_age_seconds=last_trade_age,
            holder_growth_value=_dec_or_none(holders.get("holder_growth")),
            liquidity_change=_dec_or_none(health.get("liquidity_change")),
            volume_acceleration_value=accel,
            price_acceleration=_dec_or_none(frames.get("acceleration")),
            sell_dominant=bool(sells.get("sell_dominant")),
            whale_distribution=bool(whale.get("distribution_events")),
            exit_capacity_available=(
                None if position is None else capacity.get("sellable_quantity") not in {None, "0"}
            ),
            activity_slowing=accel is not None and accel < 0,
        )
        previous_stage = existing_life.stage if existing_life is not None else None
        stage_started = (
            existing_life.stage_started_at
            if existing_life is not None and existing_life.stage == classified["stage"]
            else now
        )
        time_in_stage = max(int((now - stage_started).total_seconds()), 0)
        transition = predict_transition(
            current_stage=str(classified["stage"]),
            previous_stage=previous_stage,
            time_in_stage_seconds=time_in_stage,
            sell_dominant=bool(sells.get("sell_dominant")),
            liquidity_deteriorating=health["status"] in {"deteriorating", "failed"},
            accelerating=classified["stage"] == "ACCELERATION",
        )
        predictions = structured_predictions(
            score=_dec_or_none(scored.get("score")),
            confidence=_dec_or_none(scored.get("confidence")),
            direction=frames.get("direction"),
            sell_dominant=bool(sells.get("sell_dominant")),
            liquidity_status=str(health["status"]),
            divergence=divergence.get("divergence"),
            lifecycle_stage=str(classified["stage"]),
            missing_count=len(scored.get("missing") or []),
        )
        report = await self.session.scalar(
            select(TokenIntelligenceReport).where(TokenIntelligenceReport.token_id == token.id)
        )
        recommendation = position_recommendation(
            predictions=predictions,
            lifecycle_stage=str(classified["stage"]),
            liquidity_status=str(health["status"]),
            exit_executable=capacity.get("sellable_quantity") not in {None, "0"}
            or position is None,
            security_failed=report is not None and report.verdict == "reject",
            continuation_action=continuation.action if continuation is not None else None,
        )
        alerts = self._alerts(token.id, health, predictions, classified, freshness)
        mae = mae_payloads(
            lifecycle={**classified, **transition},
            score=scored,
            predictions=predictions,
            recommendation=recommendation,
            alerts=alerts,
        )
        await self._persist_score(token, scored, now)
        await self._persist_lifecycle(
            token, classified, transition, previous_stage, stage_started, now
        )
        self.session.add(
            PredictiveSignal(
                token_id=token.id,
                continuation_probability=_dec_or_none(
                    predictions.get("momentum_continuation_probability")
                ),
                exhaustion_probability=_dec_or_none(
                    predictions.get("momentum_exhaustion_probability")
                ),
                reversal_probability=_dec_or_none(predictions.get("reversal_probability")),
                confidence=_dec_or_none(predictions.get("confidence")),
                recommendation=str(recommendation["action"]),
                model_version=MODEL_VERSION,
                influence_live=False,
                evidence={
                    "predictions": predictions,
                    "recommendation": recommendation,
                    "mae": mae,
                    "lifecycle": classified,
                    "transition": transition,
                },
                observed_at=now,
            )
        )
        for alert in alerts:
            self.session.add(
                MomentumAlert(
                    token_id=token.id,
                    severity=str(alert["severity"]),
                    kind=str(alert["kind"]),
                    evidence=alert,
                    observed_at=now,
                )
            )
        return prices

    async def _holder_stats(self, token: Token) -> dict[str, Any]:
        latest_as_of = await self.session.scalar(
            select(func.max(TokenHolderSnapshot.as_of)).where(
                TokenHolderSnapshot.token_id == token.id
            )
        )
        if latest_as_of is None:
            return {
                "holder_count": None,
                "holder_growth": None,
                "top_share": None,
                "reason": "holder_snapshots_unavailable",
            }
        current = (
            await self.session.scalars(
                select(TokenHolderSnapshot).where(
                    TokenHolderSnapshot.token_id == token.id,
                    TokenHolderSnapshot.as_of == latest_as_of,
                    TokenHolderSnapshot.is_infrastructure.is_(False),
                )
            )
        ).all()
        previous_as_of = await self.session.scalar(
            select(func.max(TokenHolderSnapshot.as_of)).where(
                TokenHolderSnapshot.token_id == token.id,
                TokenHolderSnapshot.as_of < latest_as_of,
            )
        )
        previous_count = None
        if previous_as_of is not None:
            previous_count = await self.session.scalar(
                select(func.count())
                .select_from(TokenHolderSnapshot)
                .where(
                    TokenHolderSnapshot.token_id == token.id,
                    TokenHolderSnapshot.as_of == previous_as_of,
                    TokenHolderSnapshot.is_infrastructure.is_(False),
                )
            )
        top_share = None
        shares = [Decimal(row.share) for row in current if row.share is not None]
        if shares:
            top_share = max(shares)
        growth = holder_growth(len(current), int(previous_count) if previous_count else None)
        return {
            "holder_count": len(current),
            "holder_growth": str(growth) if growth is not None else None,
            "top_share": str(top_share) if top_share is not None else None,
            "reason": None,
        }

    async def _smart_money_participation(self, trades: list[PumpfunTrade]) -> Decimal | None:
        addresses = [row.wallet for row in trades if row.wallet and row.side == "buy"]
        if not addresses:
            return None
        wallets = (
            await self.session.scalars(select(Wallet).where(Wallet.address.in_(addresses)))
        ).all()
        if not wallets:
            return None
        profitable = 0
        scored = 0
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
            scored += 1
            if perf.profitable and perf.data_complete:
                profitable += 1
        if scored == 0:
            return None
        return (Decimal(profitable) / Decimal(scored)).quantize(Decimal("0.0001"))

    def _alerts(
        self,
        token_id: object,
        health: dict[str, Any],
        predictions: dict[str, Any],
        lifecycle: dict[str, Any],
        freshness: dict[str, Any],
    ) -> list[dict[str, Any]]:
        alerts: list[dict[str, Any]] = []
        if health.get("status") in {"deteriorating", "failed"}:
            alerts.append(
                {
                    "token_id": str(token_id),
                    "kind": "liquidity_deterioration",
                    "severity": "critical" if health.get("status") == "failed" else "warning",
                    "liquidity": health,
                }
            )
        if lifecycle.get("stage") in {"DISTRIBUTION", "DECLINE", "TERMINAL"}:
            alerts.append(
                {
                    "token_id": str(token_id),
                    "kind": "lifecycle_deterioration",
                    "severity": "warning",
                    "stage": lifecycle.get("stage"),
                }
            )
        if not freshness.get("fresh"):
            alerts.append(
                {
                    "token_id": str(token_id),
                    "kind": "stale_market_data",
                    "severity": "warning",
                    "freshness": freshness,
                }
            )
        reversal = _dec_or_none(predictions.get("reversal_probability"))
        if reversal is not None and reversal >= Decimal("0.65"):
            alerts.append(
                {
                    "token_id": str(token_id),
                    "kind": "reversal_risk",
                    "severity": "warning",
                    "predictions": predictions,
                }
            )
        return alerts

    async def _persist_score(self, token: Token, scored: dict[str, Any], now: datetime) -> None:
        existing = await self.session.scalar(
            select(MomentumIntelligenceScore).where(MomentumIntelligenceScore.token_id == token.id)
        )
        row = existing or MomentumIntelligenceScore(token_id=token.id, model_version=MODEL_VERSION)
        row.score = _dec_or_none(scored.get("score"))
        row.confidence = _dec_or_none(scored.get("confidence"))
        row.direction = scored.get("direction")
        row.model_version = MODEL_VERSION
        row.evidence = scored
        row.observed_at = now
        if existing is None:
            self.session.add(row)

    async def _persist_lifecycle(
        self,
        token: Token,
        classified: dict[str, Any],
        transition: dict[str, Any],
        previous_stage: str | None,
        stage_started: datetime,
        now: datetime,
    ) -> None:
        existing = await self.session.scalar(
            select(LifecyclePrediction).where(LifecyclePrediction.token_id == token.id)
        )
        row = existing or LifecyclePrediction(
            token_id=token.id,
            model_version=LIFECYCLE_VERSION,
            stage_started_at=stage_started,
        )
        if previous_stage and previous_stage != classified["stage"]:
            self.session.add(
                LifecyclePredictionTransition(
                    token_id=token.id,
                    from_stage=previous_stage,
                    to_stage=str(classified["stage"]),
                    evidence=transition,
                    observed_at=now,
                )
            )
        row.stage = str(classified["stage"])
        row.previous_stage = previous_stage
        row.transition_probability = _dec_or_none(transition.get("transition_probability"))
        row.expected_next_stage = transition.get("expected_next_stage")
        row.time_in_stage_seconds = transition.get("time_in_stage_seconds")
        row.confidence = _dec_or_none(classified.get("confidence"))
        row.model_version = LIFECYCLE_VERSION
        row.evidence = {"classification": classified, "transition": transition}
        row.stage_started_at = stage_started
        row.observed_at = now
        if existing is None:
            self.session.add(row)

    async def _evaluate_outcomes(self) -> list[dict[str, Any]]:
        signals = (
            await self.session.scalars(
                select(PredictiveSignal).order_by(PredictiveSignal.observed_at.desc()).limit(40)
            )
        ).all()
        evaluated: list[dict[str, Any]] = []
        for signal in signals:
            existing = await self.session.scalar(
                select(PredictionOutcome).where(PredictionOutcome.signal_id == signal.id).limit(1)
            )
            if existing is not None:
                continue
            later = await self.session.scalar(
                select(TokenPerformance)
                .where(
                    TokenPerformance.token_id == signal.token_id,
                    TokenPerformance.price_usd.is_not(None),
                    TokenPerformance.observed_at > signal.observed_at,
                )
                .order_by(TokenPerformance.observed_at.asc())
                .limit(1)
            )
            earlier = await self.session.scalar(
                select(TokenPerformance)
                .where(
                    TokenPerformance.token_id == signal.token_id,
                    TokenPerformance.price_usd.is_not(None),
                    TokenPerformance.observed_at <= signal.observed_at,
                )
                .order_by(TokenPerformance.observed_at.desc())
                .limit(1)
            )
            later_return = None
            if (
                later is not None
                and earlier is not None
                and later.price_usd is not None
                and earlier.price_usd is not None
                and Decimal(earlier.price_usd) > 0
            ):
                later_return = (Decimal(later.price_usd) - Decimal(earlier.price_usd)) / Decimal(
                    earlier.price_usd
                )
            predicted = signal.continuation_probability is not None and Decimal(
                signal.continuation_probability
            ) >= Decimal("0.55")
            result = evaluate_prediction(
                predicted_continuation=predicted, later_return=later_return
            )
            if later_return is None:
                continue
            self.session.add(
                PredictionOutcome(
                    token_id=signal.token_id,
                    signal_id=signal.id,
                    hit=result.get("hit"),
                    false_positive=result.get("false_positive"),
                    false_negative=result.get("false_negative"),
                    evidence=result,
                    observed_at=utcnow(),
                )
            )
            evaluated.append(result)
        return evaluated

    async def snapshot(self) -> dict[str, Any]:
        scores = (
            await self.session.scalars(
                select(MomentumIntelligenceScore).order_by(
                    MomentumIntelligenceScore.observed_at.desc()
                )
            )
        ).all()
        lifecycles = (
            await self.session.scalars(
                select(LifecyclePrediction).order_by(LifecyclePrediction.observed_at.desc())
            )
        ).all()
        signals = (
            await self.session.scalars(
                select(PredictiveSignal).order_by(PredictiveSignal.observed_at.desc()).limit(50)
            )
        ).all()
        alerts = (
            await self.session.scalars(
                select(MomentumAlert).order_by(MomentumAlert.observed_at.desc()).limit(50)
            )
        ).all()
        outcomes = (
            await self.session.scalars(
                select(PredictionOutcome).order_by(PredictionOutcome.observed_at.desc()).limit(50)
            )
        ).all()
        transitions = (
            await self.session.scalars(
                select(LifecyclePredictionTransition)
                .order_by(LifecyclePredictionTransition.observed_at.desc())
                .limit(50)
            )
        ).all()
        validation = await self.session.scalar(
            select(ModelValidationRun)
            .where(ModelValidationRun.model_name == MODEL_VERSION)
            .order_by(ModelValidationRun.observed_at.desc())
            .limit(1)
        )
        hits = sum(1 for row in outcomes if row.hit is True)
        return {
            "scores": [await self._score_payload(row) for row in scores],
            "lifecycles": [await self._life_payload(row) for row in lifecycles],
            "signals": [
                {
                    "id": str(row.id),
                    "token_id": str(row.token_id),
                    "continuation_probability": (
                        str(row.continuation_probability)
                        if row.continuation_probability is not None
                        else None
                    ),
                    "exhaustion_probability": (
                        str(row.exhaustion_probability)
                        if row.exhaustion_probability is not None
                        else None
                    ),
                    "reversal_probability": (
                        str(row.reversal_probability)
                        if row.reversal_probability is not None
                        else None
                    ),
                    "confidence": str(row.confidence) if row.confidence is not None else None,
                    "recommendation": row.recommendation,
                    "model_version": row.model_version,
                    "influence_live": False,
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in signals
            ],
            "alerts": [
                {
                    "token_id": str(row.token_id),
                    "severity": row.severity,
                    "kind": row.kind,
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in alerts
            ],
            "history": [
                {
                    "token_id": str(row.token_id),
                    "hit": row.hit,
                    "false_positive": row.false_positive,
                    "false_negative": row.false_negative,
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in outcomes
            ],
            "transitions": [
                {
                    "token_id": str(row.token_id),
                    "from_stage": row.from_stage,
                    "to_stage": row.to_stage,
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in transitions
            ],
            "performance": {
                "sample_size": len(outcomes),
                "hit_rate": (
                    str((Decimal(hits) / Decimal(len(outcomes))).quantize(Decimal("0.0001")))
                    if outcomes
                    else None
                ),
                "false_positives": sum(1 for row in outcomes if row.false_positive is True),
                "false_negatives": sum(1 for row in outcomes if row.false_negative is True),
                "validated": bool(validation.validated) if validation is not None else False,
                "influence_live": False,
                "model_version": MODEL_VERSION,
            },
            "validation": {
                "validated": bool(validation.validated) if validation is not None else False,
                "oos_hit_rate": (
                    str(validation.oos_hit_rate)
                    if validation is not None and validation.oos_hit_rate is not None
                    else None
                ),
                "sample_size": validation.sample_size if validation is not None else 0,
                "influence_live": False,
                "evidence": validation.evidence if validation is not None else {},
            }
            if validation is not None
            else None,
            "live_execution": False,
            "authorizes_trade": False,
            "note": (
                "Phase 6 predictions use persisted bars, trades, holders, whale events, and "
                "executable quotes. Scores are not guaranteed returns. Unvalidated models do "
                "not influence live trading."
            ),
        }

    async def token_momentum(self, address: str) -> dict[str, Any] | None:
        token = await self.session.scalar(select(Token).where(Token.address == address).limit(1))
        if token is None:
            return None
        row = await self.session.scalar(
            select(MomentumIntelligenceScore).where(MomentumIntelligenceScore.token_id == token.id)
        )
        if row is None:
            return {"address": address, "score": None, "reason": "momentum_unassessed"}
        return await self._score_payload(row)

    async def token_lifecycle(self, address: str) -> dict[str, Any] | None:
        token = await self.session.scalar(select(Token).where(Token.address == address).limit(1))
        if token is None:
            return None
        row = await self.session.scalar(
            select(LifecyclePrediction).where(LifecyclePrediction.token_id == token.id)
        )
        transitions = (
            await self.session.scalars(
                select(LifecyclePredictionTransition)
                .where(LifecyclePredictionTransition.token_id == token.id)
                .order_by(LifecyclePredictionTransition.observed_at.asc())
            )
        ).all()
        if row is None:
            return {"address": address, "stage": None, "reason": "lifecycle_unassessed"}
        payload = await self._life_payload(row)
        payload["timeline"] = [
            {
                "from_stage": item.from_stage,
                "to_stage": item.to_stage,
                "observed_at": item.observed_at.isoformat(),
                "evidence": item.evidence,
            }
            for item in transitions
        ]
        return payload

    async def _score_payload(self, row: MomentumIntelligenceScore) -> dict[str, Any]:
        token = await self.session.get(Token, row.token_id)
        return {
            "token_id": str(row.token_id),
            "address": token.address if token is not None else None,
            "score": str(row.score) if row.score is not None else None,
            "confidence": str(row.confidence) if row.confidence is not None else None,
            "direction": row.direction,
            "model_version": row.model_version,
            "evidence": row.evidence,
            "observed_at": row.observed_at.isoformat(),
        }

    async def _life_payload(self, row: LifecyclePrediction) -> dict[str, Any]:
        token = await self.session.get(Token, row.token_id)
        return {
            "token_id": str(row.token_id),
            "address": token.address if token is not None else None,
            "stage": row.stage,
            "previous_stage": row.previous_stage,
            "transition_probability": (
                str(row.transition_probability) if row.transition_probability is not None else None
            ),
            "expected_next_stage": row.expected_next_stage,
            "time_in_stage_seconds": row.time_in_stage_seconds,
            "confidence": str(row.confidence) if row.confidence is not None else None,
            "model_version": row.model_version,
            "evidence": row.evidence,
            "stage_started_at": row.stage_started_at.isoformat(),
            "observed_at": row.observed_at.isoformat(),
        }


def _dec_or_none(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except Exception:  # noqa: BLE001
        return None
