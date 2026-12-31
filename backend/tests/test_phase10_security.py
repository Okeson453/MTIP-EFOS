"""Phase 10 signer intent, authorization binding, and emergency-scope tests."""

from __future__ import annotations

from mtip.chains.factory import EVM_CHAINS
from mtip.db.models.risk import OperationalModeState
from mtip.intel.adversarial import mev_verdict
from mtip.logging import _redact_secrets
from mtip.mle.evm_tx import unsigned_eip1559
from mtip.rme.emergency_scope import copy_trading_suspended, emergency_blocks_entry
from mtip.signer.intent import classify_payload_step, validate_transaction_intent
from solana_intent_fixture import legacy_jupiter_swap, random_mint

WALLET = "So11111111111111111111111111111111111111112"


def test_solana_intent_accepts_allowlisted_jupiter_swap() -> None:
    mint = random_mint()
    payload = legacy_jupiter_swap(WALLET, mint)
    result = validate_transaction_intent(
        chain_slug="solana",
        unsigned_payload=payload,
        wallet_address=WALLET,
        token_address=mint,
        side="buy",
    )
    assert result.ok is True


def test_solana_intent_rejects_unknown_program_and_opaque_bytes() -> None:
    mint = random_mint()
    unknown = legacy_jupiter_swap(WALLET, mint, program=random_mint())
    rejected = validate_transaction_intent(
        chain_slug="solana",
        unsigned_payload=unknown,
        wallet_address=WALLET,
        token_address=mint,
        side="buy",
    )
    assert rejected.ok is False
    assert rejected.reason == "solana_program_not_allowlisted"
    opaque = validate_transaction_intent(
        chain_slug="solana",
        unsigned_payload="dW5zaWduZWQ=",
        wallet_address=WALLET,
        token_address=mint,
        side="buy",
    )
    assert opaque.ok is False


def test_solana_intent_rejects_wallet_mismatch() -> None:
    mint = random_mint()
    payload = legacy_jupiter_swap(WALLET, mint)
    result = validate_transaction_intent(
        chain_slug="solana",
        unsigned_payload=payload,
        wallet_address=random_mint(),
        token_address=mint,
        side="sell",
    )
    assert result.reason == "solana_wallet_not_required_signer"


def _approve_payload(*, token: str, spender: str, amount: int, chain_id: int = 1) -> str:
    spender_hex = spender.lower().removeprefix("0x").rjust(64, "0")
    data = bytes.fromhex("095ea7b3" + spender_hex + f"{amount:064x}")
    raw = unsigned_eip1559(
        chain_id=chain_id,
        nonce=1,
        max_priority_fee=1,
        max_fee=2,
        gas_limit=80_000,
        to=token,
        value=0,
        data=data,
    )
    return "0x" + raw.hex()


def test_evm_approve_must_bind_token_spender_and_finite_amount() -> None:
    token = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"
    router = "0x7a250d5630B4cF539739dF2C5dAcb4c659F2488D"
    ok = validate_transaction_intent(
        chain_slug="ethereum",
        unsigned_payload=_approve_payload(token=token, spender=router, amount=1000),
        wallet_address="0x1111111111111111111111111111111111111111",
        token_address=token,
        side="sell",
    )
    assert ok.ok is True
    assert ok.step == "preparatory"
    assert (
        classify_payload_step(
            "ethereum", _approve_payload(token=token, spender=router, amount=1000)
        )
        == "preparatory"
    )
    unlimited = validate_transaction_intent(
        chain_slug="ethereum",
        unsigned_payload=_approve_payload(token=token, spender=router, amount=(1 << 256) - 1),
        wallet_address="0x1111111111111111111111111111111111111111",
        token_address=token,
        side="sell",
    )
    assert unlimited.reason == "evm_approve_amount_rejected"
    wrong_spender = validate_transaction_intent(
        chain_slug="ethereum",
        unsigned_payload=_approve_payload(
            token=token,
            spender="0x2222222222222222222222222222222222222222",
            amount=1000,
        ),
        wallet_address="0x1111111111111111111111111111111111111111",
        token_address=token,
        side="sell",
    )
    assert wrong_spender.reason == "evm_approve_spender_rejected"
    wrong_chain = validate_transaction_intent(
        chain_slug="ethereum",
        unsigned_payload=_approve_payload(token=token, spender=router, amount=1000, chain_id=56),
        wallet_address="0x1111111111111111111111111111111111111111",
        token_address=token,
        side="sell",
    )
    assert wrong_chain.reason == "evm_chain_id_mismatch"
    assert EVM_CHAINS["ethereum"]["chain_id_numeric"] == 1


