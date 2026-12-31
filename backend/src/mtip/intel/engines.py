"""Deterministic specialist processing. Missing inputs stay unverified."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from statistics import median
from typing import Any

EVAL_BAND_LOW = Decimal("0.05")
EVAL_BAND_HIGH = Decimal("0.15")
PARTIAL_TAKE_PCT = Decimal("0.20")
WHALE_LIQUIDITY_SHARE = Decimal("0.02")
WHALE_VOLUME_SHARE = Decimal("0.05")


def _dec(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def classify_token_creation(
    *,
    launchpad: str | None,
    create_signature: str | None,
    mint: str | None,
) -> dict[str, Any]:
    if mint and create_signature and launchpad:
        return {
            "classification": "verified_create_event",
            "launch_source": launchpad,
            "confidence": "0.8500",
        }
    if launchpad:
        return {
            "classification": "persisted_launch_record",
            "launch_source": launchpad,
            "confidence": "0.5500",
        }
    return {
        "classification": "unverified_origin",
        "launch_source": None,
        "confidence": None,
    }


def launch_discovery(
    *,
    age_seconds: int | None,
    liquidity_usd: Decimal | None,
    trade_count: int | None,
    buy_count: int | None,
    holder_count: int | None,
    top10_share: Decimal | None,
    creator: str | None,
    duplicate: bool,
) -> dict[str, Any]:
    warnings: list[str] = []
    if duplicate:
        return {
            "opportunity_status": "duplicate",
            "discovery_confidence": None,
            "warnings": ["duplicate_token_prevented"],
        }
    score = Decimal("0.20")
    known = 0
    if age_seconds is not None:
        known += 1
        if age_seconds <= 3600:
            score += Decimal("0.20")
        elif age_seconds <= 6 * 3600:
            score += Decimal("0.10")
    else:
        warnings.append("launch_age_unverified")
    if liquidity_usd is not None:
        known += 1
        if liquidity_usd >= Decimal("5000"):
            score += Decimal("0.15")
    else:
        warnings.append("initial_liquidity_unverified")
    if trade_count is not None:
        known += 1
        if trade_count >= 5:
            score += Decimal("0.10")
    else:
        warnings.append("early_activity_unverified")
    if holder_count is not None:
        known += 1
        if top10_share is not None and top10_share > Decimal("0.50"):
            warnings.append("concentrated_early_holders")
            score -= Decimal("0.10")
    else:
        warnings.append("holder_distribution_unverified")
    if creator:
        known += 1
    else:
        warnings.append("creator_unverified")
    if buy_count is not None and trade_count:
        if buy_count / max(trade_count, 1) >= 0.7:
            score += Decimal("0.05")
    confidence = (Decimal(known) / Decimal("5")).quantize(Decimal("0.0001"))
    status = "investigate" if score >= Decimal("0.45") and known >= 3 else "watch"
    if known < 2:
        status = "insufficient_evidence"
    return {
        "opportunity_status": status,
        "discovery_confidence": str(min(confidence, Decimal("1"))),
        "early_score": str(min(max(score, Decimal("0")), Decimal("1")).quantize(Decimal("0.0001"))),
        "warnings": warnings,
        "creator": creator,
        "age_seconds": age_seconds,
        "liquidity_usd": str(liquidity_usd) if liquidity_usd is not None else None,
        "trade_count": trade_count,
        "buy_count": buy_count,
        "holder_count": holder_count,
        "top10_share": str(top10_share) if top10_share is not None else None,
    }


def relationship_evidence(
    *,
    shared_funding: bool,
    co_holding: bool,
    coordinated_trades: int,
    interaction_count: int,
) -> dict[str, Any]:
    indicators: list[str] = []
    confidence = Decimal("0.20")
    if shared_funding:
        indicators.append("shared_funding")
        confidence += Decimal("0.15")
    if co_holding:
        indicators.append("token_co_holding")
        confidence += Decimal("0.20")
    if coordinated_trades >= 3:
        indicators.append("coordinated_trading")
        confidence += Decimal("0.25")
    if interaction_count >= 2:
        indicators.append("repeated_interaction")
        confidence += Decimal("0.10")
    ownership_claimed = False
    if shared_funding and not (co_holding or coordinated_trades >= 3):
        indicators.append("shared_funding_is_not_common_ownership")
    return {
        "relationship_evidence": indicators,
        "confidence": str(min(confidence, Decimal("0.9000"))),
        "common_ownership": ownership_claimed,
        "suspected_coordination": coordinated_trades >= 3 or (shared_funding and co_holding),
        "note": "Shared funding alone does not prove common ownership.",
    }


def cluster_confidence(
    *,
    member_count: int,
    evidence_types: list[str],
    wie_confidence: str | None,
) -> dict[str, Any]:
    score = Decimal("0.20")
    if member_count >= 3:
        score += Decimal("0.20")
    if "coordinated_trading" in evidence_types:
        score += Decimal("0.25")
    if "token_co_holding" in evidence_types:
        score += Decimal("0.15")
    if wie_confidence == "verified":
        score += Decimal("0.15")
    elif wie_confidence == "probable":
        score += Decimal("0.08")
    return {
        "cluster_confidence": str(min(score, Decimal("0.9500"))),
        "member_count": member_count,
        "evidence_types": evidence_types,
        "identity_attribution": False,
    }


def token_whale_threshold(
    *,
    liquidity_usd: Decimal | None,
    volume_60m_usd: Decimal | None,
) -> Decimal | None:
    candidates: list[Decimal] = []
    if liquidity_usd is not None and liquidity_usd > 0:
        candidates.append((liquidity_usd * WHALE_LIQUIDITY_SHARE).quantize(Decimal("0.00000001")))
    if volume_60m_usd is not None and volume_60m_usd > 0:
        candidates.append((volume_60m_usd * WHALE_VOLUME_SHARE).quantize(Decimal("0.00000001")))
    if not candidates:
        return None
    return max(candidates)


def classify_whale_activity(
    *,
    side: str | None,
    size_usd: Decimal | None,
    threshold_usd: Decimal | None,
    previous_position: Decimal | None,
    current_position: Decimal | None,
    liquidity_usd: Decimal | None,
    tx_count_window: int | None,
) -> dict[str, Any]:
    if size_usd is None or threshold_usd is None:
        return {
            "significant": False,
            "classification": "unverified",
            "market_impact": None,
            "reason": "token_specific_threshold_unverified",
        }
    significant = size_usd >= threshold_usd
    impact = None
    if liquidity_usd is not None and liquidity_usd > 0:
        impact = (size_usd / liquidity_usd).quantize(Decimal("0.000001"))
    classification = "below_threshold"
    if significant and side == "buy":
        classification = "large_buy"
    elif significant and side == "sell":
        classification = "large_sell"
    if previous_position is not None and current_position is not None:
        if current_position > previous_position:
            classification = "accumulation" if not significant else classification
            if significant:
                classification = "large_buy_accumulation"
        elif current_position < previous_position:
            classification = "distribution" if not significant else "large_sell_distribution"
    velocity = None
    if tx_count_window is not None:
        velocity = "elevated" if tx_count_window >= 8 else "normal"
    return {
        "significant": significant,
        "classification": classification,
        "transaction_direction": side,
        "transaction_size_usd": str(size_usd),
        "threshold_usd": str(threshold_usd),
        "market_impact": str(impact) if impact is not None else None,
        "transaction_velocity": velocity,
    }


def narrative_signal(
    *,
    listing_recent: int,
    listing_prior: int,
    platforms: list[str],
    engagement: Decimal | None,
    source: str | None,
    observed_age_seconds: int | None,
) -> dict[str, Any]:
    freshness = "unverified"
    if observed_age_seconds is not None:
        if observed_age_seconds <= 3600:
            freshness = "fresh"
        elif observed_age_seconds <= 24 * 3600:
            freshness = "aging"
        else:
            freshness = "stale"
    velocity = None
    if listing_prior > 0:
        velocity = (Decimal(listing_recent) / Decimal(listing_prior)).quantize(Decimal("0.000001"))
    elif listing_recent > 0:
        velocity = Decimal(listing_recent)
    lifecycle = "quiet"
    if listing_recent > listing_prior and listing_recent >= 2:
        lifecycle = "emerging"
    elif listing_recent > 0 and listing_prior > 0 and listing_recent < listing_prior:
        lifecycle = "fading"
    elif listing_recent >= 5:
        lifecycle = "crowded"
    return {
        "mention_velocity": str(velocity) if velocity is not None else None,
        "engagement_change": str(engagement) if engagement is not None else None,
        "engagement_available": engagement is not None,
        "cross_source": len(set(platforms)) >= 2,
        "lifecycle": lifecycle,
        "source": source,
        "data_freshness": freshness,
        "buying_demand_proven": False,
        "note": "Social listings are attention evidence, not proof of buying demand.",
    }


def social_manipulation(
    *,
    social_count: int,
    unique_urls: int,
    shared_url_tokens: int,
    burst_count: int,
    account_feed_available: bool,
    engagement_concentration: Decimal | None,
) -> dict[str, Any]:
    indicators: list[str] = []
    if social_count >= 3 and unique_urls == 1:
        indicators.append("repeated_content")
    if shared_url_tokens >= 3:
        indicators.append("coordinated_posting")
    if burst_count >= 5:
        indicators.append("abnormal_engagement_burst")
    if engagement_concentration is not None and engagement_concentration >= Decimal("0.70"):
        indicators.append("engagement_concentration")
    bot_label = "unverified"
    if account_feed_available and "repeated_content" in indicators and burst_count >= 8:
        bot_label = "suspected_automation"
    elif not account_feed_available:
        bot_label = "unverified_no_account_feed"
    confidence = None
    if social_count <= 0:
        verdict = "unverified"
    elif indicators:
        verdict = "suspicious"
        confidence = Decimal("0.5500") + (Decimal(len(indicators)) * Decimal("0.0800"))
        confidence = min(confidence, Decimal("0.8500"))
    else:
        verdict = "observed"
        confidence = Decimal("0.5000")
    return {
        "verdict": verdict,
        "indicators": indicators,
        "bot_classification": bot_label,
        "confidence": str(confidence) if confidence is not None else None,
        "account_labeled_bot": False,
        "note": "Accounts are not labeled bots without attributable account evidence.",
    }


def early_momentum(
    *,
    prices: list[Decimal],
    volumes: list[Decimal],
    buy_count: int | None,
    sell_count: int | None,
    liquidity_now: Decimal | None,
    liquidity_prev: Decimal | None,
    observed_age_seconds: int | None,
) -> dict[str, Any]:
    warnings: list[str] = []
    if len(prices) < 3:
        return {
            "momentum_score": None,
            "direction": "unknown",
            "acceleration": None,
            "confidence": None,
            "data_freshness": "unverified",
            "invalidation_conditions": ["insufficient_verified_price_bars"],
            "warnings": ["insufficient_verified_price_bars"],
        }
    first, prev, last = prices[0], prices[-2], prices[-1]
    velocity = ((last - prev) / prev) if prev > 0 else None
    span = ((last - first) / first) if first > 0 else None
    higher_high = last > max(prices[:-1])
    higher_low = min(prices[-2:]) > min(prices[:-3]) if len(prices) >= 4 else None
    volume_accel = None
    if len(volumes) >= 3 and volumes[-2] > 0:
        volume_accel = (volumes[-1] - volumes[-2]) / volumes[-2]
    imbalance = None
    if buy_count is not None and sell_count is not None and (buy_count + sell_count) > 0:
        imbalance = Decimal(buy_count - sell_count) / Decimal(buy_count + sell_count)
    liquidity_change = None
    if liquidity_now is not None and liquidity_prev is not None and liquidity_prev > 0:
        liquidity_change = (liquidity_now - liquidity_prev) / liquidity_prev
    score = Decimal("0.50")
    if velocity is not None:
        score += max(min(velocity, Decimal("0.20")), Decimal("-0.20"))
    if higher_high:
        score += Decimal("0.08")
    if higher_low:
        score += Decimal("0.05")
    if volume_accel is not None and volume_accel > 0:
        score += Decimal("0.07")
    if imbalance is not None:
        score += imbalance * Decimal("0.10")
    persistence = velocity is not None and span is not None and velocity > 0 and span > 0
    deterioration = velocity is not None and velocity < 0 and last < prev
    if deterioration:
        score -= Decimal("0.12")
    direction = "flat"
    if velocity is not None and velocity > Decimal("0.01"):
        direction = "up"
    elif velocity is not None and velocity < Decimal("-0.01"):
        direction = "down"
    freshness = "unverified"
    if observed_age_seconds is not None:
        freshness = "fresh" if observed_age_seconds <= 900 else "aging"
    invalidation = []
    if deterioration:
        invalidation.append("momentum_deterioration")
    if liquidity_change is not None and liquidity_change <= Decimal("-0.20"):
        invalidation.append("liquidity_drop")
        warnings.append("liquidity_deterioration")
    known = sum(
        1 for item in (velocity, volume_accel, imbalance, liquidity_change) if item is not None
    )
    return {
        "momentum_score": str(
            min(max(score, Decimal("0")), Decimal("1")).quantize(Decimal("0.0001"))
        ),
        "direction": direction,
        "acceleration": str(velocity.quantize(Decimal("0.000001")))
        if velocity is not None
        else None,
        "price_velocity": str(velocity.quantize(Decimal("0.000001")))
        if velocity is not None
        else None,
        "volume_acceleration": (
            str(volume_accel.quantize(Decimal("0.000001"))) if volume_accel is not None else None
        ),
        "buy_sell_imbalance": str(imbalance.quantize(Decimal("0.0001"))) if imbalance else None,
        "transaction_frequency": (buy_count or 0) + (sell_count or 0)
        if buy_count is not None or sell_count is not None
        else None,
        "liquidity_change": (
            str(liquidity_change.quantize(Decimal("0.000001")))
            if liquidity_change is not None
            else None
        ),
        "higher_high": higher_high,
        "higher_low": higher_low,
        "persistence": persistence,
        "deterioration": deterioration,
        "confidence": str((Decimal(known) / Decimal("4")).quantize(Decimal("0.0001"))),
        "data_freshness": freshness,
        "invalidation_conditions": invalidation,
        "warnings": warnings,
        "influence_live": False,
    }


def classify_token_stage(
    *,
    age_seconds: int | None,
    pump_lifecycle: str | None,
    curve_progress: Decimal | None,
    complete: bool | None,
    pumpswap_verified: bool | None,
    bars_sufficient: bool,
    whale_events: list[str],
    last_trade_age_seconds: int | None,
    market_structure: str | None,
) -> dict[str, Any]:
    if last_trade_age_seconds is not None and last_trade_age_seconds > 24 * 3600:
        if age_seconds is not None and age_seconds > 24 * 3600:
            return {
                "stage": "abandoned_or_inactive",
                "confidence": "0.7000",
                "verified_events": True,
            }
    if pumpswap_verified is True or pump_lifecycle == "pumpswap":
        return {"stage": "pumpswap_active", "confidence": "0.8500", "verified_events": True}
    if complete is True or pump_lifecycle == "graduated":
        return {"stage": "graduated", "confidence": "0.8500", "verified_events": True}
    if curve_progress is not None:
        if curve_progress >= Decimal("0.85"):
            return {"stage": "near_graduation", "confidence": "0.8000", "verified_events": True}
        if curve_progress >= Decimal("0.35"):
            return {
                "stage": "developing_bonding_curve",
                "confidence": "0.7500",
                "verified_events": True,
            }
        return {"stage": "early_bonding_curve", "confidence": "0.7500", "verified_events": True}
    if age_seconds is not None and age_seconds <= 6 * 3600:
        return {"stage": "newly_launched", "confidence": "0.7000", "verified_events": False}
    if "distribution" in whale_events or "distribution_exit" in whale_events:
        return {"stage": "distributing", "confidence": "0.6500", "verified_events": False}
    if market_structure == "lower_lows":
        return {"stage": "declining", "confidence": "0.6000", "verified_events": False}
    if bars_sufficient and market_structure == "higher_highs":
        return {"stage": "expanding", "confidence": "0.6500", "verified_events": False}
    return {"stage": "unknown", "confidence": None, "verified_events": False}


def wallet_window_metrics(trades: list[dict[str, Any]]) -> dict[str, Any]:
    priced = [row for row in trades if _dec(row.get("pnl_usd")) is not None]
    if not priced:
        return {
            "realized_pnl_usd": None,
            "win_rate": None,
            "average_return": None,
            "median_return": None,
            "max_drawdown": None,
            "trade_count": 0,
            "complete": False,
        }
    pnls = [_dec(row.get("pnl_usd")) or Decimal("0") for row in priced]
    rois = [roi for row in priced if (roi := _dec(row.get("roi"))) is not None]
    wins = [item for item in pnls if item > 0]
    realized = sum(pnls, Decimal("0"))
    equity = Decimal("0")
    peak = Decimal("0")
    drawdown = Decimal("0")
    for pnl in pnls:
        equity += pnl
        if equity > peak:
            peak = equity
        drop = peak - equity
        if drop > drawdown:
            drawdown = drop
    holds = [hold for row in trades if (hold := _dec(row.get("hold_seconds"))) is not None]
    return {
        "realized_pnl_usd": str(realized),
        "unrealized_pnl_usd": None,
        "win_rate": str((Decimal(len(wins)) / Decimal(len(pnls))).quantize(Decimal("0.000001"))),
        "average_return": str(
            (sum(rois, Decimal("0")) / Decimal(len(rois))).quantize(Decimal("0.000001"))
        )
        if rois
        else None,
        "median_return": str(Decimal(str(median(rois))).quantize(Decimal("0.000001")))
        if rois
        else None,
        "max_drawdown": str(drawdown),
        "trade_count": len(priced),
        "median_hold_seconds": str(median(holds)) if holds else None,
        "complete": True,
    }


def reliability_with_costs(
    *,
    complete: bool,
    win_rate_90d: Decimal | None,
    win_rate_30d: Decimal | None,
    win_rate_7d: Decimal | None,
    realized_pnl_usd: Decimal | None,
    unrealized_pnl_usd: Decimal | None,
    fees_usd: Decimal | None,
    follower_delay_seconds: int | None,
    consistency: Decimal | None,
) -> dict[str, Any]:
    if not complete or win_rate_90d is None or realized_pnl_usd is None:
        return {
            "score": None,
            "reason": "incomplete_history",
            "realized_pnl_usd": str(realized_pnl_usd) if realized_pnl_usd is not None else None,
            "unrealized_pnl_usd": str(unrealized_pnl_usd)
            if unrealized_pnl_usd is not None
            else None,
        }
    adjusted = realized_pnl_usd
    if fees_usd is not None:
        adjusted = realized_pnl_usd - fees_usd
    score = win_rate_90d
    if consistency is not None:
        score = (score + consistency) / Decimal("2")
    if win_rate_30d is not None and win_rate_7d is not None:
        if win_rate_7d + Decimal("0.10") < win_rate_30d:
            score -= Decimal("0.08")
    if follower_delay_seconds is not None and follower_delay_seconds > 0:
        delay_penalty = min(Decimal(follower_delay_seconds) / Decimal("3600"), Decimal("0.15"))
        score -= delay_penalty
    if adjusted <= 0:
        score = min(score, Decimal("0.4900"))
    score = min(max(score, Decimal("0")), Decimal("1")).quantize(Decimal("0.0001"))
    return {
        "score": str(score),
        "reason": "realized_history_cost_adjusted",
        "realized_pnl_usd": str(realized_pnl_usd),
        "unrealized_pnl_usd": str(unrealized_pnl_usd) if unrealized_pnl_usd is not None else None,
        "fees_usd": str(fees_usd) if fees_usd is not None else None,
        "follower_delay_seconds": follower_delay_seconds,
        "windows": {
            "7d": str(win_rate_7d) if win_rate_7d is not None else None,
            "30d": str(win_rate_30d) if win_rate_30d is not None else None,
            "90d": str(win_rate_90d),
        },
    }


def cross_chain_identity(
    *,
    left_chain: str,
    left_address: str,
    right_chain: str,
    right_address: str,
    left_symbol: str | None,
    right_symbol: str | None,
) -> dict[str, Any]:
    same_address = left_address.lower() == right_address.lower()
    same_symbol = bool(left_symbol and right_symbol and left_symbol.upper() == right_symbol.upper())
    return {
        "same_asset": False,
        "identical_address_across_networks": same_address and left_chain != right_chain,
        "shared_symbol": same_symbol,
        "identity_attribution": False,
        "note": "Identical addresses or tickers across networks are not treated as the same asset.",
        "execution_validation": "chain_specific",
        "security_validation": "chain_specific",
    }


def normalize_chain_opportunity(
    *,
    chain: str,
    liquidity_usd: Decimal | None,
    volume_usd: Decimal | None,
    activity: int | None,
) -> dict[str, Any]:
    missing = []
    if liquidity_usd is None:
        missing.append("liquidity")
    if volume_usd is None:
        missing.append("volume")
    if activity is None:
        missing.append("network_activity")
    score = None
    if not missing:
        assert liquidity_usd is not None and volume_usd is not None and activity is not None
        liq = min(liquidity_usd / Decimal("100000"), Decimal("1"))
        vol = min(volume_usd / Decimal("40000"), Decimal("1"))
        act = min(Decimal(activity) / Decimal("50"), Decimal("1"))
        score = ((liq + vol + act) / Decimal("3")).quantize(Decimal("0.0001"))
    return {
        "chain": chain,
        "normalized_score": str(score) if score is not None else None,
        "missing": missing,
        "comparable": not missing,
    }


DEFAULT_RANK_WEIGHTS: dict[str, Decimal] = {
    "security": Decimal("0.16"),
    "liquidity": Decimal("0.12"),
    "momentum": Decimal("0.10"),
    "wallet_quality": Decimal("0.08"),
    "whale_activity": Decimal("0.06"),
    "narrative": Decimal("0.06"),
    "lifecycle": Decimal("0.06"),
    "holders": Decimal("0.08"),
    "adversarial": Decimal("0.10"),
    "execution_cost": Decimal("0.06"),
    "exit_liquidity": Decimal("0.06"),
    "downside": Decimal("0.06"),
}


def rank_opportunity(
    *,
    factors: dict[str, Decimal | None],
    freshness: dict[str, str],
    weights: dict[str, Decimal] | None = None,
) -> dict[str, Any]:
    configured = weights or DEFAULT_RANK_WEIGHTS
    missing = [name for name, value in factors.items() if value is None]
    stale = [name for name, state in freshness.items() if state in {"stale", "unverified"}]
    if factors.get("security") is None or factors.get("liquidity") is None:
        return {
            "score": None,
            "status": "blocked",
            "missing": missing,
            "stale": stale,
            "penalties": ["required_factor_missing"],
            "explanation": [],
        }
    used: dict[str, Decimal] = {}
    explanation: list[dict[str, str]] = []
    penalty = Decimal("0")
    for name, weight in configured.items():
        value = factors.get(name)
        if value is None:
            penalty += weight * Decimal("0.50")
            explanation.append({"factor": name, "value": "missing", "weight": str(weight)})
            continue
        used[name] = value
        explanation.append({"factor": name, "value": str(value), "weight": str(weight)})
    if stale:
        penalty += Decimal("0.05") * Decimal(len(stale))
    total_weight = sum(configured.values(), Decimal("0"))
    weighted = sum((used[name] * configured[name] for name in used), Decimal("0"))
    raw = weighted / total_weight if total_weight > 0 else Decimal("0")
    score = max(raw - penalty, Decimal("0")).quantize(Decimal("0.0001"))
    return {
        "score": str(score),
        "status": "scored",
        "missing": missing,
        "stale": stale,
        "penalties": [f"missing:{name}" for name in missing] + [f"stale:{name}" for name in stale],
        "explanation": explanation,
        "weights": {name: str(weight) for name, weight in configured.items()},
        "probability_of_profit": None,
    }


def execution_preflight(
    *,
    simulation_ok: bool | None,
    quote_age_seconds: int | None,
    max_quote_age_seconds: int,
    slippage_bps: int | None,
    max_slippage_bps: int,
    priority_fee: int | None,
    max_priority_fee: int | None,
    instructions_valid: bool | None,
    routes: list[dict[str, Any]],
    authorized: bool,
) -> dict[str, Any]:
    reasons: list[str] = []
    if not authorized:
        reasons.append("execution_not_authorized")
    if simulation_ok is not True:
        reasons.append("simulation_unverified" if simulation_ok is None else "simulation_failed")
    if quote_age_seconds is None:
        reasons.append("quote_freshness_unverified")
    elif quote_age_seconds > max_quote_age_seconds:
        reasons.append("quote_stale")
    if slippage_bps is None:
        reasons.append("slippage_unverified")
    elif slippage_bps > max_slippage_bps:
        reasons.append("slippage_exceeds_limit")
    if priority_fee is None or max_priority_fee is None:
        reasons.append("priority_fee_unverified")
    elif priority_fee > max_priority_fee:
        reasons.append("priority_fee_exceeds_limit")
    if instructions_valid is not True:
        reasons.append("instruction_validation_failed")
    comparable = [row for row in routes if row.get("out_amount") is not None]
    chosen = None
    if comparable:
        chosen = max(comparable, key=lambda row: Decimal(str(row["out_amount"])))
    return {
        "allowed": not reasons,
        "reasons": reasons,
        "chosen_route": chosen.get("name") if chosen else None,
        "mev_risk_eliminated": False,
        "authorization_bypassed": False,
        "note": "MEV risk can be reduced and is never claimed to be eliminated.",
    }


def adaptive_exit(
    *,
    gain: Decimal | None,
    momentum_direction: str | None,
    volatility: Decimal | None,
    liquidity_change: Decimal | None,
    distribution: bool,
    already_partial: bool,
    hold_seconds: int | None,
) -> dict[str, Any]:
    reasons: list[str] = []
    if gain is None:
        return {
            "recommendation": "hold",
            "executable_order": False,
            "reasons": ["exit_inputs_unverified"],
        }
    evaluating = EVAL_BAND_LOW <= gain < EVAL_BAND_HIGH
    if evaluating:
        reasons.append("profit_evaluation_band")
    trail = Decimal("0.08")
    if volatility is not None:
        trail = min(max(volatility * Decimal("1.5"), Decimal("0.04")), Decimal("0.20"))
    if liquidity_change is not None and liquidity_change <= Decimal("-0.25"):
        reasons.append("liquidity_deterioration")
    if distribution:
        reasons.append("distribution_detected")
    if momentum_direction == "down" and gain >= EVAL_BAND_LOW:
        reasons.append("momentum_exit")
    if (
        gain >= PARTIAL_TAKE_PCT
        and not already_partial
        and "liquidity_deterioration" not in reasons
    ):
        return {
            "recommendation": "partial_exit",
            "executable_order": False,
            "fraction": "0.50",
            "reasons": reasons + ["partial_profit_take"],
            "trailing_protection": str(trail),
            "hold_seconds": hold_seconds,
            "mandatory_hold": False,
            "mandatory_plus_15_exit": False,
        }
    hard = [item for item in reasons if item not in {"profit_evaluation_band"}]
    if hard:
        return {
            "recommendation": "full_exit",
            "executable_order": False,
            "reasons": reasons,
            "trailing_protection": str(trail),
            "hold_seconds": hold_seconds,
            "mandatory_hold": False,
            "mandatory_plus_15_exit": False,
        }
    return {
        "recommendation": "hold",
        "executable_order": False,
        "reasons": reasons or ["no_exit_condition"],
        "evaluating_profit": evaluating,
        "trailing_protection": str(trail),
        "hold_seconds": hold_seconds,
        "mandatory_hold": False,
        "mandatory_plus_15_exit": False,
    }


def net_realized_pnl(
    *,
    proceeds_usd: Decimal | None,
    cost_usd: Decimal | None,
    fees_usd: Decimal | None,
) -> Decimal | None:
    if proceeds_usd is None or cost_usd is None:
        return None
    fees = fees_usd or Decimal("0")
    return (proceeds_usd - cost_usd - fees).quantize(Decimal("0.00000001"))


def adversarial_indicators(
    *,
    wash_failed: bool,
    sybil: bool,
    coordinated: bool,
    abnormal_volume: bool,
    holder_concentration: bool,
    liquidity_manipulation: bool,
    creator_linked: bool,
    unusual_pattern: bool,
    pump_dump: bool,
) -> dict[str, Any]:
    flags = {
        "wash_trading": wash_failed,
        "sybil_wallet_patterns": sybil,
        "coordinated_trading": coordinated,
        "abnormal_volume": abnormal_volume,
        "suspicious_holder_concentration": holder_concentration,
        "liquidity_manipulation": liquidity_manipulation,
        "creator_linked_wallet_activity": creator_linked,
        "unusual_transaction_patterns": unusual_pattern,
        "pump_and_dump": pump_dump,
    }
    reasons = [name for name, active in flags.items() if active]
    confidence = None
    if reasons:
        confidence = min(Decimal("0.40") + Decimal(len(reasons)) * Decimal("0.07"), Decimal("0.92"))
    action = "monitor"
    if len(reasons) >= 3 or wash_failed or pump_dump:
        action = "reject"
    elif reasons:
        action = "investigate"
    if liquidity_manipulation or creator_linked:
        action = "escalate" if action != "reject" else action
    return {
        "high_risk": bool(reasons),
        "reasons": reasons,
        "confidence": str(confidence.quantize(Decimal("0.0001"))) if confidence else None,
        "recommended_action": action,
        "flags": flags,
    }


def tournament_shadow_result(
    *,
    live_pipeline_blocked: bool,
    auto_promoted_live: bool,
    sample_size: int,
    hit_rate: Decimal | None,
    cost_adjusted_pnl: Decimal | None,
    max_drawdown: Decimal | None,
    walk_forward_passed: bool | None,
) -> dict[str, Any]:
    overfit = bool(
        sample_size < 20
        or (hit_rate is not None and hit_rate > Decimal("0.90") and sample_size < 40)
    )
    return {
        "independent_of_live_execution": True,
        "blocks_live_pipeline": False if not live_pipeline_blocked else live_pipeline_blocked,
        "auto_modifies_live_policy": False,
        "auto_promoted_live": False if not auto_promoted_live else auto_promoted_live,
        "overfitting_detected": overfit,
        "walk_forward_passed": walk_forward_passed,
        "cost_adjusted_pnl": str(cost_adjusted_pnl) if cost_adjusted_pnl is not None else None,
        "max_drawdown": str(max_drawdown) if max_drawdown is not None else None,
        "promotion_authorized": False,
        "note": "Shadow evaluation never blocks the live opportunity pipeline.",
    }


def allocate_capital(
    *,
    available_usd: Decimal | None,
    reserved_usd: Decimal,
    requested_usd: Decimal | None,
    liquidity_usd: Decimal | None,
    open_positions: int,
    max_positions: int,
    token_exposure_usd: Decimal,
    max_token_exposure_usd: Decimal,
    portfolio_exposure_usd: Decimal,
    max_portfolio_exposure_usd: Decimal,
    protected_reserve_usd: Decimal,
    drawdown_pct: Decimal | None,
    max_drawdown_pct: Decimal,
) -> dict[str, Any]:
    if available_usd is None:
        return {"allocated_usd": None, "reason": "available_balance_unverified"}
    free = available_usd - reserved_usd - protected_reserve_usd
    if free <= 0:
        return {"allocated_usd": None, "reason": "no_free_capital_after_reservations"}
    if requested_usd is None:
        return {"allocated_usd": None, "reason": "requested_size_unverified"}
    if liquidity_usd is None or liquidity_usd <= 0:
        return {"allocated_usd": None, "reason": "executable_liquidity_unverified"}
    if open_positions >= max_positions:
        return {"allocated_usd": None, "reason": "concurrent_position_limit"}
    if drawdown_pct is not None and drawdown_pct >= max_drawdown_pct:
        return {"allocated_usd": None, "reason": "drawdown_constraint"}
    size = min(requested_usd, free, liquidity_usd * Decimal("0.02"))
    if token_exposure_usd + size > max_token_exposure_usd:
        size = max(max_token_exposure_usd - token_exposure_usd, Decimal("0"))
    if portfolio_exposure_usd + size > max_portfolio_exposure_usd:
        size = max(max_portfolio_exposure_usd - portfolio_exposure_usd, Decimal("0"))
    if size <= 0:
        return {"allocated_usd": None, "reason": "exposure_limit"}
    if size > free:
        return {"allocated_usd": None, "reason": "reservation_conflict"}
    return {
        "allocated_usd": str(size.quantize(Decimal("0.00000001"))),
        "reason": None,
        "reserved_usd": str(reserved_usd),
        "free_usd": str(free),
        "reinvestment": False,
        "uses_reserved_capital": False,
    }
