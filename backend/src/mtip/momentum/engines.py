"""Momentum continuation rules. Missing or coarse data never invents precision."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

REQUESTED_INTERVALS = (15, 30, 60, 180, 300, 900, 3600)
DEFAULT_WEIGHTS: dict[str, Decimal] = {
    "price_acceleration": Decimal("0.16"),
    "volume_acceleration": Decimal("0.12"),
    "imbalance": Decimal("0.14"),
    "structure": Decimal("0.12"),
    "liquidity": Decimal("0.14"),
    "whale": Decimal("0.08"),
    "wallet_quality": Decimal("0.08"),
    "lifecycle": Decimal("0.06"),
    "adversarial": Decimal("0.06"),
    "regime": Decimal("0.04"),
}
TWENTY_MINUTES = 20 * 60


def _dec(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def observed_resolution_seconds(timestamps: list[datetime]) -> int | None:
    if len(timestamps) < 2:
        return None
    gaps = [
        max(int((current - previous).total_seconds()), 0)
        for previous, current in zip(timestamps, timestamps[1:], strict=False)
    ]
    positive = [gap for gap in gaps if gap > 0]
    if not positive:
        return None
    return min(positive)


def timeframe_support(
    *,
    resolution_seconds: int | None,
    requested_seconds: int,
) -> dict[str, Any]:
    if resolution_seconds is None:
        return {
            "interval_seconds": requested_seconds,
            "supported": False,
            "reason": "data_resolution_unverified",
        }
    if requested_seconds < resolution_seconds:
        return {
            "interval_seconds": requested_seconds,
            "supported": False,
            "reason": "interval_finer_than_observed_resolution",
            "observed_resolution_seconds": resolution_seconds,
        }
    return {
        "interval_seconds": requested_seconds,
        "supported": True,
        "reason": None,
        "observed_resolution_seconds": resolution_seconds,
    }


def validate_freshness(
    *,
    observed_at: datetime | None,
    now: datetime,
    max_age_seconds: int,
) -> dict[str, Any]:
    if observed_at is None:
        return {"state": "unverified", "age_seconds": None, "fresh": False}
    age = max(int((now - observed_at).total_seconds()), 0)
    if age > max_age_seconds:
        return {"state": "stale", "age_seconds": age, "fresh": False}
    return {"state": "fresh", "age_seconds": age, "fresh": True}


def resample_interval(
    *,
    timestamps: list[datetime],
    prices: list[Decimal],
    volumes: list[Decimal],
    interval_seconds: int,
) -> dict[str, Any]:
    if (
        interval_seconds <= 0
        or len(timestamps) != len(prices)
        or (volumes and len(volumes) != len(prices))
        or not timestamps
    ):
        return {"prices": [], "volumes": [], "bars": 0, "reason": "series_unaligned"}
    start = timestamps[0]
    buckets: dict[int, tuple[Decimal, Decimal | None]] = {}
    for index, stamp in enumerate(timestamps):
        offset = max(int((stamp - start).total_seconds()), 0)
        bucket = offset // interval_seconds
        volume = volumes[index] if volumes else None
        buckets[bucket] = (prices[index], volume)
    ordered = [buckets[key] for key in sorted(buckets)]
    return {
        "prices": [row[0] for row in ordered],
        "volumes": [row[1] for row in ordered if row[1] is not None],
        "bars": len(ordered),
        "reason": None,
    }


def multi_timeframe(
    *,
    timestamps: list[datetime],
    prices: list[Decimal],
    volumes: list[Decimal],
) -> dict[str, Any]:
    resolution = observed_resolution_seconds(timestamps)
    frames = [
        timeframe_support(resolution_seconds=resolution, requested_seconds=interval)
        for interval in REQUESTED_INTERVALS
    ]
    aligned = len(timestamps) == len(prices)
    evaluations: list[dict[str, Any]] = []
    for frame in frames:
        evaluation = dict(frame)
        if frame["supported"] and aligned and prices:
            sampled = resample_interval(
                timestamps=timestamps,
                prices=prices,
                volumes=volumes if len(volumes) == len(prices) else [],
                interval_seconds=int(frame["interval_seconds"]),
            )
            sampled_prices = list(sampled["prices"])
            evaluation["bars"] = sampled["bars"]
            evaluation["structure"] = structure(sampled_prices)
            evaluation["direction"] = _direction(sampled_prices)
            evaluation["acceleration"] = (
                str(_acceleration(sampled_prices))
                if _acceleration(sampled_prices) is not None
                else None
            )
        else:
            evaluation["bars"] = None
            evaluation["structure"] = None
            evaluation["direction"] = None
            evaluation["acceleration"] = None
        evaluations.append(evaluation)
    supported = [row for row in frames if row["supported"]]
    direction = _direction(prices)
    acceleration = _acceleration(prices)
    volume_change = None
    if len(volumes) >= 2 and volumes[-2] > 0:
        volume_change = ((volumes[-1] - volumes[-2]) / volumes[-2]).quantize(Decimal("0.000001"))
    agreeing = [
        row["direction"]
        for row in evaluations
        if row.get("supported") and row.get("direction") in {"up", "down"}
    ]
    consensus = None
    if agreeing:
        consensus = "up" if agreeing.count("up") >= agreeing.count("down") else "down"
        if agreeing.count("up") == agreeing.count("down"):
            consensus = "mixed"
    return {
        "observed_resolution_seconds": resolution,
        "frames": evaluations,
        "supported_intervals": [row["interval_seconds"] for row in supported],
        "single_candle_decision": False,
        "direction": consensus or direction,
        "acceleration": str(acceleration) if acceleration is not None else None,
        "volume_change": str(volume_change) if volume_change is not None else None,
        "volume_acceleration": (
            str(volume_acceleration(volumes)) if volume_acceleration(volumes) is not None else None
        ),
        "sufficient_bars": len(prices) >= 4,
        "timeframe_consensus": consensus,
    }


def _direction(prices: list[Decimal]) -> str | None:
    if len(prices) < 2 or prices[-2] <= 0:
        return None
    last_ret = (prices[-1] - prices[-2]) / prices[-2]
    if last_ret > 0:
        return "up"
    if last_ret < 0:
        return "down"
    return "flat"


def _acceleration(prices: list[Decimal]) -> Decimal | None:
    if len(prices) < 3 or prices[-2] <= 0 or prices[-3] <= 0:
        return None
    last_ret = (prices[-1] - prices[-2]) / prices[-2]
    prev_ret = (prices[-2] - prices[-3]) / prices[-3]
    return (last_ret - prev_ret).quantize(Decimal("0.000001"))


def volume_acceleration(volumes: list[Decimal]) -> Decimal | None:
    if len(volumes) < 3 or volumes[-2] <= 0 or volumes[-3] <= 0:
        return None
    last_change = (volumes[-1] - volumes[-2]) / volumes[-2]
    prev_change = (volumes[-2] - volumes[-3]) / volumes[-3]
    return (last_change - prev_change).quantize(Decimal("0.000001"))


def buying_pressure(
    trades: list[dict[str, Any]], *, liquidity_usd: Decimal | None
) -> dict[str, Any]:
    buys = [row for row in trades if row.get("side") == "buy"]
    sells = [row for row in trades if row.get("side") == "sell"]
    buy_volume = sum((_dec(row.get("volume")) or Decimal("0") for row in buys), Decimal("0"))
    sell_volume = sum((_dec(row.get("volume")) or Decimal("0") for row in sells), Decimal("0"))
    buyers = {str(row.get("wallet")) for row in buys if row.get("wallet")}
    sellers = {str(row.get("wallet")) for row in sells if row.get("wallet")}
    repeat = len(buys) - len(buyers)
    large = sum(1 for row in buys if row.get("large") is True)
    sizes = sorted(
        value for value in (_dec(row.get("volume")) for row in trades) if value is not None
    )
    median = sizes[len(sizes) // 2] if sizes else None
    p90 = sizes[int((len(sizes) - 1) * 0.9)] if sizes else None
    imbalance = None
    total = buy_volume + sell_volume
    if total > 0:
        imbalance = ((buy_volume - sell_volume) / total).quantize(Decimal("0.0001"))
    count_imbalance = None
    if buys or sells:
        count_imbalance = (
            Decimal(len(buys) - len(sells)) / Decimal(len(buys) + len(sells))
        ).quantize(Decimal("0.0001"))
    activity_normalized = None
    if trades:
        activity_normalized = (Decimal(len(buys)) / Decimal(len(trades))).quantize(
            Decimal("0.0001")
        )
    liquidity_normalized = None
    liquidity_reason = "liquidity_unverified"
    if liquidity_usd is not None and liquidity_usd > 0 and total > 0:
        # Trade volume is kept in native units. USD conversion is not invented.
        liquidity_normalized = None
        liquidity_reason = "volume_unit_not_usd"
    acceleration = None
    if len(trades) >= 4:
        midpoint = len(trades) // 2
        earlier = trades[midpoint:]
        later = trades[:midpoint]
        earlier_buys = sum(1 for row in earlier if row.get("side") == "buy")
        later_buys = sum(1 for row in later if row.get("side") == "buy")
        acceleration = later_buys - earlier_buys
    coordinated = len(buyers) > 0 and len(buyers) <= 2 and len(buys) >= 6
    return {
        "buy_count": len(buys),
        "sell_count": len(sells),
        "buy_volume": str(buy_volume),
        "sell_volume": str(sell_volume),
        "unique_buyers": len(buyers),
        "unique_sellers": len(sellers),
        "repeat_buys": max(repeat, 0),
        "repeat_sells": max(len(sells) - len(sellers), 0),
        "large_wallet_buys": large,
        "imbalance": str(imbalance) if imbalance is not None else None,
        "count_imbalance": str(count_imbalance) if count_imbalance is not None else None,
        "activity_normalized_buy_share": (
            str(activity_normalized) if activity_normalized is not None else None
        ),
        "liquidity_normalized_buy_volume": (
            str(liquidity_normalized) if liquidity_normalized is not None else None
        ),
        "liquidity_normalization": liquidity_reason,
        "median_trade_size": str(median) if median is not None else None,
        "p90_trade_size": str(p90) if p90 is not None else None,
        "transaction_acceleration": acceleration,
        "organic": not coordinated,
        "coordinated_suspected": coordinated,
        "volume_unit": "native",
    }


def selling_pressure(pressure: dict[str, Any]) -> dict[str, Any]:
    imbalance = _dec(pressure.get("imbalance"))
    return {
        "sell_count": pressure.get("sell_count"),
        "sell_volume": pressure.get("sell_volume"),
        "unique_sellers": pressure.get("unique_sellers"),
        "repeat_sells": pressure.get("repeat_sells"),
        "sell_dominant": imbalance is not None and imbalance < 0,
    }


def whale_flow(
    *,
    accumulation_events: int,
    distribution_events: int,
    cluster_linked: bool,
    creator_selling: bool,
    independent_buyers: int | None,
    concentrated_share: Decimal | None = None,
    repeated_purchases: int | None = None,
    repeated_sales: int | None = None,
) -> dict[str, Any]:
    genuine = (
        accumulation_events > distribution_events
        and not cluster_linked
        and not creator_selling
        and (independent_buyers or 0) >= 2
        and (concentrated_share is None or concentrated_share < Decimal("0.35"))
    )
    return {
        "accumulation_events": accumulation_events,
        "distribution_events": distribution_events,
        "cluster_linked": cluster_linked,
        "creator_selling": creator_selling,
        "concentrated_share": str(concentrated_share) if concentrated_share is not None else None,
        "repeated_purchases": repeated_purchases,
        "repeated_sales": repeated_sales,
        "independent_accumulation": genuine,
        "large_purchase_is_not_automatically_bullish": True,
    }


def exit_capacity(
    *,
    position_quantity: Decimal | None,
    executable_proceeds_usd: Decimal | None,
    max_slippage_bps: int,
    liquidity_usd: Decimal | None,
    quote_fresh: bool,
    price_impact_bps: int | None = None,
) -> dict[str, Any]:
    if position_quantity is None or not quote_fresh or executable_proceeds_usd is None:
        return {
            "sellable_quantity": None,
            "reason": "executable_exit_unverified",
            "displayed_price_used": False,
        }
    if liquidity_usd is None or liquidity_usd <= 0:
        return {
            "sellable_quantity": None,
            "reason": "liquidity_unverified",
            "displayed_price_used": False,
        }
    if price_impact_bps is not None and price_impact_bps > max_slippage_bps:
        return {
            "sellable_quantity": "0",
            "capacity_fraction": "0",
            "reason": "price_impact_exceeds_slippage_limit",
            "displayed_price_used": False,
        }
    cap_usd = liquidity_usd * (Decimal(max_slippage_bps) / Decimal("10000"))
    if executable_proceeds_usd <= 0:
        return {
            "sellable_quantity": None,
            "reason": "quote_proceeds_not_positive",
            "displayed_price_used": False,
        }
    fraction = min(Decimal("1"), cap_usd / executable_proceeds_usd)
    sellable = (position_quantity * fraction).quantize(Decimal("0.000000000000000001"))
    return {
        "sellable_quantity": str(sellable),
        "capacity_fraction": str(fraction.quantize(Decimal("0.0001"))),
        "max_slippage_bps": max_slippage_bps,
        "price_impact_bps": price_impact_bps,
        "reason": None,
        "displayed_price_used": False,
    }


def liquidity_health(
    *,
    liquidity_usd: Decimal | None,
    previous_liquidity_usd: Decimal | None,
    reserve_change: Decimal | None,
    quote_fresh: bool,
) -> dict[str, Any]:
    change = None
    if (
        liquidity_usd is not None
        and previous_liquidity_usd is not None
        and previous_liquidity_usd > 0
    ):
        change = ((liquidity_usd - previous_liquidity_usd) / previous_liquidity_usd).quantize(
            Decimal("0.000001")
        )
    status = "unverified"
    if change is not None:
        if change <= Decimal("-0.25") or (
            reserve_change is not None and reserve_change <= Decimal("-0.25")
        ):
            status = "failed"
        elif change <= Decimal("-0.15"):
            status = "deteriorating"
        else:
            status = "healthy"
    if not quote_fresh and status == "healthy":
        status = "unverified"
    return {
        "status": status,
        "liquidity_usd": str(liquidity_usd) if liquidity_usd is not None else None,
        "liquidity_change": str(change) if change is not None else None,
        "reserve_change": str(reserve_change) if reserve_change is not None else None,
        "quote_fresh": quote_fresh,
        "additions": change is not None and change > 0,
        "withdrawals": change is not None and change < 0,
    }


def structure(prices: list[Decimal]) -> dict[str, Any]:
    if len(prices) < 5:
        return {"higher_high": None, "higher_low": None, "rejected_high": None}
    higher_high = prices[-1] > max(prices[:-1])
    higher_low = min(prices[-2:]) > min(prices[-4:-2])
    rejected_high = prices[-1] < max(prices[:-1]) and prices[-2] >= max(prices[:-2])
    lower_low = prices[-1] < min(prices[:-1])
    return {
        "higher_high": higher_high,
        "higher_low": higher_low,
        "rejected_high": rejected_high,
        "lower_low": lower_low,
        "persistence": higher_high and higher_low,
    }


def classify_regime(
    *,
    lifecycle: str | None,
    direction: str | None,
    volatility: Decimal | None,
    liquidity_change: Decimal | None,
    trade_count: int | None,
) -> str:
    if liquidity_change is not None and liquidity_change <= Decimal("-0.25"):
        return "liquidity_deterioration"
    if trade_count is not None and trade_count == 0:
        return "inactive_market"
    if lifecycle in {"newly_launched", "early_bonding_curve", "launch"}:
        return "early_launch_expansion"
    if direction == "down":
        if liquidity_change is not None and liquidity_change < 0:
            return "distribution"
        return "declining_activity"
    if volatility is not None and volatility >= Decimal("0.12"):
        return "high_volatility_expansion"
    if direction == "up":
        return "strong_bullish_momentum"
    return "consolidation"


def market_regime(token_regimes: list[str], mse_regime: str | None) -> dict[str, Any]:
    if not token_regimes and mse_regime is None:
        return {"regime": None, "reason": "market_regime_unverified", "counts": {}}
    counts: dict[str, int] = {}
    for regime in token_regimes:
        counts[regime] = counts.get(regime, 0) + 1
    dominant = max(counts, key=lambda name: counts[name]) if counts else mse_regime
    return {
        "regime": dominant,
        "mse_regime": mse_regime,
        "counts": counts,
        "reason": None,
    }


def momentum_score(
    *,
    factors: dict[str, Decimal | None],
    freshness: dict[str, str],
    weights: dict[str, Decimal] | None = None,
) -> dict[str, Any]:
    configured = weights or DEFAULT_WEIGHTS
    missing = [name for name in configured if factors.get(name) is None]
    stale = [name for name, state in freshness.items() if state in {"stale", "unverified"}]
    used = {
        name: value for name, value in factors.items() if value is not None and name in configured
    }
    if not used:
        return {
            "score": None,
            "confidence": None,
            "missing": missing,
            "stale": stale,
            "calibrated": False,
            "weights_statistically_proven": False,
        }
    total = sum((configured[name] for name in used), Decimal("0"))
    raw = sum((used[name] * configured[name] for name in used), Decimal("0")) / total
    penalty = Decimal("0.08") * Decimal(len(missing)) + Decimal("0.05") * Decimal(len(stale))
    score = max(raw - penalty, Decimal("0")).quantize(Decimal("0.0001"))
    confidence = (Decimal(len(used)) / Decimal(len(configured))).quantize(Decimal("0.0001"))
    if stale or len(missing) >= 4:
        confidence = min(confidence, Decimal("0.4500"))
    if any(state == "stale" for state in freshness.values()):
        confidence = min(confidence, Decimal("0.3500"))
    return {
        "score": str(score),
        "confidence": str(confidence),
        "missing": missing,
        "stale": stale,
        "penalties": [f"missing:{name}" for name in missing] + [f"stale:{name}" for name in stale],
        "calibrated": False,
        "weights_statistically_proven": False,
        "weights": {name: str(weight) for name, weight in configured.items()},
    }


def classify_momentum(
    *,
    score: Decimal | None,
    direction: str | None,
    pressure: dict[str, Any],
    whale: dict[str, Any],
    liquidity_status: str,
    adversarial_high_risk: bool | None,
    security_failed: bool,
    exit_executable: bool,
    structure_state: dict[str, Any],
    confidence: Decimal | None = None,
    data_fresh: bool = True,
    acceleration: Decimal | None = None,
    net_return: Decimal | None = None,
) -> dict[str, Any]:
    invalidation = [
        "security_failure",
        "unexecutable_exit",
        "confirmed_distribution",
        "liquidity_withdrawal",
    ]
    if security_failed or liquidity_status == "failed" or not exit_executable:
        return {
            "state": "E",
            "classification": "CRITICAL_MARKET_FAILURE",
            "action": "EMERGENCY_REVIEW",
            "invalidation_conditions": invalidation,
        }
    confirmed_reversal = (
        direction == "down"
        and (pressure.get("sell_count") or 0) > (pressure.get("buy_count") or 0)
        and (
            whale.get("distribution_events", 0) > 0
            or structure_state.get("lower_low") is True
            or liquidity_status == "deteriorating"
        )
    )
    if confirmed_reversal:
        return {
            "state": "D",
            "classification": "BEARISH_REVERSAL",
            "action": "FULL_EXIT",
            "invalidation_conditions": invalidation,
        }
    exhausting = (
        structure_state.get("rejected_high")
        or (pressure.get("imbalance") is not None and Decimal(str(pressure["imbalance"])) < 0)
        or whale.get("distribution_events", 0) > 0
        or liquidity_status == "deteriorating"
        or (acceleration is not None and acceleration < 0 and direction != "up")
    )
    if exhausting:
        return {
            "state": "C",
            "classification": "MOMENTUM_EXHAUSTION",
            "action": "PARTIAL_EXIT",
            "invalidation_conditions": invalidation,
        }
    high_confidence = confidence is None or confidence >= Decimal("0.50")
    if (
        score is not None
        and score >= Decimal("0.70")
        and direction == "up"
        and pressure.get("organic") is True
        and whale.get("distribution_events", 0) == 0
        and adversarial_high_risk is False
        and liquidity_status == "healthy"
        and structure_state.get("higher_high") is True
        and data_fresh
        and high_confidence
    ):
        return {
            "state": "A",
            "classification": "STRONG_BULLISH_CONTINUATION",
            "action": "HOLD",
            "invalidation_conditions": invalidation,
        }
    moderate = (
        score is not None
        and score >= Decimal("0.50")
        and direction in {"up", "flat"}
        and data_fresh
    )
    if moderate:
        action = "HOLD"
        if (
            net_return is not None
            and net_return >= Decimal("0.15")
            and (acceleration is not None and acceleration < 0)
        ):
            action = "PARTIAL_EXIT"
        return {
            "state": "B",
            "classification": "MODERATE_BULLISH_CONTINUATION",
            "action": action,
            "invalidation_conditions": invalidation,
        }
    return {
        "state": "C",
        "classification": "MOMENTUM_EXHAUSTION",
        "action": "PARTIAL_EXIT",
        "invalidation_conditions": invalidation,
    }


def holding_decision(
    *,
    classification: str,
    action: str,
    hold_seconds: int | None,
    net_return: Decimal | None,
    strategy_expiry_seconds: int | None,
    max_monitor_seconds: int | None,
) -> dict[str, Any]:
    reasons: list[str] = []
    decided = action
    if strategy_expiry_seconds is not None and hold_seconds is not None:
        if hold_seconds >= strategy_expiry_seconds:
            decided = "FULL_EXIT"
            reasons.append("strategy_expiry")
    if classification in {"BEARISH_REVERSAL", "CRITICAL_MARKET_FAILURE"}:
        decided = action
        reasons.append("thesis_or_market_failure")
    if (
        net_return is not None
        and net_return > 0
        and classification in {"MOMENTUM_EXHAUSTION", "BEARISH_REVERSAL"}
    ):
        reasons.append("positive_pnl_does_not_override_weak_momentum")
        if decided == "HOLD":
            decided = "PARTIAL_EXIT"
    beyond_twenty = hold_seconds is not None and hold_seconds > TWENTY_MINUTES
    before_twenty = hold_seconds is not None and hold_seconds < TWENTY_MINUTES
    monitor = max_monitor_seconds
    return {
        "action": decided,
        "hold_seconds": hold_seconds,
        "mandatory_twenty_minute_hold": False,
        "can_hold_beyond_twenty_minutes": classification == "STRONG_BULLISH_CONTINUATION",
        "held_beyond_twenty_minutes": beyond_twenty,
        "exited_before_twenty_minutes": before_twenty and decided in {"PARTIAL_EXIT", "FULL_EXIT"},
        "max_monitor_seconds": monitor,
        "reasons": reasons,
        "positive_pnl_is_not_sufficient": True,
    }


def propose_trail(
    *,
    volatility: Decimal | None,
    classification: str,
    liquidity_status: str,
    unrealized_return: Decimal | None,
) -> Decimal | None:
    if volatility is None:
        return None
    trail = max(volatility * Decimal("1.8"), Decimal("0.04"))
    if classification == "STRONG_BULLISH_CONTINUATION":
        trail += Decimal("0.01")
    if classification in {"MODERATE_BULLISH_CONTINUATION", "MOMENTUM_EXHAUSTION"}:
        trail -= Decimal("0.02")
    if liquidity_status in {"deteriorating", "failed", "unverified"}:
        trail = min(trail, Decimal("0.06"))
    if unrealized_return is not None and unrealized_return >= Decimal("0.30"):
        trail = min(trail, Decimal("0.08"))
    return min(max(trail, Decimal("0.03")), Decimal("0.25")).quantize(Decimal("0.0001"))


def monotonic_trail(previous: Decimal | None, proposed: Decimal | None) -> Decimal | None:
    if proposed is None:
        return previous
    if previous is None:
        return proposed
    return min(previous, proposed)


def apply_continuation_overlay(
    *,
    profit_action: str,
    profit_reason: str,
    continuation_action: str | None,
    continuation_classification: str | None,
    quote_executable: bool,
    security_failed: bool,
) -> dict[str, Any]:
    if security_failed:
        return {
            "action": "FULL_EXIT",
            "reason": "critical_security_failure",
            "overlaid": False,
        }
    if not quote_executable:
        return {
            "action": profit_action if profit_action == "EMERGENCY_REVIEW" else "EMERGENCY_REVIEW",
            "reason": "executable_sell_quote_unavailable",
            "overlaid": False,
        }
    if continuation_classification == "CRITICAL_MARKET_FAILURE":
        return {
            "action": "EMERGENCY_REVIEW",
            "reason": "momentum_critical_market_failure",
            "overlaid": True,
        }
    if continuation_classification == "BEARISH_REVERSAL":
        return {
            "action": "FULL_EXIT",
            "reason": "momentum_bearish_reversal",
            "overlaid": True,
        }
    if continuation_classification == "MOMENTUM_EXHAUSTION" and profit_action == "HOLD":
        return {
            "action": "PARTIAL_EXIT",
            "reason": "momentum_exhaustion_profit_protection",
            "overlaid": True,
        }
    if (
        continuation_classification == "STRONG_BULLISH_CONTINUATION"
        and continuation_action == "HOLD"
        and profit_action in {"HOLD", "TIGHTEN_TRAILING_PROTECTION", "PARTIAL_EXIT"}
    ):
        return {
            "action": "HOLD",
            "reason": "momentum_supports_continuation",
            "overlaid": True,
        }
    if continuation_action == "PARTIAL_EXIT" and profit_action == "HOLD":
        return {
            "action": "TIGHTEN_TRAILING_PROTECTION",
            "reason": "moderate_momentum_tighten_protection",
            "overlaid": True,
        }
    return {"action": profit_action, "reason": profit_reason, "overlaid": False}


def reentry_allowed(
    *,
    fresh_quote: bool,
    liquidity_ok: bool,
    momentum_ok: bool,
    security_pass: bool,
    risk_authorized: bool,
    duplicate_event: bool,
    prior_profit_only: bool,
    wallet_reassessed: bool = True,
) -> dict[str, Any]:
    reasons = []
    if not fresh_quote:
        reasons.append("fresh_quote_required")
    if not liquidity_ok:
        reasons.append("liquidity_reassessment_failed")
    if not momentum_ok:
        reasons.append("momentum_reassessment_failed")
    if not security_pass:
        reasons.append("security_reassessment_failed")
    if not wallet_reassessed:
        reasons.append("wallet_activity_reassessment_required")
    if not risk_authorized:
        reasons.append("risk_authorization_required")
    if duplicate_event:
        reasons.append("duplicate_reentry_prevented")
    if prior_profit_only:
        reasons.append("prior_profit_is_not_a_reentry_reason")
    return {"allowed": not reasons, "reasons": reasons, "authorizes_trade": False}


def copy_momentum_divergence(
    *,
    source_exited: bool,
    mt_action: str,
    source_momentum: str | None,
    mt_momentum: str | None,
) -> dict[str, Any]:
    diverged = source_exited and mt_action == "HOLD"
    closed_before_source = (not source_exited) and mt_action in {
        "FULL_EXIT",
        "PARTIAL_EXIT",
        "EMERGENCY_REVIEW",
    }
    reason = "no_divergence"
    if diverged:
        reason = "independent_momentum_hold_after_source_exit"
    elif closed_before_source:
        reason = "mtip_closed_before_source_wallet"
    return {
        "diverged": diverged or closed_before_source,
        "reason": reason,
        "source_momentum": source_momentum,
        "mt_momentum": mt_momentum,
        "source_decision_assumed_optimal": False,
    }


def outcome_review(
    *,
    decision: str,
    later_return: Decimal | None,
    mfe: Decimal | None,
    mae: Decimal | None,
    sample_size: int = 1,
) -> dict[str, Any]:
    premature = (
        decision in {"PARTIAL_EXIT", "FULL_EXIT"}
        and later_return is not None
        and later_return > Decimal("0.05")
    )
    delayed = decision == "HOLD" and later_return is not None and later_return < Decimal("-0.05")
    continuation_profit = None
    if decision == "HOLD" and later_return is not None and later_return > 0:
        continuation_profit = later_return
    lost_during_hold = None
    if decision == "HOLD" and later_return is not None and later_return < 0:
        lost_during_hold = later_return
    return {
        "premature_exit": premature,
        "delayed_exit": delayed,
        "additional_profit_from_continuation": (
            str(continuation_profit) if continuation_profit is not None else None
        ),
        "profit_lost_during_extended_holding": (
            str(lost_during_hold) if lost_during_hold is not None else None
        ),
        "mfe": str(mfe) if mfe is not None else None,
        "mae": str(mae) if mae is not None else None,
        "sample_size": sample_size,
        "sample_too_small_to_retune_live": sample_size < 30,
        "auto_live_parameter_change": False,
    }


def shadow_compare(
    *,
    continuation_decision: str,
    baseline_decision: str,
    later_return: Decimal | None,
) -> dict[str, Any]:
    continuation_capture = later_return if continuation_decision == "HOLD" else Decimal("0")
    baseline_capture = later_return if baseline_decision == "HOLD" else Decimal("0")
    difference = None
    if continuation_capture is not None and baseline_capture is not None:
        difference = continuation_capture - baseline_capture
    return {
        "continuation_decision": continuation_decision,
        "baseline_decision": baseline_decision,
        "later_return": str(later_return) if later_return is not None else None,
        "difference": str(difference) if difference is not None else None,
        "live_parameters_changed": False,
    }


def calibrate_from_reviews(reviews: list[dict[str, Any]]) -> dict[str, Any]:
    scored = [row for row in reviews if row.get("later_return") is not None]
    hits = 0
    for row in scored:
        later = _dec(row.get("later_return"))
        decision = str(row.get("decision") or "")
        if later is None:
            continue
        if decision == "HOLD" and later >= 0:
            hits += 1
        if decision in {"PARTIAL_EXIT", "FULL_EXIT"} and later <= 0:
            hits += 1
    hit_rate = None
    if scored:
        hit_rate = (Decimal(hits) / Decimal(len(scored))).quantize(Decimal("0.0001"))
    return {
        "sample_size": len(scored),
        "hit_rate": str(hit_rate) if hit_rate is not None else None,
        "calibrated": len(scored) >= 30,
        "auto_live_parameter_change": False,
        "weights_statistically_proven": False,
    }
