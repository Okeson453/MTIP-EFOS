"""Shared MCIE status values. Unverified properties never count as safe."""

from __future__ import annotations

from typing import Any, Literal

CheckStatus = Literal["verified", "unverified", "unknown", "not_applicable"]
Verdict = Literal["pass", "reject", "quarantine"]

VERIFIED: CheckStatus = "verified"
UNVERIFIED: CheckStatus = "unverified"
UNKNOWN: CheckStatus = "unknown"
NOT_APPLICABLE: CheckStatus = "not_applicable"


def check(
    *,
    status: CheckStatus,
    passed: bool | None,
    source: str,
    evidence: dict[str, Any] | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    return {
        "status": status,
        "passed": passed,
        "source": source,
        "reason": reason,
        "evidence": evidence or {},
    }


def unverified(source: str, reason: str, evidence: dict[str, Any] | None = None) -> dict[str, Any]:
    return check(
        status=UNVERIFIED,
        passed=None,
        source=source,
        evidence=evidence,
        reason=reason,
    )
