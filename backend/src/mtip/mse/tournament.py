"""StrategyTournament. Promotion never rewrites risk limits or authorizes live trading."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from mtip.mse.comparison import summarize_follow_through
from mtip.mse.types import MIN_OOS_SAMPLE, MIN_SAMPLE_SIZE

DEGRADATION_HIT_RATE = Decimal("0.40")
DEGRADATION_DROP = Decimal("0.20")


def walk_forward(samples: list[dict[str, Any]]) -> dict[str, Any]:
    ordered = sorted(samples, key=lambda item: str(item.get("emitted_at") or ""))
    if len(ordered) < MIN_SAMPLE_SIZE:
        return {
            "passed": False,
            "state": "insufficient_sample",
            "windows": [],
            "reason": "walk_forward_sample_too_small",
        }
    width = max(MIN_OOS_SAMPLE, len(ordered) // 3)
    windows = []
    for start in range(0, len(ordered) - width + 1, width):
        chunk = ordered[start : start + width]
        summary = summarize_follow_through(chunk)
        windows.append(summary)
    if len(windows) < 2:
        return {
            "passed": False,
            "state": "insufficient_sample",
            "windows": windows,
            "reason": "walk_forward_windows_incomplete",
        }
    later = windows[-1].get("hit_rate")
    earlier = windows[0].get("hit_rate")
    passed = later is not None and Decimal(str(later)) >= DEGRADATION_HIT_RATE
    return {
        "passed": passed,
        "state": "validated" if passed else "failed",
        "windows": windows,
        "earlier_hit_rate": earlier,
        "later_hit_rate": later,
        "reason": None if passed else "walk_forward_later_window_below_floor",
    }


def degradation(
    *,
    evaluation_state: str,
    walk: dict[str, Any],
) -> dict[str, Any]:
    if evaluation_state != "validated" or walk.get("state") == "insufficient_sample":
        return {"degraded": False, "reason": None}
    earlier = walk.get("earlier_hit_rate")
    later = walk.get("later_hit_rate")
    if later is None:
        return {"degraded": False, "reason": "later_window_unverified"}
    later_rate = Decimal(str(later))
    dropped = earlier is not None and Decimal(str(earlier)) - later_rate >= DEGRADATION_DROP
    degraded = later_rate < DEGRADATION_HIT_RATE or dropped
    return {
        "degraded": degraded,
        "reason": "strategy_degraded" if degraded else None,
    }


def promotion_state(
    *,
    evaluation_state: str,
    walk_passed: bool,
    degraded: bool,
    risk_limits_unchanged: bool,
) -> dict[str, Any]:
    if degraded:
        return {
            "stage": "suspended",
            "paper_eligible": False,
            "live_eligible": False,
            "live_authorized": False,
            "reason": "strategy_degraded",
        }
    if evaluation_state != "validated" or not walk_passed:
        return {
            "stage": "research",
            "paper_eligible": False,
            "live_eligible": False,
            "live_authorized": False,
            "reason": "statistical_requirements_unmet",
        }
    if not risk_limits_unchanged:
        return {
            "stage": "blocked",
            "paper_eligible": False,
            "live_eligible": False,
            "live_authorized": False,
            "reason": "strategy_risk_limits_changed",
        }
    return {
        "stage": "paper_eligible",
        "paper_eligible": True,
        "live_eligible": False,
        "live_authorized": False,
        "reason": "live_promotion_requires_explicit_authorization",
    }


def research_parameter_suggestion(samples: list[dict[str, Any]]) -> dict[str, Any]:
    """Record a research-only suggestion. Tournament never applies parameter changes."""
    if len(samples) < MIN_SAMPLE_SIZE:
        return {
            "applied": False,
            "available": False,
            "reason": "parameter_optimization_sample_too_small",
        }
    follow = []
    for sample in samples:
        raw = sample.get("follow_through")
        if raw in {None, ""}:
            continue
        follow.append(Decimal(str(raw)))
    if not follow:
        return {
            "applied": False,
            "available": False,
            "reason": "follow_through_unverified",
        }
    wins = [item for item in follow if item > 0]
    hit_rate = (Decimal(len(wins)) / Decimal(len(follow))).quantize(Decimal("0.0001"))
    return {
        "applied": False,
        "available": True,
        "reason": "optimization_is_research_only",
        "observed_hit_rate": str(hit_rate),
        "suggested_min_follow_through": "0.00" if hit_rate >= Decimal("0.50") else "0.02",
        "note": "Suggested parameters are not written to strategy risk limits.",
    }
