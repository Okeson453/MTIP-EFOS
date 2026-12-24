from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

from mtip.config import Settings
from mtip.core.errors import SigningIsolationError
from mtip.core.time import utcnow
from mtip.db.models.risk import OperationalModeState, RiskAuthorization
from mtip.security.signing import IsolatedSigner, SigningRequest, ai_layer_forbidden_modules
from mtip.signer.keccak import keccak256
from mtip.signer.keystore import EnvKeyStore
from mtip.signer.primitives import (
    sign_evm_message,
    sign_solana,
    solana_public_key,
    verify_solana,
)
from mtip.signer.simulation import SimulationResult
from mtip.signer.validate import SignIntent, validate_pre_sign


def test_keccak256_matches_empty_vector() -> None:
    expected = "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
    assert keccak256(b"").hex() == expected


def test_solana_ed25519_sign_and_verify() -> None:
    secret = Ed25519PrivateKey.generate().private_bytes_raw()
    message = b"mtip-solana-payload"
    signature = sign_solana(message, secret)
    assert verify_solana(message, signature, solana_public_key(secret))
    assert not verify_solana(b"tampered", signature, solana_public_key(secret))


def test_evm_secp256k1_sign_produces_der_signature() -> None:
    secret = bytes.fromhex("11" * 32)
    signature = sign_evm_message(b"mtip-evm-payload", secret)
    r_value, s_value = decode_dss_signature(signature)
    assert r_value > 0
    assert s_value > 0


def test_keystore_fail_closed_without_keys() -> None:
    store = EnvKeyStore({})
    assert store.readiness().ready is False
    with pytest.raises(SigningIsolationError):
        store.load_solana()


def test_keystore_never_reports_raw_secrets() -> None:
    secret = Ed25519PrivateKey.generate().private_bytes_raw().hex()
    store = EnvKeyStore({"MTIP_SIGNER_SOLANA_KEY": secret})
    status = store.public_status()
    assert status["keys_exposed"] is False
    assert secret not in str(status)
    assert status["solana_public_key"]


def test_pre_sign_rejects_paper_mode_and_withdrawals() -> None:
    mode = OperationalModeState(profile="default", mode="paper", emergency_policy="hold")
    intent = SignIntent(
        chain_slug="solana",
        key_id="trading-1",
        payload_hash="ab" * 32,
        unsigned_payload="00",
        authorization_token="token",
        idempotency_key="idem-1234",
        nonce="nonce-123",
        purpose="trading",
        withdrawal=False,
        treasury=False,
    )
    paper = validate_pre_sign(
        intent=intent,
        mode=mode,
        authorization=None,
        duplicate=False,
        replayed_nonce=False,
        simulation=SimulationResult(True, "ok", {}),
        key_purpose="trading",
    )
    assert paper.ok is False
    assert paper.reason == "paper_mode_does_not_sign_chain_transactions"
    withdrawal = validate_pre_sign(
        intent=SignIntent(
            chain_slug="solana",
            key_id="trading-1",
            payload_hash="ab" * 32,
            unsigned_payload="00",
            authorization_token="token",
            idempotency_key="idem-1234",
            nonce="nonce-123",
            purpose="withdrawal",
            withdrawal=True,
            treasury=False,
        ),
        mode=mode,
        authorization=None,
        duplicate=False,
        replayed_nonce=False,
        simulation=SimulationResult(True, "ok", {}),
        key_purpose="trading",
    )
    assert withdrawal.reason == "withdrawal_restricted"


def test_pre_sign_requires_issued_authorization() -> None:
    mode = OperationalModeState(profile="default", mode="live", emergency_policy="hold")
    authorization = RiskAuthorization(
        proposal_id=uuid4(),
        assessment_id=uuid4(),
        token="auth-token",
        idempotency_key="idem-auth",
        status="issued",
        expires_at=utcnow() + timedelta(minutes=5),
    )
    intent = SignIntent(
        chain_slug="solana",
        key_id="trading-1",
        payload_hash="ab" * 32,
        unsigned_payload="00",
        authorization_token="auth-token",
        idempotency_key="idem-1234",
        nonce="nonce-123",
        purpose="trading",
        withdrawal=False,
        treasury=False,
    )
    ok = validate_pre_sign(
        intent=intent,
        mode=mode,
        authorization=authorization,
        duplicate=False,
        replayed_nonce=False,
        simulation=SimulationResult(True, "ok", {}),
        key_purpose="trading",
    )
    assert ok.ok is True
    replay = validate_pre_sign(
        intent=intent,
        mode=mode,
        authorization=authorization,
        duplicate=False,
        replayed_nonce=True,
        simulation=SimulationResult(True, "ok", {}),
        key_purpose="trading",
    )
    assert replay.reason == "replay_attack_blocked"


def test_pre_sign_allows_emergency_exit_only_during_suspension() -> None:
    authorization = RiskAuthorization(
        proposal_id=uuid4(),
        assessment_id=uuid4(),
        token="auth-token",
        idempotency_key="idem-auth",
        status="issued",
        expires_at=utcnow() + timedelta(minutes=5),
    )
    intent = SignIntent(
        chain_slug="solana",
        key_id="trading-1",
        payload_hash="ab" * 32,
        unsigned_payload="00",
        authorization_token="auth-token",
        idempotency_key="idem-1234",
        nonce="nonce-123",
        purpose="emergency_exit",
        withdrawal=False,
        treasury=False,
    )
    emergency = validate_pre_sign(
        intent=intent,
        mode=OperationalModeState(
            profile="default", mode="emergency_suspension", emergency_policy="flatten"
        ),
        authorization=authorization,
        duplicate=False,
        replayed_nonce=False,
        simulation=SimulationResult(True, "ok", {}),
        key_purpose="trading",
    )
    assert emergency.ok is True
    trading = validate_pre_sign(
        intent=SignIntent(
            chain_slug="solana",
            key_id="trading-1",
            payload_hash="ab" * 32,
            unsigned_payload="00",
            authorization_token="auth-token",
            idempotency_key="idem-1234",
            nonce="nonce-123",
            purpose="trading",
            withdrawal=False,
            treasury=False,
        ),
        mode=OperationalModeState(
            profile="default", mode="emergency_suspension", emergency_policy="flatten"
        ),
        authorization=authorization,
        duplicate=False,
        replayed_nonce=False,
        simulation=SimulationResult(True, "ok", {}),
        key_purpose="trading",
    )
    assert trading.reason == "emergency_suspension_blocks_signing"


@pytest.mark.asyncio
async def test_api_signer_never_loads_keys() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
        signer_enabled=True,
        live_trading_enabled=True,
    )
    signer = IsolatedSigner(settings)
    with pytest.raises(SigningIsolationError, match="isolated signer process"):
        await signer.sign(
            SigningRequest(
                chain_slug="solana",
                key_id="trading-1",
                unsigned_payload_hash="abc",
                correlation_id="corr",
            )
        )


def test_ai_layer_cannot_import_keystore() -> None:
    forbidden = ai_layer_forbidden_modules()
    assert "mtip.signer.keystore" in forbidden
    assert "mtip.signer.engine" in forbidden
