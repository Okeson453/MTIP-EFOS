"""Isolated signer engine. Loads keys only in the signer process."""

from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.config import Settings
from mtip.core.errors import SigningIsolationError
from mtip.core.time import utcnow
from mtip.db.models.infra import SigningKeyRef
from mtip.db.models.risk import SigningAttempt
from mtip.mle.adapters.evm import is_preparatory_evm_payload
from mtip.rme.persist import RmeStore
from mtip.security.signing import FORBIDDEN_SECRET_MARKERS
from mtip.signer.keccak import keccak256
from mtip.signer.keystore import EnvKeyStore
from mtip.signer.primitives import sign_evm_raw, sign_solana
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
        )
        existing = await self.store.signing_attempt(intent.idempotency_key)
        if existing is not None:
            return _attempt_payload(existing, duplicate=True)
        mode, _config = await self.store.ensure_defaults(self.settings)
        authorization = await self.store.load_authorization(intent.authorization_token)
        replayed = await self._nonce_seen(intent.nonce)
        key_ref = await self.session.scalar(
            select(SigningKeyRef).where(SigningKeyRef.key_id == intent.key_id)
        )
        simulation = await self.simulator.simulate(
            chain_slug=intent.chain_slug,
            unsigned_payload=intent.unsigned_payload,
            simulation_payload=_optional_str(payload.get("simulation_payload")),
        )
        validation = validate_pre_sign(
            intent=intent,
            mode=mode,
            authorization=authorization,
            duplicate=False,
            replayed_nonce=replayed,
            simulation=simulation,
            key_purpose=key_ref.purpose if key_ref is not None else None,
        )
        if not validation.ok:
            attempt = await self.store.record_signing_attempt(
                authorization_id=authorization.id if authorization is not None else None,
                chain_slug=intent.chain_slug or "unknown",
                key_id=intent.key_id or "unknown",
                payload_hash=intent.payload_hash or hashlib.sha256(b"").hexdigest(),
                idempotency_key=intent.idempotency_key or f"rejected:{intent.nonce or 'missing'}",
                nonce=intent.nonce or "missing",
                status="rejected",
                signature=None,
                reason=validation.reason,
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
                payload_hash=intent.payload_hash,
                idempotency_key=intent.idempotency_key,
                nonce=intent.nonce,
                status="failed",
                signature=None,
                reason=exc.message,
            )
            await self.session.commit()
            return _attempt_payload(attempt, duplicate=False)

        if authorization is not None and not is_preparatory_evm_payload(intent.unsigned_payload):
            authorization.status = "consumed"
            authorization.consumed_at = utcnow()
        attempt = await self.store.record_signing_attempt(
            authorization_id=authorization.id if authorization is not None else None,
            chain_slug=intent.chain_slug,
            key_id=intent.key_id,
            payload_hash=intent.payload_hash,
            idempotency_key=intent.idempotency_key,
            nonce=intent.nonce,
            status="signed",
            signature=signature,
            reason="signed_not_broadcast",
        )
        await self.session.commit()
        return _attempt_payload(attempt, duplicate=False)

    def _sign_bytes(self, intent: SignIntent) -> str:
        message = _message_bytes(intent)
        family = "solana" if intent.chain_slug == "solana" else "evm"
        if family == "solana":
            secret = self.keystore.load_solana()
            return sign_solana(_solana_message(intent, message), secret).hex()
        secret = self.keystore.load_evm()
        return sign_evm_raw(keccak256(message), secret).hex()

    async def _nonce_seen(self, nonce: str) -> bool:
        if not nonce:
            return False
        row = await self.session.scalar(select(SigningAttempt).where(SigningAttempt.nonce == nonce))
        return row is not None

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


def _solana_message(intent: SignIntent, fallback: bytes) -> bytes:
    payload = intent.unsigned_payload
    if not payload:
        return fallback
    try:
        import base64

        from mtip.mle.solana_tx import decode_transaction, message_bytes

        raw = decode_transaction(payload)
        return message_bytes(raw)
    except Exception:  # noqa: BLE001
        try:
            import base64

            return base64.b64decode(payload, validate=True)
        except Exception:  # noqa: BLE001
            return fallback


def _message_bytes(intent: SignIntent) -> bytes:
    if intent.unsigned_payload:
        try:
            return bytes.fromhex(
                intent.unsigned_payload[2:]
                if intent.unsigned_payload.startswith("0x")
                else intent.unsigned_payload
            )
        except ValueError:
            return intent.unsigned_payload.encode("utf-8")
    if intent.payload_hash:
        try:
            return bytes.fromhex(intent.payload_hash)
        except ValueError:
            return intent.payload_hash.encode("utf-8")
    raise SigningIsolationError("unsigned payload or payload hash is required")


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
    }
