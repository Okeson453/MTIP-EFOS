"""Live execution gate. Every missing condition keeps broadcasting blocked."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class LiveGate:
    allowed: bool
    reasons: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {"allowed": self.allowed, "reasons": list(self.reasons)}


def evaluate_live_gate(
    *,
    mode: str,
    live_trading_enabled: bool,
    signer_enabled: bool,
    signer_ready: bool,
    emergency: bool | None = None,
) -> LiveGate:
    reasons: list[str] = []
    suspended = emergency if emergency is not None else mode == "emergency_suspension"
    if suspended or mode == "emergency_suspension":
        reasons.append("emergency_suspension_blocks_broadcast")
    if mode != "live":
        reasons.append("paper_mode_does_not_broadcast")
    if not live_trading_enabled:
        reasons.append("live_trading_disabled")
    if not signer_enabled:
        reasons.append("isolated_signer_disabled")
    if not signer_ready:
        reasons.append("isolated_signer_not_ready")
    return LiveGate(allowed=not reasons, reasons=tuple(reasons))
