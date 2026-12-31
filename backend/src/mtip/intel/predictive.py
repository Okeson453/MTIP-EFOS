"""Phase 4 predictive intelligence with walk-forward, fail-closed validation."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.core.time import utcnow
from mtip.db.models.intel import (
    ModelValidationRun,
    MomentumForecast,
    TokenLifecycleAssessment,
    WalletReliabilityScore,
    WhaleEvent,
)
from mtip.db.models.market import Token, TokenLaunch, TokenPerformance
from mtip.db.models.mse import MarketRegimeSnapshot
from mtip.db.models.wallets import Wallet, WalletPerformance
from mtip.mse.indicators import compute_indicators
from mtip.mse.types import MIN_BARS, MIN_OOS_SAMPLE, OOS_FRACTION

LIFECYCLE_STAGES = ("launch", "accumulation", "expansion", "distribution", "decline", "unknown")


def _dec(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except Exception:  # noqa: BLE001
        return None


def walk_forward_direction(prices: list[Decimal]) -> dict[str, Any]:
    """Predict next-bar direction from past returns only. Labels stay out of features."""
    if len(prices) < MIN_BARS + 2:
        return {
            "validated": False,
            "influence_live": False,
            "reason": "insufficient_bars",
            "oos_hit_rate": None,
            "baseline_hit_rate": None,
            "sample_size": 0,
            "oos_hits": 0,
            "baseline_hits": 0,
        }
    returns = [
        (current - previous) / previous
        for previous, current in zip(prices, prices[1:], strict=False)
        if previous > 0
    ]
    if len(returns) < MIN_BARS + 1:
        return {
            "validated": False,
            "influence_live": False,
            "reason": "insufficient_returns",
            "oos_hit_rate": None,
            "baseline_hit_rate": None,
            "sample_size": 0,
            "oos_hits": 0,
            "baseline_hits": 0,
        }
    split = max(int(len(returns) * (1 - float(OOS_FRACTION))), MIN_BARS)
    if split >= len(returns) - 1:
        split = len(returns) - 2
    hits = 0
    baseline_hits = 0
    total = 0
    for index in range(split, len(returns) - 1):
        # Features use only returns up to index. The next return is the label.
        window = returns[max(0, index - 2) : index + 1]
        predicted_up = sum(1 for item in window if item > 0) >= 2
        actual_up = returns[index + 1] > 0
        baseline_up = returns[index] > 0
        hits += int(predicted_up == actual_up)
        baseline_hits += int(baseline_up == actual_up)
        total += 1
    if total < MIN_OOS_SAMPLE:
        return {
            "validated": False,
            "influence_live": False,
            "reason": "insufficient_oos_sample",
            "oos_hit_rate": None,
            "baseline_hit_rate": None,
            "sample_size": total,
            "oos_hits": 0,
            "baseline_hits": 0,
        }
    oos = (Decimal(hits) / Decimal(total)).quantize(Decimal("0.0001"))
    baseline = (Decimal(baseline_hits) / Decimal(total)).quantize(Decimal("0.0001"))
    validated = oos > baseline
    return {
        "validated": validated,
        "influence_live": False,
        "reason": "oos_beats_baseline" if validated else "oos_does_not_beat_baseline",
        "oos_hit_rate": oos,
        "baseline_hit_rate": baseline,
        "sample_size": total,
        "oos_hits": hits,
        "baseline_hits": baseline_hits,
        "direction": "up" if sum(1 for item in returns[-3:] if item > 0) >= 2 else "down",
        "probability": None,
        "calibrated": False,
        "validation_accuracy": oos,
    }


def classify_lifecycle(
    *,
    age_seconds: int | None,
    bars: list[dict[str, Any]],
    whale_events: list[str],
) -> dict[str, Any]:
    indicators = compute_indicators(bars)
    if age_seconds is not None and age_seconds <= 6 * 3600:
        return {"stage": "launch", "confidence": Decimal("0.7000"), "indicators": indicators}
    if not indicators.get("sufficient"):
        return {"stage": "unknown", "confidence": None, "indicators": indicators}
    if "distribution" in whale_events or "distribution_exit" in whale_events:
        return {"stage": "distribution", "confidence": Decimal("0.6500"), "indicators": indicators}
    if indicators.get("distribution") or indicators.get("market_structure") == "lower_lows":
        return {"stage": "decline", "confidence": Decimal("0.6000"), "indicators": indicators}
    if indicators.get("momentum_breakout") and indicators.get("volume_expansion"):
        return {"stage": "expansion", "confidence": Decimal("0.6500"), "indicators": indicators}
    if indicators.get("accumulation") or "accumulation" in whale_events:
        return {"stage": "accumulation", "confidence": Decimal("0.6000"), "indicators": indicators}
    return {"stage": "unknown", "confidence": Decimal("0.4000"), "indicators": indicators}


def wallet_reliability(
    *,
    complete: bool,
    win_rate_90d: Decimal | None,
    win_rate_30d: Decimal | None,
    consistency: Decimal | None,
    sharpe: Decimal | None,
    early_entry: Decimal | None,
    exit_efficiency: Decimal | None,
    profitable: bool,
) -> dict[str, Any]:
    if not complete or win_rate_90d is None:
        return {
            "score": None,
            "deterioration": False,
            "reason": "incomplete_history",
        }
    score = win_rate_90d
    if consistency is not None:
        score = (score + consistency) / Decimal("2")
    if sharpe is not None and sharpe > 0:
        score = min(score + Decimal("0.05"), Decimal("1"))
    if early_entry is not None:
        score = (score + early_entry) / Decimal("2")
    if exit_efficiency is not None and exit_efficiency > 0:
        capture = min(exit_efficiency / Decimal("2"), Decimal("1"))
        score = (score + capture) / Decimal("2")
    if not profitable:
        score = min(score, Decimal("0.4900"))
    deterioration = bool(
        win_rate_30d is not None
        and win_rate_90d is not None
        and win_rate_30d + Decimal("0.10") < win_rate_90d
    )
    if deterioration:
        score = max(score - Decimal("0.15"), Decimal("0"))
    return {
        "score": score.quantize(Decimal("0.0001")),
        "deterioration": deterioration,
        "reason": "realized_history",
    }


class PredictiveIntelligence:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def run_market_cycle(self, *, token_limit: int = 80) -> dict[str, Any]:
        now = utcnow()
        tokens = (
            await self.session.scalars(
                select(Token).order_by(Token.first_seen_at.desc()).limit(token_limit)
            )
        ).all()
        forecasts = 0
        lifecycles = 0
        validated_tokens = 0
        oos_hits = 0
        oos_total = 0
        baseline_hits = 0
        for token in tokens:
            bars = await self._bars(token.id)
            prices = [price for bar in bars if (price := _dec(bar.get("price_usd"))) is not None]
            validation = walk_forward_direction(prices)
            oos_hits += int(validation.get("oos_hits") or 0)
            baseline_hits += int(validation.get("baseline_hits") or 0)
            oos_total += int(validation.get("sample_size") or 0)
            existing = await self.session.scalar(
                select(MomentumForecast).where(MomentumForecast.token_id == token.id)
            )
            row = existing or MomentumForecast(token_id=token.id)
            row.direction = str(validation.get("direction") or "unknown")
            row.probability = validation.get("probability")
            row.calibrated = bool(validation.get("calibrated"))
            row.validated = bool(validation.get("validated"))
            row.influence_live = False
            row.evidence = {
                "reason": validation.get("reason"),
                "oos_hit_rate": (
                    str(validation["oos_hit_rate"]) if validation.get("oos_hit_rate") else None
                ),
                "baseline_hit_rate": (
                    str(validation["baseline_hit_rate"])
                    if validation.get("baseline_hit_rate")
                    else None
                ),
                "sample_size": validation.get("sample_size"),
                "validation_accuracy": (
                    str(validation["validation_accuracy"])
                    if validation.get("validation_accuracy") is not None
                    else None
                ),
                "calibrated": False,
                "probability_kind": "unavailable",
                "lookahead_used_as_feature": False,
                "influence_live": False,
            }
            row.observed_at = now
            if existing is None:
                self.session.add(row)
            forecasts += 1
            if row.validated:
                validated_tokens += 1
            launch = await self.session.scalar(
                select(TokenLaunch).where(TokenLaunch.token_id == token.id)
            )
            stamp = None
            if launch is not None:
                stamp = launch.launched_at or launch.created_at
            stamp = stamp or token.first_seen_at
            age = int((now - stamp).total_seconds()) if isinstance(stamp, datetime) else None
            whale_rows = (
                await self.session.scalars(
                    select(WhaleEvent)
                    .where(WhaleEvent.token_id == token.id)
                    .order_by(WhaleEvent.observed_at.desc())
                    .limit(10)
                )
            ).all()
            life = classify_lifecycle(
                age_seconds=age,
                bars=bars,
                whale_events=[item.event_type for item in whale_rows],
            )
            life_row = await self.session.scalar(
                select(TokenLifecycleAssessment).where(
                    TokenLifecycleAssessment.token_id == token.id
                )
            )
            assessment = life_row or TokenLifecycleAssessment(token_id=token.id)
            assessment.stage = str(life["stage"])
            assessment.confidence = life.get("confidence")
            assessment.evidence = {
                "age_seconds": age,
                "whale_events": [item.event_type for item in whale_rows],
                "sufficient_bars": bool(life["indicators"].get("sufficient")),
                "fabricated": False,
            }
            assessment.observed_at = now
            if life_row is None:
                self.session.add(assessment)
            lifecycles += 1
        model_validated = False
        oos_rate = None
        baseline_rate = None
        if oos_total >= MIN_OOS_SAMPLE:
            oos_rate = (Decimal(oos_hits) / Decimal(oos_total)).quantize(Decimal("0.0001"))
            baseline_rate = (Decimal(baseline_hits) / Decimal(oos_total)).quantize(
                Decimal("0.0001")
            )
            model_validated = oos_rate > baseline_rate
        previous = await self.session.scalar(
            select(ModelValidationRun)
            .where(ModelValidationRun.model_name == "early_momentum")
            .order_by(ModelValidationRun.observed_at.desc())
            .limit(1)
        )
        drift = None
        if (
            previous is not None
            and previous.oos_hit_rate is not None
            and oos_rate is not None
            and previous.oos_hit_rate - oos_rate >= Decimal("0.10")
        ):
            drift = True
        elif previous is not None and previous.oos_hit_rate is not None and oos_rate is not None:
            drift = False
        self.session.add(
            ModelValidationRun(
                model_name="early_momentum",
                sample_size=oos_total,
                oos_hit_rate=oos_rate,
                baseline_hit_rate=baseline_rate,
                validated=model_validated and drift is not True,
                evidence={
                    "baseline": "persistence_of_last_return_direction",
                    "split": "time_ordered_walk_forward",
                    "lookahead_bias": False,
                    "influence_live": False,
                    "calibrated": False,
                    "probability_kind": "unavailable",
                    "drift_detected": drift,
                    "previous_oos_hit_rate": (
                        str(previous.oos_hit_rate)
                        if previous is not None and previous.oos_hit_rate is not None
                        else None
                    ),
                },
                observed_at=now,
            )
        )
        await self.session.flush()
        return {
            "forecasts": forecasts,
            "lifecycles": lifecycles,
            "validated_tokens": validated_tokens,
            "model_validated": model_validated,
            "influence_live": False,
        }

    async def run_wallet_cycle(self) -> dict[str, Any]:
        now = utcnow()
        regime_row = await self.session.scalar(
            select(MarketRegimeSnapshot).order_by(MarketRegimeSnapshot.observed_at.desc()).limit(1)
        )
        regime = regime_row.regime if regime_row is not None else None
        wallets = (await self.session.scalars(select(Wallet).limit(300))).all()
        written = 0
        deteriorating = 0
        for wallet in wallets:
            perf_90 = await self._perf(wallet.id, "90d")
            perf_30 = await self._perf(wallet.id, "30d")
            result = wallet_reliability(
                complete=bool(wallet.data_complete)
                and bool(perf_90.data_complete if perf_90 else False),
                win_rate_90d=perf_90.win_rate if perf_90 is not None else None,
                win_rate_30d=perf_30.win_rate if perf_30 is not None else None,
                consistency=perf_90.consistency_score if perf_90 is not None else None,
                sharpe=perf_90.sharpe_ratio if perf_90 is not None else None,
                early_entry=perf_90.early_entry_accuracy if perf_90 is not None else None,
                exit_efficiency=perf_90.exit_efficiency if perf_90 is not None else None,
                profitable=bool(perf_90.profitable) if perf_90 is not None else False,
            )
            existing = await self.session.scalar(
                select(WalletReliabilityScore).where(WalletReliabilityScore.wallet_id == wallet.id)
            )
            row = existing or WalletReliabilityScore(wallet_id=wallet.id)
            row.score = result["score"]
            row.deterioration = bool(result["deterioration"])
            row.regime = regime
            row.evidence = {
                "reason": result["reason"],
                "win_rate_90d": str(perf_90.win_rate) if perf_90 and perf_90.win_rate else None,
                "win_rate_30d": str(perf_30.win_rate) if perf_30 and perf_30.win_rate else None,
                "regime_conditioned": False,
                "regime_recorded": regime,
                "regime_note": (
                    "The latest market regime is recorded for context. "
                    "The reliability score is not conditioned on regime without "
                    "per-regime reconstructed trades."
                ),
                "fabricated": False,
            }
            row.observed_at = now
            if existing is None:
                self.session.add(row)
            written += 1
            if row.deterioration:
                deteriorating += 1
        await self.session.flush()
        return {"wallets": written, "deteriorating": deteriorating, "regime": regime}

    async def snapshot(self) -> dict[str, Any]:
        forecasts = (await self.session.scalars(select(MomentumForecast).limit(50))).all()
        lifecycles = (await self.session.scalars(select(TokenLifecycleAssessment).limit(50))).all()
        wallets = (await self.session.scalars(select(WalletReliabilityScore).limit(50))).all()
        validation = await self.session.scalar(
            select(ModelValidationRun)
            .where(ModelValidationRun.model_name == "early_momentum")
            .order_by(ModelValidationRun.observed_at.desc())
            .limit(1)
        )
        return {
            "forecasts": [
                {
                    "token_id": str(row.token_id),
                    "direction": row.direction,
                    "probability": str(row.probability) if row.probability is not None else None,
                    "validated": row.validated,
                    "influence_live": False,
                    "evidence": row.evidence,
                }
                for row in forecasts
            ],
            "lifecycles": [
                {
                    "token_id": str(row.token_id),
                    "stage": row.stage,
                    "confidence": str(row.confidence) if row.confidence is not None else None,
                }
                for row in lifecycles
            ],
            "wallets": [
                {
                    "wallet_id": str(row.wallet_id),
                    "score": str(row.score) if row.score is not None else None,
                    "deterioration": row.deterioration,
                    "regime": row.regime,
                }
                for row in wallets
            ],
            "validation": None
            if validation is None
            else {
                "model_name": validation.model_name,
                "sample_size": validation.sample_size,
                "oos_hit_rate": (
                    str(validation.oos_hit_rate) if validation.oos_hit_rate is not None else None
                ),
                "baseline_hit_rate": (
                    str(validation.baseline_hit_rate)
                    if validation.baseline_hit_rate is not None
                    else None
                ),
                "validated": validation.validated,
                "influence_live": False,
                "evidence": validation.evidence,
            },
            "note": (
                "Predictive outputs stay research-only until out-of-sample performance beats "
                "the documented persistence baseline. "
                "Unvalidated models never influence live trading."
            ),
        }

    async def _bars(self, token_id: UUID) -> list[dict[str, Any]]:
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

    async def _perf(self, wallet_id: UUID, window: str) -> WalletPerformance | None:
        return await self.session.scalar(
            select(WalletPerformance)
            .where(WalletPerformance.wallet_id == wallet_id, WalletPerformance.window == window)
            .order_by(WalletPerformance.as_of.desc())
            .limit(1)
        )
