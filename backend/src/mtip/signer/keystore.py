"""Env-isolated encrypted key store. Never logs or returns raw secrets to callers."""

from __future__ import annotations

import os
from dataclasses import dataclass

from cryptography.fernet import Fernet, InvalidToken

from mtip.core.errors import SigningIsolationError

SOLANA_ENV = "MTIP_SIGNER_SOLANA_KEY"
EVM_ENV = "MTIP_SIGNER_EVM_KEY"
KEYSTORE_SECRET_ENV = "MTIP_SIGNER_KEYSTORE_SECRET"  # noqa: S105


@dataclass(frozen=True, slots=True)
class KeyReadiness:
    solana_configured: bool
    evm_configured: bool

    @property
    def ready(self) -> bool:
        return self.solana_configured or self.evm_configured

    def as_dict(self) -> dict[str, object]:
        return {
            "ready": self.ready,
            "solana_configured": self.solana_configured,
            "evm_configured": self.evm_configured,
            "keys_exposed": False,
        }


class EnvKeyStore:
    """Loads signer secrets only inside the isolated signer process."""

    def __init__(self, environ: dict[str, str] | None = None) -> None:
        self._environ = environ if environ is not None else dict(os.environ)

    def readiness(self) -> KeyReadiness:
        return KeyReadiness(
            solana_configured=self._has_material(SOLANA_ENV),
            evm_configured=self._has_material(EVM_ENV),
        )

    def load_solana(self) -> bytes:
        return self._load(SOLANA_ENV, expected_lengths=(32, 64))

    def load_evm(self) -> bytes:
        return self._load(EVM_ENV, expected_lengths=(32,))

    def public_status(self) -> dict[str, object]:
        status = self.readiness().as_dict()
        status["solana_public_key"] = None
        status["evm_public_key"] = None
        if self.readiness().solana_configured:
            from mtip.signer.primitives import solana_public_key

            status["solana_public_key"] = solana_public_key(self.load_solana()).hex()
        if self.readiness().evm_configured:
            from mtip.signer.primitives import evm_public_key

            status["evm_public_key"] = evm_public_key(self.load_evm()).hex()
        return status

    def _has_material(self, name: str) -> bool:
        value = self._environ.get(name, "").strip()
        return bool(value)

    def _load(self, name: str, *, expected_lengths: tuple[int, ...]) -> bytes:
        raw = self._environ.get(name, "").strip()
        if not raw:
            raise SigningIsolationError(f"{name} is not configured; signer is fail-closed")
        material = self._decrypt_if_needed(raw)
        secret = _decode_secret(material)
        if len(secret) not in expected_lengths:
            raise SigningIsolationError("configured signer key has an unexpected length")
        return secret

    def _decrypt_if_needed(self, value: str) -> str:
        if not value.startswith("enc:"):
            return value
        secret = self._environ.get(KEYSTORE_SECRET_ENV, "").strip()
        if not secret:
            raise SigningIsolationError("encrypted signer key requires MTIP_SIGNER_KEYSTORE_SECRET")
        try:
            return Fernet(secret.encode("utf-8")).decrypt(value[4:].encode("utf-8")).decode("utf-8")
        except (InvalidToken, ValueError) as exc:
            raise SigningIsolationError("encrypted signer key could not be decrypted") from exc


def _decode_secret(value: str) -> bytes:
    cleaned = value[2:] if value.startswith("0x") else value
    try:
        return bytes.fromhex(cleaned)
    except ValueError as exc:
        raise SigningIsolationError("signer key must be hex-encoded") from exc
