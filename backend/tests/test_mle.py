from __future__ import annotations

from mtip.mle.adapters.evm import (
    exact_input_single_data,
    is_preparatory_evm_payload,
    swap_exact_eth_for_tokens_data,
    swap_exact_tokens_for_eth_data,
)
from mtip.mle.evm_tx import signed_eip1559, unsigned_eip1559
from mtip.mle.gates import evaluate_live_gate
from mtip.mle.nonce import next_nonce, release_unsubmitted
from mtip.mle.solana_tx import (
    b58encode,
    decode_shortvec,
    encode_shortvec,
    insert_signature,
    message_bytes,
)
from mtip.signer.keccak import keccak256
from mtip.signer.primitives import evm_public_key, recover_evm_public_key, sign_evm_raw


def test_live_gate_blocks_paper_mode_and_missing_signer() -> None:
    gate = evaluate_live_gate(
        mode="paper",
        live_trading_enabled=False,
        signer_enabled=False,
        signer_ready=False,
    )
    assert gate.allowed is False
    assert "paper_mode_does_not_broadcast" in gate.reasons
    assert "live_trading_disabled" in gate.reasons
    assert "isolated_signer_not_ready" in gate.reasons


def test_live_gate_requires_every_condition() -> None:
    blocked = evaluate_live_gate(
        mode="live",
        live_trading_enabled=True,
        signer_enabled=True,
        signer_ready=False,
    )
    assert blocked.allowed is False
    allowed = evaluate_live_gate(
        mode="live",
        live_trading_enabled=True,
        signer_enabled=True,
        signer_ready=True,
    )
    assert allowed.allowed is True
    emergency = evaluate_live_gate(
        mode="emergency_suspension",
        live_trading_enabled=True,
        signer_enabled=True,
        signer_ready=True,
    )
    assert emergency.allowed is False
    assert "emergency_suspension_blocks_broadcast" in emergency.reasons


def test_solana_signature_insertion_preserves_message() -> None:
    message = b"\x01" + b"\x02" * 8
    unsigned = encode_shortvec(1) + (b"\x00" * 64) + message
    signature = b"\x11" * 64
    signed = insert_signature(unsigned, signature)
    assert message_bytes(signed) == message
    count, offset = decode_shortvec(signed)
    assert count == 1
    assert signed[offset : offset + 64] == signature


def test_nonce_reservation_never_rewinds_below_chain() -> None:
    assert next_nonce(stored_next=None, observed_pending=7) == 7
    assert next_nonce(stored_next=4, observed_pending=7) == 7
    assert next_nonce(stored_next=9, observed_pending=7) == 9
    assert release_unsubmitted(reserved=9, next_nonce=10, submitted=False) == 9
    assert release_unsubmitted(reserved=9, next_nonce=10, submitted=True) == 10


def test_eip1559_round_trip_and_raw_signature_recovery() -> None:
    unsigned = unsigned_eip1559(
        chain_id=1,
        nonce=3,
        max_priority_fee=1_000_000_000,
        max_fee=30_000_000_000,
        gas_limit=120_000,
        to="0x7a250d5630B4cF539739dF2C5dAcb4c659F2488D",
        value=10**15,
        data=bytes.fromhex("7ff36ab5"),
    )
    secret = bytes.fromhex("11" * 32)
    raw = sign_evm_raw(keccak256(unsigned), secret)
    assert len(raw) == 65
    recovered = recover_evm_public_key(
        keccak256(unsigned),
        int.from_bytes(raw[:32], "big"),
        int.from_bytes(raw[32:64], "big"),
        raw[64],
    )
    assert recovered == evm_public_key(secret)
    signed = signed_eip1559(unsigned, raw)
    assert signed.startswith(b"\x02")
    assert signed != unsigned


def test_base58_public_key_round_trip_length() -> None:
    encoded = b58encode(bytes.fromhex("00" * 31 + "01"))
    assert encoded.startswith("1")
    assert "0" not in encoded


def test_evm_swap_calldata_and_preparatory_payloads() -> None:
    buy = swap_exact_eth_for_tokens_data(
        amount_out_min=100,
        path=[
            "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2",
            "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
        ],
        recipient="0x7a250d5630B4cF539739dF2C5dAcb4c659F2488D",
        deadline=1_700_000_000,
    )
    sell = swap_exact_tokens_for_eth_data(
        amount_in=50,
        amount_out_min=10,
        path=[
            "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
            "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2",
        ],
        recipient="0x7a250d5630B4cF539739dF2C5dAcb4c659F2488D",
        deadline=1_700_000_000,
    )
    v3 = exact_input_single_data(
        token_in="0x4200000000000000000000000000000000000006",
        token_out="0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
        fee=3000,
        recipient="0x2626664c2603336E57B271c5C0b26F421741e481",
        amount_in=10**15,
        amount_out_min=1,
    )
    assert buy.startswith("0xb6f9de95")
    assert sell.startswith("0x791ac947")
    assert v3.startswith("0x04e45aaf")
    assert is_preparatory_evm_payload("0x095ea7b3" + "00" * 64)
    assert is_preparatory_evm_payload("0xd0e30db0")
    assert not is_preparatory_evm_payload("0x2e1a7d4d" + "00" * 32)
    assert not is_preparatory_evm_payload(buy)
    # Selector bytes buried later in a swap payload must not skip consume.
    assert not is_preparatory_evm_payload(buy + "095ea7b3")
