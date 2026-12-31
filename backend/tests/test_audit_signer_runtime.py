"""Behavioral signer engine, HTTP app, and authorization-consumption tests."""

from __future__ import annotations

import asyncio
import base64
import os
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from starlette.testclient import TestClient

from mtip.config import Settings, get_settings, reset_settings_cache
from mtip.core.time import utcnow
from mtip.db.models.chains import Chain
from mtip.db.models.infra import SigningKeyRef
from mtip.db.models.market import Token
from mtip.db.models.risk import OperationalModeState, RiskAssessment, RiskAuthorization
from mtip.db.models.trading import TradeProposal
from mtip.mle.solana_tx import b58encode, encode_shortvec
from mtip.signer.canonical import payload_sha256
from mtip.signer.engine import SignerEngine
from mtip.signer.keystore import EnvKeyStore
from mtip.signer.primitives import solana_public_key
from mtip.signer.simulation import SimulationResult, StaticSimulator

pytestmark = pytest.mark.integration


async def _database_available() -> bool:
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
    finally:
        await engine.dispose()


@pytest.fixture
async def session() -> AsyncSession:
    reset_settings_cache()
    if os.getenv("MTIP_SKIP_INTEGRATION") == "1" or not await _database_available():
        pytest.skip("database is not available")
    engine = create_async_engine(get_settings().database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as db:
        yield db
        await db.rollback()
    await engine.dispose()


def _unsigned_solana(wallet_address: str) -> str:
    from mtip.mle.solana_tx import b58decode

    wallet = b58decode(wallet_address)
    program = b58decode("JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4")
    message = bytes([1, 0, 1])
    message += encode_shortvec(2) + wallet + program
    message += b"\x03" * 32
    message += encode_shortvec(1)
    message += bytes([1])
    message += encode_shortvec(0)
    message += encode_shortvec(0)
    raw = encode_shortvec(1) + (b"\x00" * 64) + message
    return base64.b64encode(raw).decode()


async def _seed_live_sign_fixture(session: AsyncSession) -> dict[str, object]:
    secret = Ed25519PrivateKey.generate().private_bytes_raw()
    address = b58encode(solana_public_key(secret))
    chain = await session.scalar(select(Chain).where(Chain.slug == "solana"))
    assert chain is not None
    token = Token(chain_id=chain.id, address=f"SignMint{uuid4().hex[:24]}", symbol="SGN")
    session.add(token)
    await session.flush()
    proposal = TradeProposal(
        correlation_id=uuid4(),
        token_id=token.id,
        side="buy",
        size_usd=Decimal("25"),
        status="approved",
        mode="live",
    )
    session.add(proposal)
    await session.flush()
    assessment = RiskAssessment(
        proposal_id=proposal.id,
        token_id=token.id,
        phase="pre",
        decision="approve",
        reasons={"ok": True},
        limits_snapshot={},
        sized_usd=Decimal("25"),
        assessed_at=utcnow(),
    )
    session.add(assessment)
    await session.flush()
    key_id = f"trading-{uuid4().hex[:8]}"
    session.add(
        SigningKeyRef(
            chain_id=chain.id,
            key_id=key_id,
            public_address=address,
            purpose="trading",
            status="active",
        )
    )
    unsigned = _unsigned_solana(address)
    digest = payload_sha256("solana", unsigned)
    authorization = RiskAuthorization(
        proposal_id=proposal.id,
        assessment_id=assessment.id,
        token=f"auth-{uuid4().hex}",
        idempotency_key=f"auth-{uuid4().hex}",
        status="issued",
        expires_at=utcnow() + timedelta(minutes=5),
        chain_id=chain.id,
        chain_slug="solana",
        wallet_address=address,
        key_reference=key_id,
        transaction_intent="swap",
        side="buy",
        max_notional_usd=Decimal("25"),
        payload_hash=digest,
    )
    session.add(authorization)
    mode = await session.scalar(
        select(OperationalModeState).where(OperationalModeState.profile == "default")
    )
    previous_mode = mode.mode if mode is not None else "paper"
    if mode is None:
        mode = OperationalModeState(profile="default", mode="live", emergency_policy="hold")
        session.add(mode)
    else:
        mode.mode = "live"
    await session.commit()
    return {
        "secret": secret,
        "address": address,
        "key_id": key_id,
        "unsigned": unsigned,
        "digest": digest,
        "authorization": authorization,
        "proposal": proposal,
        "previous_mode": previous_mode,
        "token_id": token.id,
    }


async def _restore_mode(session: AsyncSession, previous_mode: str) -> None:
    mode = await session.scalar(
        select(OperationalModeState).where(OperationalModeState.profile == "default")
    )
    if mode is not None:
        mode.mode = previous_mode if previous_mode in {"paper", "live"} else "paper"
        if mode.mode == "live":
            mode.mode = "paper"
        await session.commit()


async def _cleanup_sign_fixture(session: AsyncSession, fixture: dict[str, object]) -> None:
    from sqlalchemy import delete

    from mtip.db.models.risk import RiskAssessment, SigningAttempt

    token_id = fixture["token_id"]
    proposal = fixture["proposal"]
    authorization = fixture["authorization"]
    await session.execute(delete(SigningAttempt).where(SigningAttempt.proposal_id == proposal.id))
    await session.execute(
        delete(SigningAttempt).where(SigningAttempt.authorization_id == authorization.id)
    )
    await session.execute(
        delete(RiskAuthorization).where(RiskAuthorization.proposal_id == proposal.id)
    )
    await session.execute(delete(RiskAssessment).where(RiskAssessment.proposal_id == proposal.id))
    await session.execute(delete(TradeProposal).where(TradeProposal.id == proposal.id))
    await session.execute(delete(SigningKeyRef).where(SigningKeyRef.key_id == fixture["key_id"]))
    await session.execute(delete(Token).where(Token.id == token_id))
    await session.commit()


def _settings(secret_hex: str) -> Settings:
    return Settings(
        _env_file=None,
        database_url=get_settings().database_url,
        signer_enabled=True,
        live_trading_enabled=True,
        trading_mode="paper",
    )


@pytest.mark.asyncio
async def test_signer_engine_signs_bound_payload_and_consumes_once(session: AsyncSession) -> None:
    fixture = await _seed_live_sign_fixture(session)
    engine = SignerEngine(
        _settings(fixture["secret"].hex()),  # type: ignore[union-attr]
        session,
        keystore=EnvKeyStore({"MTIP_SIGNER_SOLANA_KEY": fixture["secret"].hex()}),  # type: ignore[union-attr]
        simulator=StaticSimulator(SimulationResult(True, "ok", {})),
    )
    payload = {
        "chain_slug": "solana",
        "key_id": fixture["key_id"],
        "payload_hash": fixture["digest"],
        "unsigned_payload": fixture["unsigned"],
        "authorization_token": fixture["authorization"].token,  # type: ignore[union-attr]
        "idempotency_key": f"sign-{uuid4().hex}",
        "nonce": f"nonce-{uuid4().hex}",
        "purpose": "trading",
        "proposal_id": str(fixture["proposal"].id),  # type: ignore[union-attr]
    }
    try:
        signed = await engine.sign(payload)
        assert signed["status"] == "signed"
        assert signed["signature"]
        assert signed["broadcast"] is False
        duplicate = await engine.sign(payload)
        assert duplicate["duplicate"] is True
        replay = dict(payload)
        replay["idempotency_key"] = f"sign-{uuid4().hex}"
        replay["nonce"] = f"nonce-{uuid4().hex}"
        rejected = await engine.sign(replay)
        assert rejected["status"] == "rejected"
        assert rejected["reason"] in {
            "rme_authorization_already_consumed",
            "rme_authorization_not_issued",
        }
    finally:
        await _restore_mode(session, str(fixture["previous_mode"]))
        await _cleanup_sign_fixture(session, fixture)


@pytest.mark.asyncio
async def test_signer_engine_rejects_hash_mismatch_and_paper_mode(session: AsyncSession) -> None:
    fixture = await _seed_live_sign_fixture(session)
    engine = SignerEngine(
        _settings(fixture["secret"].hex()),  # type: ignore[union-attr]
        session,
        keystore=EnvKeyStore({"MTIP_SIGNER_SOLANA_KEY": fixture["secret"].hex()}),  # type: ignore[union-attr]
        simulator=StaticSimulator(SimulationResult(True, "ok", {})),
    )
    try:
        substitute = await engine.sign(
            {
                "chain_slug": "solana",
                "key_id": fixture["key_id"],
                "payload_hash": fixture["digest"],
                "unsigned_payload": fixture["unsigned"],
                "authorization_token": fixture["authorization"].token,  # type: ignore[union-attr]
                "idempotency_key": f"sign-{uuid4().hex}",
                "nonce": f"nonce-{uuid4().hex}",
                "purpose": "trading",
                "proposal_id": str(fixture["proposal"].id),  # type: ignore[union-attr]
                "simulation_payload": fixture["unsigned"],
            }
        )
        assert substitute["status"] == "rejected"
        assert substitute["reason"] == "simulation_payload_substitute_rejected"
        mismatch = await engine.sign(
            {
                "chain_slug": "solana",
                "key_id": fixture["key_id"],
                "payload_hash": "00" * 32,
                "unsigned_payload": fixture["unsigned"],
                "authorization_token": fixture["authorization"].token,  # type: ignore[union-attr]
                "idempotency_key": f"sign-{uuid4().hex}",
                "nonce": f"nonce-{uuid4().hex}",
                "purpose": "trading",
                "proposal_id": str(fixture["proposal"].id),  # type: ignore[union-attr]
            }
        )
        assert mismatch["status"] == "rejected"
        assert mismatch["reason"] == "payload_hash_mismatch"
        await _restore_mode(session, "paper")
        paper = await engine.sign(
            {
                "chain_slug": "solana",
                "key_id": fixture["key_id"],
                "payload_hash": fixture["digest"],
                "unsigned_payload": fixture["unsigned"],
                "authorization_token": fixture["authorization"].token,  # type: ignore[union-attr]
                "idempotency_key": f"sign-{uuid4().hex}",
                "nonce": f"nonce-{uuid4().hex}",
                "purpose": "trading",
                "proposal_id": str(fixture["proposal"].id),  # type: ignore[union-attr]
            }
        )
        assert paper["reason"] == "paper_mode_does_not_sign_chain_transactions"
    finally:
        await _restore_mode(session, "paper")
        await _cleanup_sign_fixture(session, fixture)


@pytest.mark.asyncio
async def test_concurrent_sign_consumes_authorization_once(session: AsyncSession) -> None:
    fixture = await _seed_live_sign_fixture(session)
    settings = get_settings()
    engine_factory = create_async_engine(settings.database_url)
    factory = async_sessionmaker(engine_factory, expire_on_commit=False, class_=AsyncSession)

    async def _attempt(suffix: str) -> dict[str, object]:
        async with factory() as db:
            engine = SignerEngine(
                _settings(fixture["secret"].hex()),  # type: ignore[union-attr]
                db,
                keystore=EnvKeyStore({"MTIP_SIGNER_SOLANA_KEY": fixture["secret"].hex()}),  # type: ignore[union-attr]
                simulator=StaticSimulator(SimulationResult(True, "ok", {})),
            )
            return await engine.sign(
                {
                    "chain_slug": "solana",
                    "key_id": fixture["key_id"],
                    "payload_hash": fixture["digest"],
                    "unsigned_payload": fixture["unsigned"],
                    "authorization_token": fixture["authorization"].token,  # type: ignore[union-attr]
                    "idempotency_key": f"sign-{suffix}-{uuid4().hex}",
                    "nonce": f"nonce-{suffix}-{uuid4().hex}",
                    "purpose": "trading",
                    "proposal_id": str(fixture["proposal"].id),  # type: ignore[union-attr]
                }
            )

    try:
        first, second = await asyncio.gather(_attempt("a"), _attempt("b"))
        statuses = sorted([str(first["status"]), str(second["status"])])
        assert statuses == ["rejected", "signed"]
    finally:
        await _restore_mode(session, "paper")
        await _cleanup_sign_fixture(session, fixture)
        await engine_factory.dispose()


def test_signer_http_app_requires_token_and_never_broadcasts() -> None:
    from mtip.signer.app import app

    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        denied = client.get("/status")
        assert denied.status_code == 401
        token = get_settings().signer_internal_token.get_secret_value()
        status = client.get("/status", headers={"X-MTIP-Signer-Token": token})
        assert status.status_code == 200
        body = status.json()
        assert body["broadcasts_mainnet"] is False
        assert body.get("keys", {}).get("keys_exposed") is False
        rejected = client.post(
            "/sign",
            headers={"X-MTIP-Signer-Token": token},
            json={
                "chain_slug": "solana",
                "key_id": "missing-key",
                "payload_hash": "ab" * 32,
                "unsigned_payload": _unsigned_solana("So11111111111111111111111111111111111111112"),
                "authorization_token": "missing-token",
                "idempotency_key": f"http-{uuid4().hex}",
                "nonce": f"nonce-{uuid4().hex}",
            },
        )
        assert rejected.status_code in {200, 403}
        if rejected.status_code == 200:
            assert rejected.json()["status"] == "rejected"
            assert rejected.json()["broadcast"] is False
        else:
            assert get_settings().signer_enabled is False
