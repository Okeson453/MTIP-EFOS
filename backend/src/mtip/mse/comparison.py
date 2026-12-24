"""Strategy comparison with sample-size and out-of-sample guardrails."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from mtip.mse.types import FOLLOW_THROUGH_NOTE, MIN_OOS_SAMPLE, MIN_SAMPLE_SIZE, OOS_FRACTION


def _mean(values: list[Decimal]) -> Decimal | None:
    if not values:
        return None
    return sum(values, Decimal("0")) / Decimal(len(values))


def split_samples(
    samples: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    ordered = sorted(samples, key=lambda item: str(item.get("emitted_at") or ""))
    if not ordered:
        return [], []
    raw = int((Decimal(len(ordered)) * OOS_FRACTION).to_integral_value())
    oos_count = max(1, raw)
    if len(ordered) >= MIN_SAMPLE_SIZE:
        oos_count = max(MIN_OOS_SAMPLE, raw)
    if oos_count >= len(ordered):
        return ordered, []
    return ordered[:-oos_count], ordered[-oos_count:]


def summarize_follow_through(samples: list[dict[str, Any]]) -> dict[str, Any]:
    changes = [
        Decimal(str(item["follow_through"]))
        for item in samples
        if item.get("follow_through") is not None
    ]
    hits = [item for item in changes if item > 0]
    return {
        "sample_size": len(changes),
        "hit_rate": str(Decimal(len(hits)) / Decimal(len(changes))) if changes else None,
        "mean_follow_through": str(_mean(changes)) if changes else None,
        "metric_kind": "observed_follow_through",
        "realized_pnl": None,
    }


def evaluate_strategy_sample(samples: list[dict[str, Any]]) -> dict[str, Any]:
    in_sample, out_of_sample = split_samples(samples)
    in_summary = summarize_follow_through(in_sample)
    oos_summary = summarize_follow_through(out_of_sample)
    total = in_summary["sample_size"] + oos_summary["sample_size"]
    sufficient = total >= MIN_SAMPLE_SIZE and oos_summary["sample_size"] >= MIN_OOS_SAMPLE
    state = "validated" if sufficient else "insufficient_sample"
    confidence = None
    if state == "validated" and oos_summary["hit_rate"] is not None:
        confidence = Decimal("0.40") + Decimal("0.60") * Decimal(str(oos_summary["hit_rate"]))
        if confidence > 1:
            confidence = Decimal("1")
    elif total > 0:
        confidence = min(
            Decimal("0.35"),
            Decimal(total) / Decimal(MIN_SAMPLE_SIZE) * Decimal("0.35"),
        )
    return {
        "evaluation_state": state,
        "sample_size": total,
        "min_sample_size": MIN_SAMPLE_SIZE,
        "min_oos_sample": MIN_OOS_SAMPLE,
        "in_sample": in_summary,
        "out_of_sample": oos_summary,
        "confidence_score": str(confidence) if confidence is not None else None,
        "metric_kind": "observed_follow_through",
        "realized_pnl": None,
        "note": FOLLOW_THROUGH_NOTE,
        "rank_eligible": sufficient,
    }


def rank_strategies(evaluations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rank only validated strategies. Insufficient samples keep a null rank."""
    validated = [item for item in evaluations if item.get("evaluation_state") == "validated"]
    insufficient = [item for item in evaluations if item.get("evaluation_state") != "validated"]

    def _key(item: dict[str, Any]) -> tuple[Decimal, Decimal]:
        oos = item.get("out_of_sample") or {}
        hit = Decimal(str(oos.get("hit_rate") or "0"))
        mean = Decimal(str(oos.get("mean_follow_through") or "0"))
        return (hit, mean)

    ranked = sorted(validated, key=_key, reverse=True)
    output: list[dict[str, Any]] = []
    for index, item in enumerate(ranked, start=1):
        output.append({**item, "comparison_rank": index, "promotion": "validated_rank"})
    for item in insufficient:
        output.append(
            {
                **item,
                "comparison_rank": None,
                "promotion": "held_insufficient_sample",
            }
        )
    return output
