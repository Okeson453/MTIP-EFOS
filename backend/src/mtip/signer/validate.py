"""Pre-signing deterministic validation. Agents cannot skip these checks."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from mtip.core.time import utcnow
from mtip.db.models.risk import OperationalModeState, RiskAuthorization
from mtip.signer.simulation import SimulationResult


@dataclass(frozen=True, slots=True)
class SignIntent:
    chain_slug: str
    key_id: str
    payload_hash: str
    unsigned_payload: str | None
    authorization_token: str
    idempotency_key: str
    nonce: str
    purpose: str
    withdrawal: bool
    treasury: bool


@dataclass(frozen=True, slots=True)
class ValidationResult:
    ok: bool
    reason: str


def validate_pre_sign(
    *,
    intent: SignIntent,
    mode: OperationalModeState | None,
    authorization: RiskAuthorization | None,
    duplicate: bool,
    replayed_nonce: bool,
    simulation: SimulationResult,
    key_purpose: str | None,
    now: datetime | None = None,
) -> ValidationResult:
    current = now or utcnow()
    if intent.withdrawal or intent.purpose == "withdrawal":
        return ValidationResult(False, "withdrawal_restricted")
    if intent.treasury or intent.purpose == "treasury":
        return ValidationResult(False, "treasury_separation_blocks_signing")
    if intent.purpose not in {"trading", "trade", "emergency_exit"}:
        return ValidationResult(False, "unsupported_signing_purpose")
    if mode is None:
        return ValidationResult(False, "operational_mode_unavailable")
    if mode.mode == "emergency_suspension":
        if intent.purpose != "emergency_exit":
            return ValidationResult(False, "emergency_suspension_blocks_signing")
    elif mode.mode != "live":
        return ValidationResult(False, "paper_mode_does_not_sign_chain_transactions")
    elif intent.purpose == "emergency_exit":
        return ValidationResult(False, "emergency_exit_requires_emergency_suspension")
    if authorization is None:
        return ValidationResult(False, "rme_authorization_missing")
    if authorization.status != "issued":
        return ValidationResult(False, "rme_authorization_not_issued")
    if authorization.expires_at <= current:
        return ValidationResult(False, "rme_authorization_expired")
    if authorization.token != intent.authorization_token:
        return ValidationResult(False, "rme_authorization_mismatch")
    if not intent.idempotency_key:
        return ValidationResult(False, "idempotency_key_required")
    if duplicate:
        return ValidationResult(False, "duplicate_execution_blocked")
    if not intent.nonce:
        return ValidationResult(False, "nonce_required")
    if replayed_nonce:
        return ValidationResult(False, "replay_attack_blocked")
    if key_purpose not in {None, "trading"}:
        return ValidationResult(False, "key_purpose_not_authorized_for_trading")
    if not simulation.ok:
        return ValidationResult(False, simulation.reason)
    return ValidationResult(True, "pre_sign_validation_passed")
