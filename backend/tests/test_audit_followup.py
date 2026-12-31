"""Regression coverage for the post-audit source fixes."""

from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from mtip.hre.fills import simulate_fill
from mtip.mle.adapters.evm import is_preparatory_evm_payload
from mtip.mle.solana_tx import b58decode, encode_shortvec
from mtip.rme.checks import should_trigger_take_profit, take_profit_price
from mtip.signer.inspect import inspect_unsigned_transaction


def _swap_tx(wallet: str) -> str:
    message = bytes([1, 0, 1])
    message += encode_shortvec(2)
    message += b58decode(wallet)
    message += b58decode("JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4")
    message += b"\x04" * 32
    message += encode_shortvec(1) + bytes([1]) + encode_shortvec(0) + encode_shortvec(0)
    raw = encode_shortvec(1) + (b"\x00" * 64) + message
    return base64.b64encode(raw).decode()


def test_signer_rejects_undecodable_and_foreign_fee_payer() -> None:
    wallet = "So11111111111111111111111111111111111111112"
    bad = inspect_unsigned_transaction(
        chain_slug="solana",
        unsigned_payload=base64.b64encode(b"not-a-transaction").decode(),
        wallet_address=wallet,
    )
    assert bad.ok is False
    foreign = inspect_unsigned_transaction(
        chain_slug="solana",
        unsigned_payload=_swap_tx(wallet),
        wallet_address="11111111111111111111111111111111",
    )
    assert foreign.reason == "solana_fee_payer_mismatch"
    ok = inspect_unsigned_transaction(
        chain_slug="solana",
        unsigned_payload=_swap_tx(wallet),
        wallet_address=wallet,
    )
    assert ok.ok is True


def test_versioned_solana_swap_requires_lookup_resolution() -> None:
    wallet = "So11111111111111111111111111111111111111112"
    program = "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4"
    table = "11111111111111111111111111111111"
    message = bytes([0x80, 1, 0, 0])
    message += encode_shortvec(1) + b58decode(wallet)
    message += b"\x05" * 32
    message += encode_shortvec(1)
    message += bytes([1])  # program index points at the first loaded lookup address
    message += encode_shortvec(0)
    message += encode_shortvec(0)
    message += encode_shortvec(1)
    message += b58decode(table)
    message += encode_shortvec(0)
    message += encode_shortvec(1) + bytes([0])
    raw = encode_shortvec(1) + (b"\x00" * 64) + message
    payload = base64.b64encode(raw).decode()
    pending = inspect_unsigned_transaction(
        chain_slug="solana",
        unsigned_payload=payload,
        wallet_address=wallet,
    )
    assert pending.reason == "solana_lookup_resolution_required"
    resolved = inspect_unsigned_transaction(
        chain_slug="solana",
        unsigned_payload=payload,
        wallet_address=wallet,
        resolved_lookups={table: [program]},
    )
    assert resolved.ok is True


def test_preparatory_selector_must_lead_the_calldata() -> None:
    assert is_preparatory_evm_payload("0x095ea7b3" + "00" * 64)
    assert not is_preparatory_evm_payload("0xdead095ea7b3")
    assert not is_preparatory_evm_payload("0xb6f9de95" + "00" * 8)


def test_fill_rejects_impact_above_slippage_limit() -> None:
    start = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    fill = simulate_fill(
        [
            {
                "observed_at": (start + timedelta(seconds=20)).isoformat(),
                "price_usd": "1.00",
                "liquidity_usd": "10000",
            }
        ],
        signal_at=start,
        side="buy",
        size_usd=Decimal("180"),
        max_slippage_bps=150,
        delay_seconds=15,
    )
    assert fill["status"] == "failed"
    assert fill["failure_reason"] == "slippage exceeds the configured limit"


def test_login_sets_httponly_session_cookie() -> None:
    from mtip.api.routes.auth import _session_response
    from mtip.config import Settings

    settings = Settings(_env_file=None, environment="test")
    response = _session_response({"access_token": "session-token", "roles": ["owner"]}, settings)
    cookie = response.headers.get("set-cookie", "")
    assert "mtip_session=session-token" in cookie
    assert "HttpOnly" in cookie
    assert "Secure" not in cookie


def test_take_profit_triggers_at_configured_gain() -> None:
    target = take_profit_price(Decimal("1.00"), Decimal("0.20"))
    assert target == Decimal("1.200000000000000000")
    assert should_trigger_take_profit(
        current_price_usd=Decimal("1.20"), take_profit_price_usd=target
    )
    assert not should_trigger_take_profit(
        current_price_usd=Decimal("1.19"), take_profit_price_usd=target
    )
