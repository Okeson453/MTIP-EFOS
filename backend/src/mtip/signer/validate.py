"""Pre-signing deterministic validation. Agents cannot skip these checks."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from mtip.core.time import utcnow
from mtip.db.models.risk import OperationalModeState, RiskAuthorization
from mtip.signer.canonical import CanonicalPayloadError, payload_sha256
from mtip.signer.simulation import SimulationResult

ALLOWED_KEY_PURPOSES = frozenset({"trading", "emergency_exit"})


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
    proposal_id: str | None = None
    simulation_payload: str | None = None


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
    key_chain_slug: str | None = None,
    key_chain_id: UUID | None = None,
    key_address: str | None = None,
    key_status: str | None = None,
    loaded_key_address: str | None = None,
    proposal_side: str | None = None,
    proposal_size_usd: Decimal | None = None,
    proposal_present: bool = False,
    authorization_token_verified: bool | None = None,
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
    if authorization.consumed_at is not None:
        return ValidationResult(False, "rme_authorization_already_consumed")
    token_matches = (
        authorization.token == intent.authorization_token
        if authorization_token_verified is None
        else authorization_token_verified
    )
    if not token_matches:
        return ValidationResult(False, "rme_authorization_mismatch")
    if not authorization.proposal_id:
        return ValidationResult(False, "authorization_proposal_unbound")
    if not intent.proposal_id or str(authorization.proposal_id) != intent.proposal_id:
        return ValidationResult(False, "authorization_proposal_mismatch")
    if not proposal_present:
        return ValidationResult(False, "authorization_proposal_missing")
    if not authorization.chain_id:
        return ValidationResult(False, "authorization_chain_id_unbound")
    if key_chain_id is None or authorization.chain_id != key_chain_id:
        return ValidationResult(False, "authorization_chain_id_mismatch")
    if not authorization.chain_slug or authorization.chain_slug != intent.chain_slug:
        return ValidationResult(False, "authorization_chain_mismatch")
    if not authorization.wallet_address:
        return ValidationResult(False, "authorization_wallet_unbound")
    if not authorization.key_reference or authorization.key_reference != intent.key_id:
        return ValidationResult(False, "authorization_key_reference_mismatch")
    if not authorization.transaction_intent or authorization.transaction_intent != "swap":
        return ValidationResult(False, "authorization_intent_unbound")
    if not authorization.side or proposal_side != authorization.side:
        return ValidationResult(False, "authorization_side_mismatch")
    if authorization.max_notional_usd is None or Decimal(authorization.max_notional_usd) <= 0:
        return ValidationResult(False, "authorization_notional_unbound")
    if proposal_size_usd is None or Decimal(proposal_size_usd) > Decimal(
        authorization.max_notional_usd
    ):
        return ValidationResult(False, "authorization_notional_exceeded")
    if intent.simulation_payload:
        return ValidationResult(False, "simulation_payload_substitute_rejected")
    try:
        computed = payload_sha256(intent.chain_slug, intent.unsigned_payload)
    except CanonicalPayloadError as exc:
        return ValidationResult(False, str(exc))
    if intent.payload_hash and intent.payload_hash != computed:
        return ValidationResult(False, "payload_hash_mismatch")
    if not authorization.payload_hash or authorization.payload_hash != computed:
        return ValidationResult(False, "authorization_payload_hash_mismatch")
    if not intent.idempotency_key:
        return ValidationResult(False, "idempotency_key_required")
    if duplicate:
        return ValidationResult(False, "duplicate_execution_blocked")
    if not intent.nonce:
        return ValidationResult(False, "nonce_required")
    if replayed_nonce:
        return ValidationResult(False, "replay_attack_blocked")
    if key_purpose is None or key_purpose not in ALLOWED_KEY_PURPOSES:
        return ValidationResult(False, "key_purpose_not_authorized_for_trading")
    if intent.purpose == "emergency_exit" and key_purpose not in {"trading", "emergency_exit"}:
        return ValidationResult(False, "key_purpose_not_authorized_for_trading")
    if key_status is not None and key_status != "active":
        return ValidationResult(False, "signing_key_inactive")
    if key_chain_slug is not None and key_chain_slug != intent.chain_slug:
        return ValidationResult(False, "signing_key_chain_mismatch")
    if key_address and authorization.wallet_address:
        if key_address.lower() != authorization.wallet_address.lower():
            return ValidationResult(False, "signing_key_wallet_mismatch")
    if loaded_key_address is None:
        return ValidationResult(False, "loaded_key_address_unverified")
    if authorization.wallet_address.lower() != loaded_key_address.lower():
        return ValidationResult(False, "loaded_key_does_not_match_authorization")
    if key_address and loaded_key_address.lower() != key_address.lower():
        return ValidationResult(False, "loaded_key_does_not_match_key_reference")
    if not simulation.ok:
        return ValidationResult(False, simulation.reason)
    return ValidationResult(True, "pre_sign_validation_passed")
