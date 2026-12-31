"""Isolated signer engine. Loads keys only in the signer process."""

from __future__ import annotations

import hashlib
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.config import Settings
from mtip.core.errors import SigningIsolationError
from mtip.core.time import utcnow
from mtip.db.models.chains import Chain
from mtip.db.models.infra import SigningKeyRef
from mtip.db.models.market import Token
from mtip.db.models.risk import RiskAuthorization, SigningAttempt
from mtip.db.models.trading import TradeProposal
from mtip.mle.solana_tx import b58encode
from mtip.rme.persist import RmeStore
from mtip.security.alerts import raise_security_alert
from mtip.security.audit import record_audit_event
from mtip.security.authorization_tokens import (
    authorization_token_digest,
    authorization_token_matches,
)
from mtip.security.signing import FORBIDDEN_SECRET_MARKERS
from mtip.signer.canonical import CanonicalPayloadError, canonical_unsigned_bytes, payload_sha256
from mtip.signer.intent import validate_transaction_intent
from mtip.signer.keccak import keccak256
from mtip.signer.keystore import EnvKeyStore
from mtip.signer.primitives import evm_public_key, sign_evm_raw, sign_solana, solana_public_key
from mtip.signer.simulation import RpcSimulator, Simulator
from mtip.signer.validate import SignIntent, validate_pre_sign


