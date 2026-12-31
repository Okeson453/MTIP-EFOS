"""Bind an unsigned transaction to the authorized swap intent before signing."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from mtip.chains.factory import EVM_CHAINS
from mtip.mle.adapters.evm import EVM_EXECUTION, evm_calldata_selector
from mtip.mle.solana_tx import decode_shortvec, decode_transaction, message_bytes
from mtip.pumpfun.codec import b58decode, b58encode
from mtip.signer.canonical import CanonicalPayloadError, canonical_unsigned_bytes
from mtip.signer.simulation import _decode_unsigned_eip1559, _rlp_decode

SOLANA_PROGRAMS = frozenset(
    {
        "11111111111111111111111111111111",
        "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
        "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb",
        "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL",
        "ComputeBudget111111111111111111111111111111",
        "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr",
        "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4",
        "JUP4Fb2cqiRUcaTHdrPC8h2gNsA2ETXiPDD33WcGuJB",
    }
)
JUPITER_PROGRAMS = frozenset(
    {
        "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4",
        "JUP4Fb2cqiRUcaTHdrPC8h2gNsA2ETXiPDD33WcGuJB",
    }
)
SYSTEM_PROGRAM = "11111111111111111111111111111111"
TOKEN_PROGRAMS = frozenset(
    {
        "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
        "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb",
    }
)
WRAPPED_SOL = "So11111111111111111111111111111111111111112"
ASSOCIATED_TOKEN_PROGRAM = "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL"  # noqa: S105

EVM_SWAP_SELECTORS = frozenset(
    {
        "7ff36ab5",
        "18cbafe5",
        "38ed1739",
        "fb3bdb41",
        "8803dbee",
        "414bf389",
        "c04b8d59",
        "db3e2198",
        "f28c0498",
        "5ae401dc",
        "ac9650d8",
        "04e45aaf",
        "b858183f",
        "5023b4df",
        "09b81346",
        "b6f9de95",
        "791ac947",
    }
)
APPROVE_SELECTOR = "095ea7b3"
WRAP_SELECTOR = "d0e30db0"
MAX_EVM_GAS = 5_000_000
UNLIMITED_APPROVAL = (1 << 256) - 1


@dataclass(frozen=True, slots=True)
class IntentResult:
    ok: bool
    reason: str
    step: str = "swap"


def classify_payload_step(chain_slug: str, unsigned_payload: str | None) -> str:
    if chain_slug == "solana" or not unsigned_payload:
        return "swap"
    selector = evm_calldata_selector(unsigned_payload)
    if selector in {APPROVE_SELECTOR, WRAP_SELECTOR}:
        return "preparatory"
    return "swap"


def validate_transaction_intent(
    *,
    chain_slug: str,
    unsigned_payload: str | None,
    wallet_address: str | None,
    token_address: str | None,
    side: str | None,
) -> IntentResult:
    if not unsigned_payload:
        return IntentResult(False, "unsigned_payload_required")
    if not wallet_address:
        return IntentResult(False, "authorization_wallet_unbound")
    if not token_address:
        return IntentResult(False, "authorization_token_unbound")
    if chain_slug == "solana":
        return _validate_solana(unsigned_payload, wallet_address, token_address)
    if chain_slug in EVM_CHAINS:
        return _validate_evm(
            chain_slug,
            unsigned_payload,
            wallet_address=wallet_address,
            token_address=token_address,
            side=side,
        )
    return IntentResult(False, "transaction_intent_unsupported_for_chain")


def _validate_solana(
    unsigned_payload: str, wallet_address: str, token_address: str
) -> IntentResult:
    try:
        raw = decode_transaction(unsigned_payload)
        message = message_bytes(raw)
        parsed = _parse_solana_message(message)
    except (ValueError, IndexError):
        return IntentResult(False, "solana_transaction_undecodable")
    if wallet_address not in parsed["signers"]:
        return IntentResult(False, "solana_wallet_not_required_signer")
    mint = _pubkey(token_address)
    if mint is None:
        return IntentResult(False, "token_mint_unparseable")
    if mint not in parsed["accounts"] and token_address != WRAPPED_SOL:
        return IntentResult(False, "solana_token_mint_missing")
    if not parsed["instructions"]:
        return IntentResult(False, "solana_instructions_missing")
    if parsed.get("lookups") or any(item.get("unresolved") for item in parsed["instructions"]):
        return IntentResult(False, "solana_lookup_table_unresolved")
    programs = {item["program"] for item in parsed["instructions"]}
    unknown = sorted(programs - SOLANA_PROGRAMS)
    if unknown:
        return IntentResult(False, "solana_program_not_allowlisted")
    if not programs.intersection(JUPITER_PROGRAMS):
        return IntentResult(False, "solana_swap_program_missing")
    wallet = _pubkey(wallet_address)
    if wallet is None:
        return IntentResult(False, "authorization_wallet_unparseable")
    allowed_destinations = {wallet}
    wsol_ata = associated_token_address(wallet_address, WRAPPED_SOL)
    if wsol_ata is not None:
        allowed_destinations.add(wsol_ata)
    token_ata = associated_token_address(wallet_address, token_address)
    if token_ata is not None:
        allowed_destinations.add(token_ata)
    for instruction in parsed["instructions"]:
        reason = _check_solana_instruction(
            instruction,
            wallet=wallet,
            mint=mint,
            allowed_destinations=allowed_destinations,
        )
        if reason is not None:
            return IntentResult(False, reason)
    return IntentResult(True, "solana_intent_bound", "swap")


def _check_solana_instruction(
    instruction: dict[str, Any],
    *,
    wallet: bytes,
    mint: bytes,
    allowed_destinations: set[bytes],
) -> str | None:
    program = instruction["program"]
    data: bytes = instruction["data"]
    accounts: list[bytes] = instruction["accounts"]
    if program == SYSTEM_PROGRAM:
        if len(data) < 4:
            return "solana_system_instruction_undecodable"
        kind = int.from_bytes(data[:4], "little")
        if kind == 2:
            if len(accounts) < 2 or accounts[0] != wallet:
                return "solana_system_transfer_source_rejected"
            if accounts[1] not in allowed_destinations:
                return "solana_system_transfer_destination_rejected"
        elif kind not in {0, 1, 8}:
            return "solana_system_instruction_rejected"
        return None
    if program in TOKEN_PROGRAMS:
        if not data:
            return "solana_token_instruction_undecodable"
        kind = data[0]
        if kind == 4:
            return "solana_token_approve_rejected"
        if kind == 3:
            if len(accounts) < 3 or accounts[2] != wallet:
                return "solana_token_transfer_authority_rejected"
            if accounts[1] not in allowed_destinations:
                return "solana_token_transfer_destination_rejected"
        if kind == 12:
            if len(accounts) < 4 or accounts[3] != wallet:
                return "solana_token_transfer_authority_rejected"
            if accounts[1] != mint:
                return "solana_token_mint_mismatch"
            if accounts[2] not in allowed_destinations:
                return "solana_token_transfer_destination_rejected"
        if (
            kind == 9
            and accounts
            and accounts[-1] != wallet
            and accounts[0] not in (allowed_destinations)
        ):
            return "solana_close_account_destination_rejected"
        return None
    return None


def _validate_evm(
    chain_slug: str,
    unsigned_payload: str,
    *,
    wallet_address: str,
    token_address: str,
    side: str | None,
) -> IntentResult:
    del side
    try:
        raw = canonical_unsigned_bytes(chain_slug, unsigned_payload)
    except CanonicalPayloadError as exc:
        return IntentResult(False, str(exc))
    decoded = _decode_evm_transaction(raw)
    if decoded is None:
        return IntentResult(False, "evm_transaction_undecodable")
    expected_chain = EVM_CHAINS[chain_slug]["chain_id_numeric"]
    if decoded["chain_id"] != expected_chain:
        return IntentResult(False, "evm_chain_id_mismatch")
    if decoded["gas"] <= 0 or decoded["gas"] > MAX_EVM_GAS:
        return IntentResult(False, "evm_gas_limit_rejected")
    if decoded["nonce"] < 0:
        return IntentResult(False, "evm_nonce_rejected")
    config = EVM_EXECUTION.get(chain_slug)
    if config is None:
        return IntentResult(False, "evm_router_unconfigured")
    destination = decoded["to"].lower()
    selector = decoded["data"][:8].lower() if len(decoded["data"]) >= 8 else ""
    token = token_address.lower()
    router = config["swap_router"].lower()
    wrapped = config["wrapped_native"].lower()
    step = "preparatory" if selector in {APPROVE_SELECTOR, WRAP_SELECTOR} else "swap"
    if selector == APPROVE_SELECTOR:
        if destination != token:
            return IntentResult(False, "evm_approve_token_mismatch", step)
        if decoded["value"] != 0:
            return IntentResult(False, "evm_approve_value_rejected", step)
        spender, amount = _decode_approve(decoded["data"])
        if spender is None or amount is None:
            return IntentResult(False, "evm_approve_calldata_invalid", step)
        if spender.lower() != router:
            return IntentResult(False, "evm_approve_spender_rejected", step)
        if amount <= 0 or amount >= UNLIMITED_APPROVAL:
            return IntentResult(False, "evm_approve_amount_rejected", step)
        return IntentResult(True, "evm_approve_bound", step)
    if selector == WRAP_SELECTOR:
        if destination != wrapped:
            return IntentResult(False, "evm_wrap_destination_rejected", step)
        if decoded["value"] <= 0:
            return IntentResult(False, "evm_wrap_value_rejected", step)
        return IntentResult(True, "evm_wrap_bound", step)
    if destination != router:
        return IntentResult(False, "evm_swap_destination_rejected")
    if selector not in EVM_SWAP_SELECTORS:
        return IntentResult(False, "evm_instruction_not_allowlisted")
    if token[2:] not in decoded["data"].lower() and wrapped[2:] not in decoded["data"].lower():
        return IntentResult(False, "evm_swap_token_missing")
    recipient = _evm_swap_recipient(selector, decoded["data"])
    if recipient is None:
        return IntentResult(False, "evm_swap_recipient_undecodable")
    if recipient.lower() != wallet_address.lower():
        return IntentResult(False, "evm_swap_recipient_rejected")
    return IntentResult(True, "evm_swap_bound", "swap")


def _decode_evm_transaction(raw: bytes) -> dict[str, Any] | None:
    call = _decode_unsigned_eip1559(raw)
    if call is None or not raw or raw[0] != 0x02:
        return None
    try:
        items = _rlp_decode(raw[1:])
    except ValueError:
        return None
    if not isinstance(items, list) or len(items) < 8:
        return None
    chain_id = _rlp_int(items[0])
    nonce = _rlp_int(items[1])
    gas = _rlp_int(items[4])
    if chain_id is None or nonce is None or gas is None:
        return None
    data = call.get("data") or "0x"
    hex_data = data[2:] if data.startswith(("0x", "0X")) else data
    value_text = call.get("value") or "0x0"
    return {
        "chain_id": chain_id,
        "nonce": nonce,
        "gas": gas,
        "to": call["to"],
        "value": int(value_text, 16),
        "data": hex_data,
    }


def _evm_swap_recipient(selector: str, data_hex: str) -> str | None:
    words = {
        "b6f9de95": 2,
        "791ac947": 3,
        "04e45aaf": 3,
        "414bf389": 3,
    }
    index = words.get(selector)
    if index is None:
        return None
    start = 8 + (index * 64) + 24
    end = start + 40
    if len(data_hex) < end:
        return None
    return "0x" + data_hex[start:end]


def _decode_approve(data_hex: str) -> tuple[str | None, int | None]:
    if len(data_hex) < 8 + 128:
        return None, None
    spender = "0x" + data_hex[8 + 24 : 8 + 64]
    try:
        amount = int(data_hex[8 + 64 : 8 + 128], 16)
    except ValueError:
        return None, None
    return spender, amount


def _rlp_int(value: object) -> int | None:
    if isinstance(value, int):
        return value
    if isinstance(value, bytes):
        return int.from_bytes(value, "big") if value else 0
    return None


def _parse_solana_message(message: bytes) -> dict[str, Any]:
    offset = 0
    versioned = bool(message[0] & 0x80)
    if versioned:
        version = message[0] & 0x7F
        if version != 0:
            raise ValueError("unsupported solana message version")
        offset = 1
    if offset + 3 > len(message):
        raise ValueError("truncated header")
    required_signers = message[offset]
    offset += 3
    account_count, offset = decode_shortvec(message, offset)
    accounts: list[bytes] = []
    for _ in range(account_count):
        accounts.append(message[offset : offset + 32])
        if len(accounts[-1]) != 32:
            raise ValueError("truncated account")
        offset += 32
    if offset + 32 > len(message):
        raise ValueError("truncated blockhash")
    offset += 32
    instruction_count, offset = decode_shortvec(message, offset)
    instructions: list[dict[str, Any]] = []
    for _ in range(instruction_count):
        if offset >= len(message):
            raise ValueError("truncated instruction")
        program_index = message[offset]
        offset += 1
        account_index_count, offset = decode_shortvec(message, offset)
        indexes = list(message[offset : offset + account_index_count])
        offset += account_index_count
        data_len, offset = decode_shortvec(message, offset)
        data = message[offset : offset + data_len]
        offset += data_len
        unresolved = program_index >= len(accounts) or any(
            index >= len(accounts) for index in indexes
        )
        instructions.append(
            {
                "program": (
                    None if program_index >= len(accounts) else b58encode(accounts[program_index])
                ),
                "accounts": [accounts[index] for index in indexes if index < len(accounts)],
                "data": data,
                "unresolved": unresolved,
            }
        )
    lookups = 0
    if versioned:
        lookups, offset = decode_shortvec(message, offset)
        for _ in range(lookups):
            offset += 32
            writable, offset = decode_shortvec(message, offset)
            offset += writable
            readonly, offset = decode_shortvec(message, offset)
            offset += readonly
    signers = [b58encode(account) for account in accounts[:required_signers]]
    return {
        "accounts": accounts,
        "signers": signers,
        "instructions": instructions,
        "lookups": lookups,
    }


def _pubkey(value: str) -> bytes | None:
    try:
        raw = b58decode(value)
    except ValueError:
        return None
    if len(raw) != 32:
        return None
    return raw


def associated_token_address(owner: str, mint: str) -> bytes | None:
    owner_key = _pubkey(owner)
    mint_key = _pubkey(mint)
    program = _pubkey("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA")
    ata_program = _pubkey(ASSOCIATED_TOKEN_PROGRAM)
    if owner_key is None or mint_key is None or program is None or ata_program is None:
        return None
    for bump in range(255, -1, -1):
        digest = hashlib.sha256(
            owner_key + program + mint_key + bytes([bump]) + ata_program + b"ProgramDerivedAddress"
        ).digest()
        if not _ed25519_on_curve(digest):
            return digest
    return None


def _ed25519_on_curve(point: bytes) -> bool:
    if len(point) != 32:
        return False
    modulus = (1 << 255) - 19
    y = int.from_bytes(point, "little") & ((1 << 255) - 1)
    if y >= modulus:
        return False
    y2 = (y * y) % modulus
    u = (y2 - 1) % modulus
    v = (121665 * y2 + 1) % modulus
    v3 = pow(v, 3, modulus)
    v7 = pow(v, 7, modulus)
    x2 = (u * v3 * pow((u * v7) % modulus, (modulus - 5) // 8, modulus)) % modulus
    vx2 = (v * x2) % modulus
    if vx2 == u:
        return True
    if vx2 == (-u) % modulus:
        return x2 != 0
    return False
