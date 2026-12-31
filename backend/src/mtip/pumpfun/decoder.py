"""Decode Pump.fun create, buy, sell, and failure records from Solana transactions."""

from __future__ import annotations

from typing import Any

from mtip.pumpfun.codec import (
    decode_create_event,
    decode_trade_event,
    is_solana_address,
    program_data_blobs,
)
from mtip.pumpfun.constants import PUMPFUN_PROGRAM


def _account_keys(tx: dict[str, Any]) -> list[str]:
    message = ((tx.get("transaction") or {}).get("message") or {}) if "transaction" in tx else {}
    raw_keys = tx.get("account_keys") or message.get("accountKeys") or []
    keys: list[str] = []
    for item in raw_keys:
        if isinstance(item, str):
            keys.append(item)
        elif isinstance(item, dict) and isinstance(item.get("pubkey"), str):
            keys.append(item["pubkey"])
    return keys


def decode_transaction(tx: dict[str, Any]) -> dict[str, Any]:
    """Return normalized Pump.fun events from one confirmed or failed transaction."""
    logs = tx.get("log_messages")
    raw_meta = tx.get("meta")
    meta: dict[str, Any] = raw_meta if isinstance(raw_meta, dict) else {}
    if not isinstance(logs, list):
        raw_logs = meta.get("logMessages")
        logs = raw_logs if isinstance(raw_logs, list) else []
    log_messages = [line for line in logs if isinstance(line, str)]
    err = tx.get("err")
    if err is None and isinstance(tx.get("meta"), dict):
        err = tx["meta"].get("err")
    signature = tx.get("signature")
    if not isinstance(signature, str):
        signatures = (tx.get("transaction") or {}).get("signatures") or []
        signature = signatures[0] if signatures and isinstance(signatures[0], str) else None
    keys = _account_keys(tx)
    involves_program = PUMPFUN_PROGRAM in keys or any(
        PUMPFUN_PROGRAM in line for line in log_messages
    )
    instructions = [
        line.split("Instruction: ", 1)[1] for line in log_messages if "Instruction: " in line
    ]
    events: list[dict[str, Any]] = []
    for blob in program_data_blobs(log_messages):
        created = decode_create_event(blob)
        if created is not None:
            events.append(created)
            continue
        traded = decode_trade_event(blob)
        if traded is not None:
            events.append(traded)
    creates = [event for event in events if event["event"] == "create"]
    buys = [event for event in events if event["event"] == "buy"]
    sells = [event for event in events if event["event"] == "sell"]
    mint = None
    creator = None
    if creates:
        mint = creates[0].get("mint")
        creator = creates[0].get("creator")
    elif buys or sells:
        mint = (buys or sells)[0].get("mint")
    mint_valid = is_solana_address(mint) if mint else False
    creator_valid = is_solana_address(creator) if creator else False
    status = "failed" if err else "confirmed"
    return {
        "signature": signature,
        "slot": tx.get("slot"),
        "block_time": tx.get("block_time", tx.get("blockTime")),
        "status": status,
        "err": err,
        "fee_lamports": tx.get(
            "fee", (tx.get("meta") or {}).get("fee") if isinstance(tx.get("meta"), dict) else None
        ),
        "involves_pumpfun_program": involves_program,
        "instructions": instructions,
        "events": events,
        "creates": creates,
        "buys": buys,
        "sells": sells,
        "mint": mint if mint_valid else None,
        "creator": creator if creator_valid else None,
        "mint_valid": mint_valid,
        "creator_valid": creator_valid,
        "complete_instruction": any(
            name.lower() in {"migrate", "complete", "withdraw"} for name in instructions
        ),
        "source": "solana-rpc",
    }
