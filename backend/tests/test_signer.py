from __future__ import annotations

import base64
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

from mtip.config import Settings
from mtip.core.errors import SigningIsolationError
from mtip.core.time import utcnow
from mtip.db.models.risk import OperationalModeState, RiskAuthorization
from mtip.security.signing import IsolatedSigner, SigningRequest, ai_layer_forbidden_modules
from mtip.signer.canonical import payload_sha256
from mtip.signer.keccak import keccak256
from mtip.signer.keystore import EnvKeyStore
from mtip.signer.primitives import (
    sign_evm_message,
    sign_solana,
    solana_public_key,
    verify_solana,
)
from mtip.signer.simulation import SimulationResult, StaticSimulator
from mtip.signer.validate import SignIntent, validate_pre_sign

SOLANA_UNSIGNED = base64.b64encode(b"unsigned-solana-transaction").decode()
SOLANA_HASH = payload_sha256("solana", SOLANA_UNSIGNED)
SOLANA_WALLET = "So11111111111111111111111111111111111111112"


def _bound_authorization(**overrides: object) -> RiskAuthorization:
    payload = {
        "proposal_id": uuid4(),
        "assessment_id": uuid4(),
        "token": "auth-token",
        "idempotency_key": "idem-auth",
        "status": "issued",
        "expires_at": utcnow() + timedelta(minutes=5),
        "chain_slug": "solana",
        "wallet_address": SOLANA_WALLET,
        "key_reference": "trading-1",
        "transaction_intent": "swap",
        "side": "buy",
        "max_notional_usd": Decimal("100"),
        "payload_hash": SOLANA_HASH,
        "chain_id": uuid4(),
    }
    payload.update(overrides)
    return RiskAuthorization(**payload)


def _bound_intent(**overrides: object) -> SignIntent:
    payload = {
        "chain_slug": "solana",
        "key_id": "trading-1",
        "payload_hash": SOLANA_HASH,
        "unsigned_payload": SOLANA_UNSIGNED,
        "authorization_token": "auth-token",
        "idempotency_key": "idem-1234",
        "nonce": "nonce-123",
        "purpose": "trading",
        "withdrawal": False,
        "treasury": False,
    }
    payload.update(overrides)
    return SignIntent(**payload)  # type: ignore[arg-type]


def _bound_validate(**overrides: object):
    authorization = overrides.pop("authorization", _bound_authorization())
    intent = overrides.pop("intent", None)
    if intent is None:
        intent = _bound_intent(proposal_id=str(authorization.proposal_id))
    elif intent.proposal_id is None:
        intent = _bound_intent(
            proposal_id=str(authorization.proposal_id),
            **{
                key: getattr(intent, key)
                for key in (
                    "chain_slug",
                    "key_id",
                    "payload_hash",
                    "unsigned_payload",
                    "authorization_token",
                    "idempotency_key",
                    "nonce",
                    "purpose",
                    "withdrawal",
                    "treasury",
                    "simulation_payload",
                )
            },
        )
    kwargs = {
        "intent": intent,
        "mode": OperationalModeState(profile="default", mode="live", emergency_policy="hold"),
        "authorization": authorization,
        "duplicate": False,
        "replayed_nonce": False,
        "simulation": SimulationResult(True, "ok", {}),
        "key_purpose": "trading",
        "key_chain_slug": "solana",
        "key_chain_id": authorization.chain_id,
        "key_address": SOLANA_WALLET,
        "key_status": "active",
        "loaded_key_address": SOLANA_WALLET,
        "proposal_side": authorization.side,
        "proposal_size_usd": authorization.max_notional_usd,
        "proposal_present": True,
    }
    kwargs.update(overrides)
    return validate_pre_sign(**kwargs)  # type: ignore[arg-type]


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
    authorization = _bound_authorization()
    intent = _bound_intent(proposal_id=str(authorization.proposal_id))
    ok = _bound_validate(intent=intent, authorization=authorization, mode=mode)
    assert ok.ok is True
    replay = _bound_validate(
        intent=intent,
        authorization=authorization,
        mode=mode,
        replayed_nonce=True,
    )
    assert replay.reason == "replay_attack_blocked"


