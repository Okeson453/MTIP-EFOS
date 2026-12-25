"""Audit remediation coverage for auth policy, capabilities, and secrets."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from mtip.api.auth_policy import is_public_http_path
from mtip.chains.capabilities import CAPABILITY_NAMES, capabilities_for, capability_matrix
from mtip.chains.registry import supported_chain_slugs
from mtip.config import Settings
from mtip.main import create_app
from mtip.security.apikeys import api_key_matches, generate_api_key, hash_api_key, scope_allows
from mtip.signer.canonical import CanonicalPayloadError, canonical_unsigned_bytes, payload_sha256


def test_public_allowlist_is_minimal() -> None:
    assert is_public_http_path("/health", environment="development")
    assert is_public_http_path("/ready", environment="production")
    assert is_public_http_path("/api/v1/auth/login", environment="production")
    assert is_public_http_path("/api/v1/auth/refresh", environment="production")
    assert is_public_http_path("/api/v1/auth/mfa/verify", environment="production")
    assert is_public_http_path("/docs", environment="development")
    assert not is_public_http_path("/docs", environment="production")
    assert not is_public_http_path("/api/v1/dashboard/status", environment="development")
    assert not is_public_http_path("/api/v1/rme/status", environment="development")
    assert not is_public_http_path("/api/v1/portfolio", environment="production")


def test_private_routes_are_not_marked_public() -> None:
    app = create_app()
    public = {
        "/health",
        "/ready",
        "/metrics",
        "/api/v1/auth/login",
        "/api/v1/auth/refresh",
        "/api/v1/auth/mfa/verify",
    }
    paths = sorted(app.openapi()["paths"])
    private = [path for path in paths if path.startswith("/api/") and path not in public]
    assert "/api/v1/system/status" in private
    assert "/api/v1/dashboard/status" in private
    assert "/api/v1/rme/status" in private
    assert all(not is_public_http_path(path, environment="production") for path in private)
    websocket_paths = []
    for route in app.routes:
        original = getattr(route, "original_router", None)
        routes = getattr(original, "routes", []) if original is not None else [route]
        for item in routes:
            path = getattr(item, "path", "")
            if str(path).endswith("/ws"):
                websocket_paths.append(path)
    assert "/api/v1/dashboard/ws" in websocket_paths
    assert "/api/v1/aal/ws" in websocket_paths
    assert not is_public_http_path("/api/v1/dashboard/ws", environment="production")
    assert not is_public_http_path("/api/v1/aal/ws", environment="production")


def test_built_adapters_expose_capability_flags() -> None:
    from mtip.chains.factory import build_adapters
    from mtip.config import Settings
    from mtip.providers.http import HttpProvider

    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
        secret_key="test-secret-key-not-for-production-use",
    )
    adapters = build_adapters(settings, HttpProvider(settings))
    assert set(adapters) == set(supported_chain_slugs())
    for slug, adapter in adapters.items():
        expected = capabilities_for(slug)
        assert adapter.capabilities.as_dict() == expected.as_dict()
        for name in CAPABILITY_NAMES:
            assert getattr(adapter, f"supports_{name}") is expected.supports(name)


def test_capability_matrix_covers_all_twelve_chains() -> None:
    matrix = capability_matrix()
    assert set(matrix) == set(supported_chain_slugs())
    assert len(matrix) == 12
    for name in CAPABILITY_NAMES:
        assert matrix["solana"][name] is True
        assert matrix["sui"][name] is False
        assert matrix["ethereum"][name] is (name != "wallet_history")
    assert capabilities_for("aptos").quote is False
    assert capabilities_for("solana").supports("signing") is True


def test_canonical_payload_hash_is_stable_and_rejects_bad_encoding() -> None:
    payload = "AQIDBA=="
    first = payload_sha256("solana", payload)
    second = payload_sha256("solana", payload)
    assert first == second
    assert len(first) == 64
    with pytest.raises(CanonicalPayloadError):
        canonical_unsigned_bytes("solana", "not-base64")
    evm = payload_sha256("ethereum", "0x02aabb")
    assert evm != first


def test_production_rejects_weak_signer_tokens() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            environment="production",
            database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
            secret_key="production-secret-key-with-enough-length",
            bootstrap_owner_password="production-owner-password",
            signer_internal_token="dev-only-signer-internal-token",
        )
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            environment="production",
            database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
            secret_key="production-secret-key-with-enough-length",
            bootstrap_owner_password="production-owner-password",
            signer_internal_token="short",
        )
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            environment="production",
            database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
            secret_key="production-secret-key-with-enough-length",
            bootstrap_owner_password="production-owner-password",
            signer_internal_token="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        )
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            environment="production",
            database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
            secret_key="production-secret-key-with-enough-length",
            bootstrap_owner_password="production-owner-password",
            signer_internal_token="",
        )
    settings = Settings(
        _env_file=None,
        environment="production",
        database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
        secret_key="production-secret-key-with-enough-length",
        bootstrap_owner_password="production-owner-password",
        signer_internal_token="prod-signer-token-with-enough-entropy-9f3a",
    )
    assert "prod-signer-token" not in repr(settings.signer_internal_token)
    assert "prod-signer-token" not in str(settings.model_dump())


def test_api_key_hash_is_constant_time_comparable() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
        secret_key="test-secret-key-not-for-production-use",
    )
    raw, prefix = generate_api_key()
    digest = hash_api_key(settings, raw)
    assert prefix == raw[:12]
    assert api_key_matches(settings, raw, digest)
    assert not api_key_matches(settings, raw + "x", digest)
    assert scope_allows(["system:read"], "system:read")
    assert not scope_allows(["system:read"], "config:write")
    assert scope_allows(["*"], "config:write")
