"""Isolated signing boundary.

Private keys and seed phrases must never enter this API process's AI, agent,
or Grok layers. Actual signing is performed only by the isolated signer process.
"""

from __future__ import annotations

from dataclasses import dataclass

from mtip.config import Settings
from mtip.core.errors import SigningIsolationError

FORBIDDEN_SECRET_MARKERS = (
    "private_key",
    "secret_key_bytes",
    "seed_phrase",
    "mnemonic",
    "raw_key",
)


@dataclass(frozen=True, slots=True)
class SigningRequest:
    """A request the isolated signer may later fulfill. Contains no key material."""

    chain_slug: str
    key_id: str
    unsigned_payload_hash: str
    correlation_id: str


class IsolatedSigner:
    """API-process signer facade. Refuses to load or return private material."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @property
    def enabled(self) -> bool:
        return self._settings.signer_enabled

    def assert_no_key_material(self, payload: dict[str, object]) -> None:
        lowered = {str(key).lower() for key in payload}
        for marker in FORBIDDEN_SECRET_MARKERS:
            if marker in lowered:
                raise SigningIsolationError(
                    "signing payloads must not contain private keys or seed phrases"
                )

    async def sign(self, request: SigningRequest) -> str:
        self.assert_no_key_material(
            {
                "chain_slug": request.chain_slug,
                "key_id": request.key_id,
                "unsigned_payload_hash": request.unsigned_payload_hash,
            }
        )
        if not self._settings.signer_enabled:
            raise SigningIsolationError("isolated signer is disabled; live signing is unavailable")
        raise SigningIsolationError(
            "signing is performed only by the isolated signer process; "
            "the API never loads private keys"
        )


def ai_layer_forbidden_modules() -> tuple[str, ...]:
    """Modules that AI/agent code must never import."""
    return ("mtip.security.signing", "mtip.signer.keystore", "mtip.signer.engine")
