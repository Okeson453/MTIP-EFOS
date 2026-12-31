"""EOIU Phase 9 tournament promotion, walk-forward, and degradation."""

from __future__ import annotations

from mtip.mse.tournament import (
    degradation,
    promotion_state,
    research_parameter_suggestion,
    walk_forward,
)


def _samples(hit: bool, count: int) -> list[dict[str, str]]:
    rows = []
    for index in range(count):
        rows.append(
            {
                "emitted_at": f"2026-03-01T00:{index:02d}:00+00:00",
                "follow_through": "0.05" if hit else "-0.04",
            }
        )
    return rows


def test_insufficient_sample_cannot_promote_or_optimize() -> None:
    walk = walk_forward(_samples(True, 5))
    assert walk["passed"] is False
    promotion = promotion_state(
        evaluation_state="insufficient_sample",
        walk_passed=False,
        degraded=False,
        risk_limits_unchanged=True,
    )
    assert promotion["stage"] == "research"
    assert promotion["paper_eligible"] is False
    assert promotion["live_authorized"] is False
    suggestion = research_parameter_suggestion(_samples(True, 5))
    assert suggestion["applied"] is False
    assert suggestion["available"] is False
    researched = research_parameter_suggestion(_samples(True, 36))
    assert researched["applied"] is False
    assert researched["available"] is True
    assert researched["observed_hit_rate"] == "1.0000"


def test_validated_walk_forward_can_become_paper_eligible_only() -> None:
    samples = _samples(True, 36)
    walk = walk_forward(samples)
    assert walk["passed"] is True
    promotion = promotion_state(
        evaluation_state="validated",
        walk_passed=True,
        degraded=False,
        risk_limits_unchanged=True,
    )
    assert promotion["stage"] == "paper_eligible"
    assert promotion["live_eligible"] is False
    assert promotion["live_authorized"] is False


def test_degraded_strategy_is_suspended_and_cannot_rewrite_limits() -> None:
    samples = _samples(True, 24)
    for index, row in enumerate(_samples(False, 12)):
        row["emitted_at"] = f"2026-03-01T01:{index:02d}:00+00:00"
        samples.append(row)
    walk = walk_forward(samples)
    decay = degradation(evaluation_state="validated", walk=walk)
    assert decay["degraded"] is True
    promotion = promotion_state(
        evaluation_state="validated",
        walk_passed=bool(walk["passed"]),
        degraded=True,
        risk_limits_unchanged=False,
    )
    assert promotion["stage"] == "suspended"
    assert promotion["paper_eligible"] is False
