"""Decode unsigned transactions and reject anything outside the swap allow-list."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from typing import Any

import httpx

from mtip.config import Settings
from mtip.mle.adapters.evm import EVM_EXECUTION, PREPARATORY_SELECTORS
from mtip.mle.evm_tx import _decode_list
from mtip.mle.solana_tx import b58encode, decode_shortvec, decode_transaction, message_bytes

SWAP_SELECTORS = frozenset({"b6f9de95", "791ac947", "04e45aaf"})
ALLOWED_EVM_SELECTORS = SWAP_SELECTORS | frozenset(PREPARATORY_SELECTORS)

SOLANA_SWAP_PROGRAMS = frozenset(
    {
        "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4",
        "JUP4Fb2cqiRUcaTHdrPC8h2gNsA2ETXiPDD33WcGuJB",
    }
)
SOLANA_SUPPORT_PROGRAMS = frozenset(
    {
        "11111111111111111111111111111111",
        "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
        "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb",
        "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL",
        "ComputeBudget111111111111111111111111111111",
        "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr",
        "Memo1UhkJRfHyvLMcVucJwxXeuD728EqVDDwQDxFMNo",
    }
)
# Spot venues Jupiter can route through. A swap must still invoke a Jupiter program.
SOLANA_ROUTE_PROGRAMS = frozenset(
    {
        "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB",
        "MEME4gfGe6itEpxgM1xaBVmiFF5XuCTc4oVXUE5w56F",
        "StaKE6XNKVVhG8Qu9hDJBqCW3eRe7MDGLz17nJZetLT",
        "ghosty4ZU1Qk1HN7Ymz4pZ15QfspzJZgSYFkdKN6ZLK",
        "DRVSpZ2YUYYKgZP8XtLhAGtT1zYSCKzeHfb4DgRnrgqD",
        "DSwpgjMvXhtGn6BsbqmacdBZyfLj6jSWf3HJpdJtmg6N",
        "MNFSTqtC93rEfYHB6hF82sKdZpUDFWkViLByLd1k1Ms",
        "5R1uFyEE4oxqkm7hJDqHq6gXaLVF9dxeF3LF4yz1sfLP",
        "QuaNtZsgYRe5Z9Bk4LZ4cTD9tbkVoyCNf1R2BN9bBDv",
        "BiSoNHVpsVZW2F7rx2eQ59yQwKxzU5NvBcmKshCSUypi",
        "PSwapMdSai8tjrEXcxFeQth87xC4rRsa4VA5mhGhXkP",
        "FLUXubRmkEi2q6K3Y9kBPg9248ggaZVsoSFhtJHSrm1X",
        "HYEXCHtHkBagdStcJCp3xbbb9B7sdMdWXFNj6mdsG4hn",
        "so1f7APRw5pJ5iNJrM9g5X9tQgXzk8kMUnXxDNdt99b",
        "vVoLTRjQmtFpiYoegx285Ze4gsLJ8ZxgFKVcuvmG1a8",
        "DNL1tgEj3nJovHw9jtyCCQD3arssCJzkmpDizknwzey4",
        "MSwapi3WhNKMUGm9YrxGhypgUEt7wYQH3ZgG32XoWzH",
        "LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj",
        "MERLuDFBMmsHnsBPZw2sDQZHvXFMwp8EdjudcU2HKky",
        "HADRoNbLovyqhCsocfYQYB7QdfCAAinN9HTePvBCVDQ8",
        "SCALEwAvEK5gtkdHiFzXfPgtk2YwJxPDzaV3aDmR7tA",
        "stkitrT1Uoy18Dk1fTrgPw8W6MVzoCfYoAFT4MLsmhq",
        "ALPHAQmeA7bjrVuccPsYPiCvsi428SNwte66Srvs4pHA",
        "riptK81hDxhe5pW5jSzSM9iRA8azgEgLJ4dXkPtBS7j",
        "9H6tua7jkLhdm3w8BvgpTn5LZNU7g4ZynDmCiNN3q6Rp",
        "fd3nMFYTQjX1yr5ER8u7tPdHJB7qt8RpDpNtLQX2Br5",
        "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C",
        "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG",
        "MoonCVVNZFSYkqNXP6bxHLPL6QQJiMagDL3qcqUQTrG",
        "SSwpkEEcbUqx4vtoEByFjSkhKdCT862DNVb52nZg1UZ",
        "boop8hVGQGqehUK2iVEMEnMrL5RbjywRzHKBmBE7ry4",
        "5ocnV1qiCgaQR8Jb8xWnVbApfaygJ8tNoZfgPwsgx9kx",
        "SPoo1Ku8WFXoNDMHPsrGSTSG1Y47rzgn41SLUNakuHy",
        "SwaPpA9LAaLfeLi3a68M4DjnLqgtticKg6CnyNwgAC8",
        "un27kVAKYscfzvrkNeYkNZ74tW9o4txuArAweftjakw",
        "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA",
        "dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN",
        "omnixgS8fnqHfCcTGKWj6JtKjzpJZ1Y5y9pyFkQDkYE",
        "pegVkBpfR9GFi5Jaa9YXAHACyM9CzCNvhc5bf8GWNyW",
        "FUTARELBfJfQ8RDGhg1wdhddq1odMAJUePHFuBYfUxKq",
        "FW6zUqn4iKRaeopwwhwsquTY6ABWLLgjxtrC3VPnaWBf",
        "Dooar9JkhdZ7J3LHN3A7YCuoGRUggXhQaG4kijfLGU2j",
        "ojh19ojaKduoJZuaJADhcVGp4xt1TcdAvZmpVsCorch",
        "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo",
        "AQU1FRd7papthgdrwPTTq5JacJh8YtwEXaBfKU3bTz45",
        "5JsSAL3kJDUWD4ZveYXYZmgm1eVqueesTZVdAvtZg8cR",
        "HEAVENoP2qxoeuF8Dj2oT1GHEnu49U5mJYkdeC8BAX2o",
        "HumaXepHnjaRCpjYTokxY4UtaJcmx41prQ8cxGmFC5fn",
        "1qbkdrr3z4ryLA7pZykqxvxWPoeifcVKo6ZG9CfkvVE",
        "HyaB3W9q6XdA5xwpU4XnSZV94htfmbmqJXZcEbRaJutt",
        "jupZ4m2GqUCJ5iueMfzQf8khFfH31d4XAQt3RzCT9Vd",
        "endoLNCKTqDn8gSVnN2hDdpgACUPWHZTwoYnnMybpAT",
        "QUayE6nexQWYNZAEqfN8FxoNwQDSu3CAzT2qq9J1ArG",
        "dPro1D5wiqnGMH8vMDG23jh35btTHoWdyqXjqkqxe8n",
        "swapFpHZwjELNnjvThjajtiVmkz3yPQEHjLtka2fwHW",
        "REALQqNEomY6cQGZJUGwywTBD2UmDT32rZcNnfxQ5N2",
        "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8",
        "ZERor4xhbUycZ6gb9ntrhqscUcZmAbQDjEAtCf4hbZY",
        "HpNfyc2Saw7RKkQd8nEL4khUcuPhQ7WwY1B2qjx8jxFq",
        "43fZGRtmEsP7ExnJE1dbTbNjaP1ncvVmMPusSeksWGEj",
        "SP12tWFxD9oJsVWNavTTBZvMbA6gkAmxtVgxdqvyvhY",
        "BSwp6bEBihVLdqJRKGgzjcGLHkcTuzmSo1TQkHepzH8p",
        "5uawA6ehYTu69Ggvm3LSK84qFawPKxbWgfngwj15NRJ",
        "swapNyd8XiQwJ6ianp9snpu4brUqFxadzvHebnAXjJZ",
        "Archer8kgiavM61GyusMzaaS2ft5sALtNsD1HxkUPMhy",
        "9VX8EKBg6vM6tA68xaDsPkbrx26XConZjkQmhVApUptc",
        "DjVE6JNiYqPL2QXyCUUh8rNjHrbz9hXHNYt99MQ59qw1",
        "CarrotwivhMpDnm27EHmRLeQ683Z1PufuqEmBZvD282s",
        "FLUX6xBayGxLX9UcimVRxXFMHH6q43mAbRvDzSpCsvfK",
        "9W959DqEETiGZocYWCQPaJ6sBmUzgfxXfqGeTEdp3aQP",
        "3TK9D8aoBFYjYZtKCjciPrVrRStsnvo7KmpcJqDavpaU",
        "NUMERUNsFCP3kuNmWZuXtm1AaQCPj9uw6Guv2Ekoi5P",
        "TessVdML9pBGgG9yGks7o4HewRaXVAMuoVj4x83GLQH",
        "SPMBzsVUuoHA4Jm6KunbsotaahvVikZs1JyTW6iJvbn",
        "opnb2LAfJYbRMAHHvqjCwQxanZn7ReEHp1k81EohpZb",
        "SV2EYYJyRz2YhfXwXnhNAevDEui5Q6yrfyo13WtupPF",
        "goonuddtQRrWqqn5nFyczVKaie28f3kDkHWkHtURSLE",
        "B72M6nyCLFgWiJtAN4naUTminMiTmyGcEqQHXwVeRdht",
        "SCoRcH8c2dpjvcJD6FiPbCSQyQgu3PcUAWj2Xxx3mqn",
        "srAMMzfVHVAtgSJc8iH6CfKzuWuUTzLHVCE81QU1rgi",
        "HBVw6bZtcCaezhcBrmfyXBSBRWCdv72271xQ4GPvms2z",
        "DecZY86MU5Gj7kppfUCEmd4LbXXuyZH1yHaP2NTqdiZB",
        "SSwapUtytfBdBn1b9NUGG6foMVPtcWgpRU32HToDUZr",
        "AMM55ShdkoGRB5jVYPjWziwk8m5MpwyDgsMWHaMSQWH6",
        "5U3EU2ubXtK84QcRjWVmYt9RaDyA8gKxdUrPFXmZyaki",
        "SCALEWoRSpVZpMRqHEcDfNvBh3nUSe34jDr9r689gLa",
        "2DNbzPochEcyCcWMbL4d9S3u9QqQEj5bbe6cSZFvKsbh",
        "8ZoPDsvLWXthQaZz6aJJEWNFBZKk2ePuygi6LHT7F7Hh",
        "DEXYosS6oEGvk8uCDayvwEZz4qEyDJRf9nFgYCaqPMTm",
        "Gswppe6ERWKpUTXvRPfXdzHhiCyJvLadVvXGfdpBqcE1",
        "save8RQVPMWNTzU18t3GBvBkN9hT7jsGjiCQ28FpD9H",
        "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc",
        "CURVEmPpijXDTNdqrA9PGP1io2rkgiVXH26xdXVGLLfz",
        "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK",
        "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P",
        "RiseP9yY3UnMxd1df7mgGJiR39frg9QGsr1ro3zxrDq",
        "84qj5FPZZdXkQy8mfowyg6RBZ3XKuTds6XS4ZYT1sfDX",
        "FLiNTXPwppyoJabCoxc2uiiRygAHpmMXajiDXo2Ub1z",
        "CiQPQrmQh6BPhb9k7dFnsEs5gKPgdrvNKFc5xie5xVGd",
    }
)
SOLANA_ALLOWED_PROGRAMS = SOLANA_SWAP_PROGRAMS | SOLANA_SUPPORT_PROGRAMS | SOLANA_ROUTE_PROGRAMS
LOOKUP_TABLE_META_SIZE = 56
LOOKUP_TABLE_PROGRAM = "AddressLookupTab1e1111111111111111111111111"


@dataclass(frozen=True, slots=True)
class InspectionResult:
    ok: bool
    reason: str
    preparatory: bool = False


def inspect_unsigned_transaction(
    *,
    chain_slug: str,
    unsigned_payload: str | None,
    wallet_address: str | None,
    resolved_lookups: dict[str, list[str]] | None = None,
) -> InspectionResult:
    if not unsigned_payload:
        return InspectionResult(False, "unsigned_payload_required")
    if not wallet_address:
        return InspectionResult(False, "authorization_wallet_unbound")
    if chain_slug == "solana":
        return _inspect_solana(unsigned_payload, wallet_address, resolved_lookups)
    if chain_slug in EVM_EXECUTION:
        return _inspect_evm(chain_slug, unsigned_payload, wallet_address)
    return InspectionResult(False, "transaction_inspection_unsupported_for_chain")


def solana_lookup_tables(unsigned_payload: str) -> list[str]:
    message = message_bytes(decode_transaction(unsigned_payload))
    parsed = _parse_solana_message(message, None)
    return [item["account"] for item in parsed["lookups"]]


async def resolve_solana_lookup_tables(
    settings: Settings, tables: list[str]
) -> dict[str, list[str]] | None:
    if not tables:
        return {}
    resolved: dict[str, list[str]] = {}
    endpoints = settings.solana_rpc_endpoints()
    async with httpx.AsyncClient(timeout=settings.provider_timeout_seconds) as client:
        for table in tables:
            addresses = await _fetch_lookup_table(client, endpoints, table)
            if addresses is None:
                return None
            resolved[table] = addresses
    return resolved


def evm_call_selector(unsigned_payload: str | None) -> str | None:
    decoded = _evm_call(unsigned_payload)
    if decoded is not None:
        data = decoded["data"]
        if isinstance(data, bytes) and len(data) >= 4:
            return data[:4].hex()
        return None
    if not unsigned_payload:
        return None
    text = unsigned_payload.strip()
    raw_hex = text[2:] if text.startswith(("0x", "0X")) else text
    if len(raw_hex) < 8 or len(raw_hex) % 2:
        return None
    try:
        raw = bytes.fromhex(raw_hex)
    except ValueError:
        return None
    if raw.startswith(b"\x02") or len(raw) < 4:
        return None
    return raw[:4].hex()


def _inspect_evm(chain_slug: str, unsigned_payload: str, wallet_address: str) -> InspectionResult:
    decoded = _evm_call(unsigned_payload)
    if decoded is None:
        return InspectionResult(False, "evm_transaction_undecodable")
    data = decoded["data"]
    if not isinstance(data, bytes):
        return InspectionResult(False, "evm_transaction_undecodable")
    selector = data[:4].hex() if len(data) >= 4 else ""
    if selector not in ALLOWED_EVM_SELECTORS:
        return InspectionResult(False, "evm_selector_not_allowed")
    destination_raw = decoded["to"]
    if not isinstance(destination_raw, str):
        return InspectionResult(False, "evm_transaction_undecodable")
    destination = destination_raw.lower()
    config = EVM_EXECUTION[chain_slug]
    router = config["swap_router"].lower()
    wrapped = config["wrapped_native"].lower()
    preparatory = selector in PREPARATORY_SELECTORS
    if selector in SWAP_SELECTORS and destination != router:
        return InspectionResult(False, "evm_swap_destination_not_allowed")
    if selector == "d0e30db0" and destination != wrapped:
        return InspectionResult(False, "evm_wrap_destination_not_allowed")
    if selector == "2e1a7d4d" and destination != wrapped:
        return InspectionResult(False, "evm_unwrap_destination_not_allowed")
    if selector == "095ea7b3":
        spender = _address_word(data, 4)
        if spender is None or spender != router:
            return InspectionResult(False, "evm_approve_spender_not_allowed")
    if selector in SWAP_SELECTORS:
        recipient = _swap_recipient(selector, data)
        if recipient is None or recipient != wallet_address.lower():
            return InspectionResult(False, "evm_swap_recipient_mismatch")
    return InspectionResult(True, "transaction_inspection_passed", preparatory=preparatory)


def _inspect_solana(
    unsigned_payload: str,
    wallet_address: str,
    resolved_lookups: dict[str, list[str]] | None,
) -> InspectionResult:
    try:
        message = message_bytes(decode_transaction(unsigned_payload))
        parsed = _parse_solana_message(message, resolved_lookups)
    except (ValueError, IndexError):
        return InspectionResult(False, "solana_transaction_undecodable")
    if parsed["lookups"] and resolved_lookups is None:
        return InspectionResult(False, "solana_lookup_resolution_required")
    accounts = parsed["accounts"]
    if not accounts:
        return InspectionResult(False, "solana_fee_payer_missing")
    if accounts[0] != wallet_address:
        return InspectionResult(False, "solana_fee_payer_mismatch")
    programs = parsed["programs"]
    if not programs:
        return InspectionResult(False, "solana_instructions_missing")
    unknown = [program for program in programs if program not in SOLANA_ALLOWED_PROGRAMS]
    if unknown:
        return InspectionResult(False, "solana_program_not_allowed")
    if not any(program in SOLANA_SWAP_PROGRAMS for program in programs):
        return InspectionResult(False, "solana_swap_program_missing")
    return InspectionResult(True, "transaction_inspection_passed")


def _evm_call(unsigned_payload: str | None) -> dict[str, object] | None:
    if not unsigned_payload:
        return None
    text = unsigned_payload.strip()
    if text.startswith("{"):
        return None
    raw_hex = text[2:] if text.startswith(("0x", "0X")) else text
    try:
        raw = bytes.fromhex(raw_hex)
    except ValueError:
        return None
    if not raw.startswith(b"\x02"):
        return None
    try:
        fields = _decode_list(raw[1:])
    except (ValueError, IndexError):
        return None
    if len(fields) < 8:
        return None
    to_raw = fields[5]
    data_raw = fields[7]
    if not isinstance(to_raw, bytes) or len(to_raw) != 20:
        return None
    if isinstance(data_raw, int):
        data = b"" if data_raw == 0 else data_raw.to_bytes((data_raw.bit_length() + 7) // 8, "big")
    elif isinstance(data_raw, bytes):
        data = data_raw
    else:
        return None
    return {"to": "0x" + to_raw.hex(), "data": data}


def _address_word(data: bytes, offset: int) -> str | None:
    word = data[offset : offset + 32]
    if len(word) != 32:
        return None
    return "0x" + word[-20:].hex()


def _swap_recipient(selector: str, data: bytes) -> str | None:
    if selector == "04e45aaf":
        return _address_word(data, 4 + 32 * 3)
    if selector in {"b6f9de95", "791ac947"}:
        return _address_word(data, 4 + 32)
    return None


def _parse_solana_message(
    message: bytes, resolved_lookups: dict[str, list[str]] | None
) -> dict[str, Any]:
    offset = 0
    versioned = bool(message[0] & 0x80)
    if versioned:
        if message[0] & 0x7F != 0:
            raise ValueError("unsupported solana message version")
        offset = 1
    if offset + 3 > len(message):
        raise ValueError("truncated header")
    offset += 3
    account_count, offset = decode_shortvec(message, offset)
    static_accounts: list[str] = []
    for _ in range(account_count):
        key = message[offset : offset + 32]
        if len(key) != 32:
            raise ValueError("truncated account key")
        static_accounts.append(b58encode(key))
        offset += 32
    if offset + 32 > len(message):
        raise ValueError("truncated blockhash")
    offset += 32
    instruction_count, offset = decode_shortvec(message, offset)
    program_indexes: list[int] = []
    for _ in range(instruction_count):
        if offset >= len(message):
            raise ValueError("truncated instruction")
        program_indexes.append(message[offset])
        offset += 1
        account_index_count, offset = decode_shortvec(message, offset)
        offset += account_index_count
        data_len, offset = decode_shortvec(message, offset)
        offset += data_len
        if offset > len(message):
            raise ValueError("truncated instruction body")
    lookups: list[dict[str, object]] = []
    if versioned:
        lookup_count, offset = decode_shortvec(message, offset)
        for _ in range(lookup_count):
            key = message[offset : offset + 32]
            if len(key) != 32:
                raise ValueError("truncated lookup table")
            offset += 32
            writable_count, offset = decode_shortvec(message, offset)
            writable = list(message[offset : offset + writable_count])
            if len(writable) != writable_count:
                raise ValueError("truncated lookup indexes")
            offset += writable_count
            readonly_count, offset = decode_shortvec(message, offset)
            readonly = list(message[offset : offset + readonly_count])
            if len(readonly) != readonly_count:
                raise ValueError("truncated lookup indexes")
            offset += readonly_count
            lookups.append({"account": b58encode(key), "writable": writable, "readonly": readonly})
    accounts = list(static_accounts)
    if lookups:
        if resolved_lookups is None:
            return {
                "accounts": accounts,
                "programs": [],
                "lookups": lookups,
            }
        loaded_writable: list[str] = []
        loaded_readonly: list[str] = []
        for lookup in lookups:
            table = resolved_lookups.get(str(lookup["account"]))
            if table is None:
                raise ValueError("lookup table was not resolved")
            writable_indexes = lookup["writable"]
            readonly_indexes = lookup["readonly"]
            if not isinstance(writable_indexes, list) or not isinstance(readonly_indexes, list):
                raise ValueError("lookup indexes are invalid")
            for index in writable_indexes:
                if not isinstance(index, int) or index >= len(table):
                    raise ValueError("lookup index is outside the table")
                loaded_writable.append(table[index])
            for index in readonly_indexes:
                if not isinstance(index, int) or index >= len(table):
                    raise ValueError("lookup index is outside the table")
                loaded_readonly.append(table[index])
        accounts.extend(loaded_writable)
        accounts.extend(loaded_readonly)
    programs: list[str] = []
    for program_index in program_indexes:
        if program_index >= len(accounts):
            raise ValueError("program index uses an unresolved lookup")
        programs.append(accounts[program_index])
    return {"accounts": accounts, "programs": programs, "lookups": lookups}


async def _fetch_lookup_table(
    client: httpx.AsyncClient, endpoints: list[str], table: str
) -> list[str] | None:
    for url in endpoints:
        try:
            response = await client.post(
                url,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "getAccountInfo",
                    "params": [table, {"encoding": "base64", "commitment": "confirmed"}],
                },
            )
            payload = response.json()
        except (httpx.HTTPError, ValueError):
            continue
        value = payload.get("result", {}).get("value") if isinstance(payload, dict) else None
        if not isinstance(value, dict) or value.get("owner") != LOOKUP_TABLE_PROGRAM:
            continue
        data = value.get("data")
        encoded = data[0] if isinstance(data, list) and data else None
        if not isinstance(encoded, str):
            continue
        try:
            raw = base64.b64decode(encoded, validate=True)
        except ValueError:
            continue
        body = raw[LOOKUP_TABLE_META_SIZE:]
        if len(body) % 32:
            continue
        return [b58encode(body[index : index + 32]) for index in range(0, len(body), 32)]
    return None
