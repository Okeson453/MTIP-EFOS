"""Fail-closed screening. Unverified required checks cannot produce PASS."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from mtip.mcie.types import NOT_APPLICABLE, VERIFIED


@dataclass(frozen=True, slots=True)
class ScreeningThresholds:
    top10_holder_max_pct: Decimal
    min_volume_60m_usd: Decimal
    require_mint_revoked: bool = True
    require_freeze_revoked: bool = True
    require_lp_lock_or_burn: bool = True
    require_developer_check: bool = True
    require_bundled_evaluation: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {
            "top10_holder_max_pct": str(self.top10_holder_max_pct),
            "min_volume_60m_usd": str(self.min_volume_60m_usd),
            "require_mint_revoked": self.require_mint_revoked,
            "require_freeze_revoked": self.require_freeze_revoked,
            "require_lp_lock_or_burn": self.require_lp_lock_or_burn,
            "require_developer_check": self.require_developer_check,
            "require_bundled_evaluation": self.require_bundled_evaluation,
        }


def _gate(
    name: str,
    result: dict[str, Any] | None,
    *,
    required: bool,
    reasons: list[str],
    unverified: list[str],
    failed: list[str],
) -> None:
    if not required:
        return
    if not isinstance(result, dict):
        unverified.append(name)
        reasons.append(f"{name} was not assessed.")
        return
    status = result.get("status")
    if status == NOT_APPLICABLE:
        return
    if status != VERIFIED:
        unverified.append(name)
        reasons.append(result.get("reason") or f"{name} is {status or 'unknown'}.")
        return
    if result.get("passed") is True:
        return
    failed.append(name)
    reasons.append(result.get("reason") or f"{name} failed the screening gate.")


def screen_token(
    assessment: dict[str, Any],
    thresholds: ScreeningThresholds,
) -> dict[str, Any]:
    """Return PASS only when every required check is verified and within thresholds."""
    reasons: list[str] = []
    unverified: list[str] = []
    failed: list[str] = []
    raw_checks = assessment.get("checks")
    checks: dict[str, Any] = raw_checks if isinstance(raw_checks, dict) else {}

    def _check(name: str) -> dict[str, Any] | None:
        value = checks.get(name)
        return value if isinstance(value, dict) else None

    _gate(
        "mint_authority",
        _check("mint_authority"),
        required=thresholds.require_mint_revoked,
        reasons=reasons,
        unverified=unverified,
        failed=failed,
    )
    _gate(
        "freeze_authority",
        _check("freeze_authority"),
        required=thresholds.require_freeze_revoked,
        reasons=reasons,
        unverified=unverified,
        failed=failed,
    )
    _gate(
        "lp_lock_or_burn",
        _check("lp_lock_or_burn"),
        required=thresholds.require_lp_lock_or_burn,
        reasons=reasons,
        unverified=unverified,
        failed=failed,
    )
    _gate(
        "developer_history",
        _check("developer_history"),
        required=thresholds.require_developer_check,
        reasons=reasons,
        unverified=unverified,
        failed=failed,
    )
    _gate(
        "bundled_launch",
        _check("bundled_launch"),
        required=thresholds.require_bundled_evaluation,
        reasons=reasons,
        unverified=unverified,
        failed=failed,
    )
    for extra in (
        "sellability",
        "suspicious_permissions",
        "sniper_wallets",
        "wash_trading",
        "insider_allocation",
    ):
        _gate(
            extra,
            _check(extra),
            required=True,
            reasons=reasons,
            unverified=unverified,
            failed=failed,
        )

    holders = _check("holder_concentration")
    if holders is None or holders.get("status") != VERIFIED:
        unverified.append("holder_concentration")
        reasons.append(
            str(holders.get("reason") or "Holder concentration is unverified.")
            if holders is not None
            else "Holder concentration is unverified."
        )
    else:
        raw_holder_evidence = holders.get("evidence")
        evidence = raw_holder_evidence if isinstance(raw_holder_evidence, dict) else {}
        top10 = evidence.get("top10_pct_ex_infra")
        try:
            top10_pct = Decimal(str(top10))
        except Exception:
            unverified.append("holder_concentration")
            reasons.append("Top-10 holder share could not be parsed from verified evidence.")
        else:
            if top10_pct >= thresholds.top10_holder_max_pct:
                failed.append("holder_concentration")
                reasons.append(
                    f"Top 10 holders control {top10_pct} which is not below "
                    f"{thresholds.top10_holder_max_pct}."
                )

    volume = _check("volume_60m")
    if volume is None or volume.get("status") != VERIFIED:
        unverified.append("volume_60m")
        reasons.append(
            str(volume.get("reason") or "60-minute volume is unverified.")
            if volume is not None
            else "60-minute volume is unverified."
        )
    else:
        raw_volume_evidence = volume.get("evidence")
        evidence = raw_volume_evidence if isinstance(raw_volume_evidence, dict) else {}
        raw = evidence.get("volume_60m_usd")
        try:
            observed = Decimal(str(raw))
        except Exception:
            unverified.append("volume_60m")
            reasons.append("60-minute volume could not be parsed from verified evidence.")
        else:
            if observed < thresholds.min_volume_60m_usd:
                failed.append("volume_60m")
                reasons.append(
                    f"60-minute volume {observed} is below {thresholds.min_volume_60m_usd}."
                )

    if failed:
        verdict = "reject"
    elif unverified:
        verdict = "quarantine"
    else:
        verdict = "pass"
        reasons.append("All required screening checks were verified and within thresholds.")

    return {
        "verdict": verdict,
        "reasons": reasons,
        "failed": failed,
        "unverified": unverified,
        "thresholds": thresholds.as_dict(),
        "strict_pass": verdict == "pass",
    }
