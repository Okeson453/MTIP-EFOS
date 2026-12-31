"""EOIU Phase 1 security, reservation, and accounting controls."""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from mtip.config import Settings
from mtip.core.errors import AuthenticationError
from mtip.mle.adapters.evm import is_preparatory_evm_payload
from mtip.rme.checks import evaluate_pre_trade
from mtip.rme.limits import limits_from_settings
from mtip.rme.types import PreTradeContext
from mtip.security.tokens import create_access_token, decode_access_token
from mtip.signer.primitives import solana_public_key


def _settings(**overrides: object) -> Settings:
    payload: dict[str, object] = {
        "_env_file": None,
        "database_url": "postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
    }
    payload.update(overrides)
    return Settings(**payload)  # type: ignore[arg-type]


def _context(**overrides: object) -> PreTradeContext:
    payload: dict[str, object] = {
        "mode": "paper",
        "integrity_reliable": True,
        "integrity_reasons": (),
        "capital_usd": Decimal("10000"),
        "capital_source": "owner_configured_paper_capital",
        "open_position_count": 0,
        "daily_loss_pct": Decimal("0"),
        "daily_loss_source": "empty_ledger",
        "drawdown_pct": Decimal("0"),
        "drawdown_source": "empty_ledger",
        "liquidity_usd": Decimal("80000"),
        "slippage_bps": None,
        "mcie_verdict": "pass",
        "strategy_enabled": True,
        "chain_exposure_usd": Decimal("0"),
        "strategy_exposure_usd": Decimal("0"),
        "cluster_exposure_usd": Decimal("0"),
        "correlation_status": "verified",
        "requested_size_usd": None,
        "side": "buy",
        "token_id": uuid4(),
        "current_exposure_usd": Decimal("0"),
    }
    payload.update(overrides)
    return PreTradeContext(**payload)  # type: ignore[arg-type]


def test_production_rejects_change_me_secrets() -> None:
    with pytest.raises(ValidationError):
        _settings(
            environment="production",
            secret_key="CHANGE_ME_GENERATE_A_LONG_RANDOM_SECRET",
            bootstrap_owner_password="a-strong-owner-password",
            signer_internal_token="prod-signer-token-value-32chars!!",
        )
    with pytest.raises(ValidationError):
        _settings(
            environment="production",
            secret_key="aB3dE5fG7hI9jK1mN3pQ5rS7tU9vW1xY",
            bootstrap_owner_password="CHANGE_ME_OWNER_PASSWORD",
            signer_internal_token="prod-signer-token-value-32chars!!",
        )


def test_access_token_requires_jti() -> None:
    settings = _settings(secret_key="test-secret-key-not-for-production-use")
    token = create_access_token(settings=settings, subject="owner@localhost", roles=["owner"])
    payload = decode_access_token(token, settings)
    assert payload["jti"]
    import jwt

    forged = jwt.encode(
        {"sub": "owner@localhost", "iss": "mtip", "exp": payload["exp"]},
        settings.secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(AuthenticationError):
        decode_access_token(forged, settings)


def test_preparatory_detection_uses_selector_prefix() -> None:
    assert is_preparatory_evm_payload("0x095ea7b3" + "11" * 64)
    assert not is_preparatory_evm_payload("0x2e1a7d4d" + "11" * 32)
    assert not is_preparatory_evm_payload("0xdead095ea7b3")


def test_remaining_capital_and_usd20_reserve() -> None:
    limits = limits_from_settings(_settings())
    blocked = evaluate_pre_trade(
        _context(current_exposure_usd=Decimal("9500"), requested_size_usd=Decimal("1000")),
        limits,
    )
    assert blocked.decision == "reject"
    assert "remaining_capital_insufficient" in blocked.reasons

    experiment = limits_from_settings(
        _settings(experiment_profile="usd20", paper_capital_usd=Decimal("20"))
    )
    approved = evaluate_pre_trade(
        _context(
            capital_usd=Decimal("20"),
            requested_size_usd=Decimal("2"),
            current_exposure_usd=Decimal("0"),
        ),
        experiment,
    )
    assert approved.decision == "approve"
    reserve = evaluate_pre_trade(
        _context(
            capital_usd=Decimal("20"),
            requested_size_usd=Decimal("2"),
            current_exposure_usd=Decimal("11"),
        ),
        experiment,
    )
    assert reserve.decision == "reject"
    assert "experiment_deployable_limit_breached" in reserve.reasons or (
        "protected_reserve_breached" in reserve.reasons
    )


@pytest.mark.asyncio
async def test_signer_registration_reuses_existing_chain_address() -> None:
    import os

    from sqlalchemy import select, text
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    from mtip.config import get_settings, reset_settings_cache
    from mtip.db.models.chains import Chain
    from mtip.db.models.infra import SigningKeyRef
    from mtip.signer.registry import _upsert_key

    reset_settings_cache()
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception:
        await engine.dispose()
        pytest.skip("database is not available")
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    address = "0x" + os.urandom(20).hex()
    async with factory() as session:
        chain = await session.scalar(select(Chain).where(Chain.slug == "ethereum"))
        if chain is None:
            await engine.dispose()
            pytest.skip("ethereum chain is not seeded")
        session.add(
            SigningKeyRef(
                chain_id=chain.id,
                key_id="evm-trading",
                public_address=address.upper().replace("0X", "0x"),
                purpose="trading",
                status="inactive",
            )
        )
        await session.flush()
        written = await _upsert_key(
            session,
            slug="ethereum",
            key_id="ethereum-trading",
            public_address=address,
        )
        assert written == 1
        row = await session.scalar(
            select(SigningKeyRef).where(SigningKeyRef.key_id == "ethereum-trading")
        )
        assert row is not None
        assert row.public_address.lower() == address
        assert row.status == "active"
        leftover = await session.scalar(
            select(SigningKeyRef).where(SigningKeyRef.key_id == "evm-trading")
        )
        assert leftover is None
        await session.rollback()
    await engine.dispose()


def test_opportunity_score_weights_are_optional_and_validated() -> None:
    defaults = _settings()
    assert defaults.opportunity_score_weights is None
    configured = _settings(opportunity_score_weights={"security": Decimal("0.40")})
    assert configured.opportunity_score_weights == {"security": Decimal("0.40")}
    with pytest.raises(ValidationError):
        _settings(opportunity_score_weights={"security": Decimal("0")})
    with pytest.raises(ValidationError):
        _settings(opportunity_score_weights={"unknown": Decimal("0.20")})


def test_solana_64_byte_secret_requires_matching_public_key() -> None:
    seed = bytes(range(32))
    public = solana_public_key(seed)
    solana_public_key(seed + public)
    with pytest.raises(ValueError):
        solana_public_key(seed + bytes(32))