class SignerEngine:
    def __init__(
        self,
        settings: Settings,
        session: AsyncSession,
        *,
        keystore: EnvKeyStore | None = None,
        simulator: Simulator | None = None,
    ) -> None:
        self.settings = settings
        self.session = session
        self.store = RmeStore(session)
        self.keystore = keystore or EnvKeyStore()
        self.simulator = simulator or RpcSimulator(settings)

    def readiness(self) -> dict[str, Any]:
        keys = self.keystore.readiness()
        enabled = self.settings.signer_enabled
        ready = enabled and keys.ready
        public = self.keystore.public_status() if ready else {}
        return {
            "enabled": enabled,
            "ready": ready,
            "status": "ready" if ready else "not_ready",
            "reason": None
            if ready
            else (
                "isolated signer is disabled" if not enabled else "no live signer key is configured"
            ),
            "keys": keys.as_dict(),
            "solana_public_key": public.get("solana_public_key"),
            "evm_public_key": public.get("evm_public_key"),
            "broadcasts_mainnet": False,
        }

    async def sign(self, payload: dict[str, Any]) -> dict[str, Any]:
        self._assert_no_key_material(payload)
        if not self.settings.signer_enabled:
            raise SigningIsolationError("isolated signer is disabled; live signing is unavailable")
        intent = SignIntent(
            chain_slug=str(payload.get("chain_slug") or ""),
            key_id=str(payload.get("key_id") or ""),
            payload_hash=str(payload.get("payload_hash") or ""),
            unsigned_payload=_optional_str(payload.get("unsigned_payload")),
            authorization_token=str(payload.get("authorization_token") or ""),
            idempotency_key=str(payload.get("idempotency_key") or ""),
            nonce=str(payload.get("nonce") or ""),
            purpose=str(payload.get("purpose") or "trading"),
            withdrawal=bool(payload.get("withdrawal")),
            treasury=bool(payload.get("treasury")),
            proposal_id=_optional_str(payload.get("proposal_id")),
            simulation_payload=_optional_str(payload.get("simulation_payload")),
        )
        existing = await self.store.signing_attempt(intent.idempotency_key)
        if existing is not None:
            requested_hash = _safe_payload_hash(intent) or intent.payload_hash
            if requested_hash and existing.payload_hash != requested_hash:
                raise SigningIsolationError("idempotent signing replay payload mismatch")
            return _attempt_payload(existing, duplicate=True)
        mode, _config = await self.store.ensure_defaults(self.settings)
        authorization = await self._lock_authorization(intent.authorization_token)
        replayed = await self._nonce_seen(intent.nonce)
        key_ref = await self.session.scalar(
            select(SigningKeyRef).where(SigningKeyRef.key_id == intent.key_id)
        )
        key_chain_slug = None
        if key_ref is not None:
            chain = await self.session.get(Chain, key_ref.chain_id)
            key_chain_slug = chain.slug if chain is not None else None
        proposal = None
        token_address = None
        if authorization is not None and authorization.proposal_id is not None:
            proposal = await self.session.get(TradeProposal, authorization.proposal_id)
            if proposal is not None:
                token = await self.session.get(Token, proposal.token_id)
                token_address = token.address if token is not None else None
        loaded_address = self._loaded_key_address(intent.chain_slug)
        computed_hash = _safe_payload_hash(intent)
        simulation = await self.simulator.simulate(
            chain_slug=intent.chain_slug,
            unsigned_payload=intent.unsigned_payload,
            simulation_payload=intent.simulation_payload,
        )
        validation = validate_pre_sign(
            intent=intent,
            mode=mode,
            authorization=authorization,
            duplicate=False,
            replayed_nonce=replayed,
            simulation=simulation,
            key_purpose=key_ref.purpose if key_ref is not None else None,
            key_chain_slug=key_chain_slug,
            key_chain_id=key_ref.chain_id if key_ref is not None else None,
            key_address=key_ref.public_address if key_ref is not None else None,
            key_status=key_ref.status if key_ref is not None else None,
            loaded_key_address=loaded_address,
            proposal_side=proposal.side if proposal is not None else None,
            proposal_size_usd=proposal.size_usd if proposal is not None else None,
            proposal_present=proposal is not None,
            authorization_token_verified=(
                authorization is not None
                and authorization_token_matches(
                    self.settings, authorization, intent.authorization_token
                )
            ),
        )
        if validation.ok:
            intent_check = validate_transaction_intent(
                chain_slug=intent.chain_slug,
                unsigned_payload=intent.unsigned_payload,
                wallet_address=authorization.wallet_address if authorization is not None else None,
                token_address=token_address,
                side=proposal.side if proposal is not None else None,
            )
            if not intent_check.ok:
                validation = type(validation)(False, intent_check.reason)
        if not validation.ok:
            await raise_security_alert(
                self.session,
                event_type="unauthorized_or_invalid_signing",
                title="Signing request rejected",
                body=f"Signer rejected a request: {validation.reason}.",
                severity="critical",
                evidence={
                    "reason": validation.reason,
                    "chain_slug": intent.chain_slug,
                    "key_id": intent.key_id,
                    "proposal_id": intent.proposal_id,
                },
                dedupe_key=f"signer.reject:{intent.nonce or intent.idempotency_key}"[:128],
            )
            attempt = await self.store.record_signing_attempt(
                authorization_id=authorization.id if authorization is not None else None,
                chain_slug=intent.chain_slug or "unknown",
                key_id=intent.key_id or "unknown",
                payload_hash=(
                    computed_hash or intent.payload_hash or hashlib.sha256(b"").hexdigest()
                ),
                idempotency_key=intent.idempotency_key or f"rejected:{intent.nonce or 'missing'}",
                nonce=intent.nonce or "missing",
                status="rejected",
                signature=None,
                reason=validation.reason,
                proposal_id=authorization.proposal_id if authorization is not None else None,
                simulation_result={"ok": simulation.ok, "reason": simulation.reason},
            )
            await self._audit_sign(
                authorization=authorization,
                intent=intent,
                payload_hash=attempt.payload_hash,
                simulation=simulation,
                status="rejected",
                tx_hash=None,
            )
            await self.session.commit()
            return _attempt_payload(attempt, duplicate=False)

        fresh_hash = _safe_payload_hash(intent)
        if (
            fresh_hash is None
            or authorization is None
            or fresh_hash != computed_hash
            or fresh_hash != authorization.payload_hash
        ):
            attempt = await self.store.record_signing_attempt(
                authorization_id=authorization.id if authorization is not None else None,
                chain_slug=intent.chain_slug,
                key_id=intent.key_id,
                payload_hash=fresh_hash or computed_hash or intent.payload_hash,
                idempotency_key=intent.idempotency_key,
                nonce=intent.nonce,
                status="rejected",
                signature=None,
                reason="payload_hash_mismatch",
                proposal_id=authorization.proposal_id if authorization is not None else None,
                simulation_result={"ok": simulation.ok, "reason": simulation.reason},
            )
            await self.session.commit()
            return _attempt_payload(attempt, duplicate=False)

        try:
            signature = self._sign_bytes(intent)
        except SigningIsolationError as exc:
            attempt = await self.store.record_signing_attempt(
                authorization_id=authorization.id if authorization is not None else None,
                chain_slug=intent.chain_slug,
                key_id=intent.key_id,
                payload_hash=computed_hash or intent.payload_hash,
                idempotency_key=intent.idempotency_key,
                nonce=intent.nonce,
                status="failed",
                signature=None,
                reason=exc.message,
                proposal_id=authorization.proposal_id if authorization is not None else None,
                simulation_result={"ok": simulation.ok, "reason": simulation.reason},
            )
            await self.session.commit()
            return _attempt_payload(attempt, duplicate=False)

        consumed = False
        from mtip.signer.intent import classify_payload_step

        preparatory = classify_payload_step(intent.chain_slug, intent.unsigned_payload) == (
            "preparatory"
        )
        if authorization is not None and preparatory:
            authorization.payload_step = "preparatory"
        if authorization is not None and not preparatory:
            consumed = await self._consume_authorization(authorization.id)
            if not consumed:
                attempt = await self.store.record_signing_attempt(
                    authorization_id=authorization.id,
                    chain_slug=intent.chain_slug,
                    key_id=intent.key_id,
                    payload_hash=computed_hash or intent.payload_hash,
                    idempotency_key=intent.idempotency_key,
                    nonce=intent.nonce,
                    status="rejected",
                    signature=None,
                    reason="rme_authorization_already_consumed",
                    proposal_id=authorization.proposal_id,
                    simulation_result={"ok": simulation.ok, "reason": simulation.reason},
                )
                await self.session.commit()
                return _attempt_payload(attempt, duplicate=False)
        attempt = await self.store.record_signing_attempt(
            authorization_id=authorization.id if authorization is not None else None,
            chain_slug=intent.chain_slug,
            key_id=intent.key_id,
            payload_hash=computed_hash or intent.payload_hash,
            idempotency_key=intent.idempotency_key,
            nonce=intent.nonce,
            status="signed",
            signature=signature,
            reason="signed_not_broadcast",
            proposal_id=authorization.proposal_id if authorization is not None else None,
            simulation_result={"ok": simulation.ok, "reason": simulation.reason},
        )
        await self._audit_sign(
            authorization=authorization,
            intent=intent,
            payload_hash=attempt.payload_hash,
            simulation=simulation,
            status="signed",
            tx_hash=None,
        )
        await self.session.commit()
        return _attempt_payload(attempt, duplicate=False)

    async def _lock_authorization(self, token: str) -> RiskAuthorization | None:
        if not token:
            return None
        digest = authorization_token_digest(self.settings, token)
        row = await self.session.scalar(
            select(RiskAuthorization).where(RiskAuthorization.token == digest).with_for_update()
        )
        if row is not None:
            return row
        return await self.session.scalar(
            select(RiskAuthorization).where(RiskAuthorization.token == token).with_for_update()
        )

    async def _consume_authorization(self, authorization_id: UUID) -> bool:
        result = await self.session.execute(
            update(RiskAuthorization)
            .where(
                RiskAuthorization.id == authorization_id,
                RiskAuthorization.consumed_at.is_(None),
                RiskAuthorization.status == "issued",
            )
            .values(status="consumed", consumed_at=utcnow())
        )
        return bool(getattr(result, "rowcount", 0))

    def _loaded_key_address(self, chain_slug: str) -> str | None:
        try:
            if chain_slug == "solana":
                return b58encode(solana_public_key(self.keystore.load_solana()))
            public_key = evm_public_key(self.keystore.load_evm())
            raw = public_key[1:] if public_key.startswith(b"\x04") else public_key
            return "0x" + keccak256(raw)[-20:].hex()
        except SigningIsolationError:
            return None

    def _sign_bytes(self, intent: SignIntent) -> str:
        message = canonical_unsigned_bytes(intent.chain_slug, intent.unsigned_payload)
        if intent.chain_slug == "solana":
            secret = self.keystore.load_solana()
            from mtip.mle.solana_tx import decode_transaction, message_bytes

            decoded = decode_transaction(intent.unsigned_payload or "")
            return sign_solana(message_bytes(decoded), secret).hex()
        secret = self.keystore.load_evm()
        return sign_evm_raw(keccak256(message), secret).hex()

    async def _nonce_seen(self, nonce: str) -> bool:
        if not nonce:
            return False
        row = await self.session.scalar(
            select(SigningAttempt).where(SigningAttempt.nonce == nonce).with_for_update()
        )
        return row is not None

    async def _audit_sign(
        self,
        *,
        authorization: RiskAuthorization | None,
        intent: SignIntent,
        payload_hash: str,
        simulation: Any,
        status: str,
        tx_hash: str | None,
    ) -> None:
        await record_audit_event(
            self.session,
            actor="isolated-signer",
            action="signer.sign",
            resource_type="risk_authorization",
            resource_id=str(authorization.id) if authorization is not None else None,
            payload={
                "proposal_id": (
                    str(authorization.proposal_id) if authorization is not None else None
                ),
                "authorization_id": str(authorization.id) if authorization is not None else None,
                "key_reference": intent.key_id,
                "payload_hash": payload_hash,
                "simulation_ok": bool(getattr(simulation, "ok", False)),
                "simulation_reason": getattr(simulation, "reason", None),
                "tx_hash": tx_hash,
                "status": status,
                "chain_slug": intent.chain_slug,
            },
        )

    def _assert_no_key_material(self, payload: dict[str, Any]) -> None:
        lowered = {str(key).lower() for key in payload}
        for marker in FORBIDDEN_SECRET_MARKERS:
            if marker in lowered:
                raise SigningIsolationError(
                    "signing payloads must not contain private keys or seed phrases"
                )


def _optional_str(value: object) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text or None


def _safe_payload_hash(intent: SignIntent) -> str | None:
    try:
        return payload_sha256(intent.chain_slug, intent.unsigned_payload)
    except CanonicalPayloadError:
        return None


def _attempt_payload(attempt: SigningAttempt, *, duplicate: bool) -> dict[str, Any]:
    return {
        "id": str(attempt.id),
        "status": attempt.status,
        "signature": attempt.signature,
        "reason": attempt.reason,
        "broadcast": False,
        "duplicate": duplicate,
        "chain_slug": attempt.chain_slug,
        "key_id": attempt.key_id,
        "payload_hash": attempt.payload_hash,
        "proposal_id": str(attempt.proposal_id) if attempt.proposal_id else None,
    }
