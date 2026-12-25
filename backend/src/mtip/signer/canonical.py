"""Canonical unsigned-transaction bytes and SHA-256 payload binding."""

from __future__ import annotations

import base64
import hashlib
import json
from typing import Any


class CanonicalPayloadError(ValueError):
    """Raised when an unsigned payload cannot be canonicalized."""


def canonical_unsigned_bytes(chain_slug: str, unsigned_payload: str | None) -> bytes:
    if not unsigned_payload:
        raise CanonicalPayloadError("unsigned_payload_required")
    text = unsigned_payload.strip()
    if chain_slug == "solana":
        return _solana_bytes(text)
    if chain_slug in {
        "ethereum",
        "bnb",
        "base",
        "arbitrum",
        "polygon",
        "avalanche",
        "optimism",
    }:
        return _evm_bytes(text)
    raise CanonicalPayloadError("canonicalization_unsupported_for_chain")


def payload_sha256(chain_slug: str, unsigned_payload: str | None) -> str:
    return hashlib.sha256(canonical_unsigned_bytes(chain_slug, unsigned_payload)).hexdigest()


def payloads_equal(left: str | None, right: str | None) -> bool:
    if left is None or right is None:
        return False
    return left == right


def _solana_bytes(payload: str) -> bytes:
    try:
        raw = base64.b64decode(payload, validate=True)
    except Exception as exc:  # noqa: BLE001
        raise CanonicalPayloadError("solana_unsigned_payload_must_be_base64") from exc
    if not raw:
        raise CanonicalPayloadError("solana_unsigned_payload_empty")
    return raw


def _evm_bytes(payload: str) -> bytes:
    text = payload[2:] if payload.startswith(("0x", "0X")) else payload
    if text.startswith("{"):
        try:
            parsed = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise CanonicalPayloadError("evm_unsigned_payload_invalid_json") from exc
        if not isinstance(parsed, dict):
            raise CanonicalPayloadError("evm_unsigned_payload_invalid_json")
        canonical = json.dumps(parsed, sort_keys=True, separators=(",", ":"))
        return canonical.encode("utf-8")
    try:
        raw = bytes.fromhex(text)
    except ValueError as exc:
        raise CanonicalPayloadError("evm_unsigned_payload_must_be_hex") from exc
    if not raw:
        raise CanonicalPayloadError("evm_unsigned_payload_empty")
    return raw


def mutation_targets(chain_slug: str, unsigned_payload: str) -> dict[str, Any]:
    """Describe mutable fields for negative tests without inventing a second payload."""
    raw = canonical_unsigned_bytes(chain_slug, unsigned_payload)
    return {"chain_slug": chain_slug, "length": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