def test_evm_v2_swap_requires_authorized_recipient() -> None:
    token = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"
    wallet = "0x1111111111111111111111111111111111111111"
    attacker = "0x2222222222222222222222222222222222222222"
    router = "0x7a250d5630B4cF539739dF2C5dAcb4c659F2488D"

    def payload(recipient: str) -> str:
        data = bytes.fromhex(
            "b6f9de95"
            + f"{1:064x}"
            + f"{128:064x}"
            + recipient.lower().removeprefix("0x").rjust(64, "0")
            + f"{1:064x}"
            + f"{2:064x}"
            + "c02aaa39b223fe8d0a0e5c4f27ead9083c756cc2".rjust(64, "0")
            + token.lower().removeprefix("0x").rjust(64, "0")
        )
        raw = unsigned_eip1559(
            chain_id=1,
            nonce=1,
            max_priority_fee=1,
            max_fee=2,
            gas_limit=180_000,
            to=router,
            value=10**15,
            data=data,
        )
        return "0x" + raw.hex()

    accepted = validate_transaction_intent(
        chain_slug="ethereum",
        unsigned_payload=payload(wallet),
        wallet_address=wallet,
        token_address=token,
        side="buy",
    )
    assert accepted.ok is True
    rejected = validate_transaction_intent(
        chain_slug="ethereum",
        unsigned_payload=payload(attacker),
        wallet_address=wallet,
        token_address=token,
        side="buy",
    )
    assert rejected.reason == "evm_swap_recipient_rejected"


def test_evm_unknown_selector_is_rejected() -> None:
    token = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"
    raw = unsigned_eip1559(
        chain_id=1,
        nonce=1,
        max_priority_fee=1,
        max_fee=2,
        gas_limit=80_000,
        to="0x7a250d5630B4cF539739dF2C5dAcb4c659F2488D",
        value=0,
        data=bytes.fromhex("deadbeef"),
    )
    result = validate_transaction_intent(
        chain_slug="ethereum",
        unsigned_payload="0x" + raw.hex(),
        wallet_address="0x1111111111111111111111111111111111111111",
        token_address=token,
        side="buy",
    )
    assert result.ok is False
    assert result.reason == "evm_instruction_not_allowlisted"


def test_emergency_scope_blocks_entries_and_copy_trading() -> None:
    mode = OperationalModeState(
        profile="default",
        mode="emergency_suspension",
        emergency_policy="hold",
        emergency_scope={"global": True, "copy_trading": True, "new_entries": True},
    )
    assert emergency_blocks_entry(mode, side="buy", chain_slug="solana")
    assert emergency_blocks_entry(mode, side="sell", chain_slug="solana") is None
    assert copy_trading_suspended(mode) is True
    mode.mode = "paper"
    assert copy_trading_suspended(mode) is False


def test_logs_redact_secret_fields() -> None:
    event = _redact_secrets(None, "info", {"private_key": "abc", "chain": "solana"})
    assert event["private_key"] == "[redacted]"
    assert event["chain"] == "solana"


def test_mev_guardian_does_not_claim_private_routing() -> None:
    verdict = mev_verdict(
        simulation_ok=True,
        slippage_bps=20,
        max_slippage_bps=100,
        liquidity_usd=None,
        priority_fee=1000,
        max_priority_fee=5000,
    )
    assert verdict["protected_routing"] is False
    assert verdict["private_path"] is False
    assert "not MEV protection" in str(verdict["limitation"])