def test_pre_sign_allows_emergency_exit_only_during_suspension() -> None:
    authorization = _bound_authorization()
    intent = _bound_intent(
        proposal_id=str(authorization.proposal_id),
        purpose="emergency_exit",
    )
    emergency = _bound_validate(
        intent=intent,
        authorization=authorization,
        mode=OperationalModeState(
            profile="default", mode="emergency_suspension", emergency_policy="flatten"
        ),
    )
    assert emergency.ok is True
    trading = _bound_validate(
        intent=_bound_intent(proposal_id=str(authorization.proposal_id), purpose="trading"),
        authorization=authorization,
        mode=OperationalModeState(
            profile="default", mode="emergency_suspension", emergency_policy="flatten"
        ),
    )
    assert trading.reason == "emergency_suspension_blocks_signing"


def test_pre_sign_rejects_unbound_and_mismatched_authorization() -> None:
    unbound = validate_pre_sign(
        intent=_bound_intent(),
        mode=OperationalModeState(profile="default", mode="live", emergency_policy="hold"),
        authorization=RiskAuthorization(
            proposal_id=uuid4(),
            assessment_id=uuid4(),
            token="auth-token",
            idempotency_key="idem-auth",
            status="issued",
            expires_at=utcnow() + timedelta(minutes=5),
        ),
        duplicate=False,
        replayed_nonce=False,
        simulation=SimulationResult(True, "ok", {}),
        key_purpose="trading",
        loaded_key_address=SOLANA_WALLET,
    )
    assert unbound.reason == "authorization_proposal_mismatch"
    mismatch = _bound_validate(
        authorization=_bound_authorization(payload_hash="00" * 32),
    )
    assert mismatch.reason == "authorization_payload_hash_mismatch"
    substitute = _bound_validate(intent=_bound_intent(simulation_payload="0xdead"))
    assert substitute.reason == "simulation_payload_substitute_rejected"
    inactive = _bound_validate(key_status="inactive")
    assert inactive.reason == "signing_key_inactive"
    missing_purpose = _bound_validate(key_purpose=None)
    assert missing_purpose.reason == "key_purpose_not_authorized_for_trading"
    wrong_key = _bound_validate(loaded_key_address="OtherWallet1111111111111111111111111111111")
    assert wrong_key.reason == "loaded_key_does_not_match_authorization"
    missing_proposal = validate_pre_sign(
        intent=_bound_intent(),
        mode=OperationalModeState(profile="default", mode="live", emergency_policy="hold"),
        authorization=_bound_authorization(),
        duplicate=False,
        replayed_nonce=False,
        simulation=SimulationResult(True, "ok", {}),
        key_purpose="trading",
        key_chain_slug="solana",
        loaded_key_address=SOLANA_WALLET,
        proposal_present=True,
    )
    assert missing_proposal.reason == "authorization_proposal_mismatch"
    wrong_chain = _bound_validate(key_chain_id=uuid4())
    assert wrong_chain.reason == "authorization_chain_id_mismatch"
    wrong_side = _bound_validate(proposal_side="sell")
    assert wrong_side.reason == "authorization_side_mismatch"


@pytest.mark.asyncio
async def test_simulator_rejects_payload_substitutes() -> None:
    simulator = StaticSimulator(SimulationResult(True, "ok", {}))
    rejected = await simulator.simulate(
        chain_slug="solana",
        unsigned_payload=SOLANA_UNSIGNED,
        simulation_payload=SOLANA_UNSIGNED,
    )
    assert rejected.ok is False
    assert rejected.reason == "simulation_payload_substitute_rejected"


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
