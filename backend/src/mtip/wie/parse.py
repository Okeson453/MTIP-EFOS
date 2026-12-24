"""Parse jsonParsed Solana transactions into observed transfers and token deltas."""

from __future__ import annotations

from typing import Any

from mtip.chains.solana.adapter import WRAPPED_SOL
from mtip.htis.parse import _account_keys
from mtip.wie.types import NATIVE_SOL, STABLECOIN_MINTS, is_infrastructure_address


def is_truncated_raw(raw: dict[str, Any] | None) -> bool:
    if not isinstance(raw, dict):
        return True
    if raw.get("truncated") is True:
        return True
    keys = _account_keys(raw)
    return not keys


def _instructions(raw: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    message = raw.get("transaction")
    inner = message.get("message") if isinstance(message, dict) else None
    top = inner.get("instructions") if isinstance(inner, dict) else None
    if isinstance(top, list):
        rows.extend(item for item in top if isinstance(item, dict))
    meta = raw.get("meta")
    groups = meta.get("innerInstructions") if isinstance(meta, dict) else None
    if isinstance(groups, list):
        for group in groups:
            if not isinstance(group, dict):
                continue
            nested = group.get("instructions")
            if isinstance(nested, list):
                rows.extend(item for item in nested if isinstance(item, dict))
    return rows


def _token_account_owners(raw: dict[str, Any]) -> dict[str, dict[str, str]]:
    """Map token account address -> {owner, mint} from pre/post balances."""
    mapping: dict[str, dict[str, str]] = {}
    keys = _account_keys(raw)
    meta = raw.get("meta")
    if not isinstance(meta, dict):
        return mapping
    for field in ("preTokenBalances", "postTokenBalances"):
        rows = meta.get(field)
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            owner = row.get("owner")
            mint = row.get("mint")
            index = row.get("accountIndex")
            if not isinstance(owner, str) or not isinstance(mint, str):
                continue
            if not isinstance(index, int) or index < 0 or index >= len(keys):
                continue
            mapping[keys[index]] = {"owner": owner, "mint": mint}
    return mapping


def _owner_deltas(raw: dict[str, Any]) -> list[dict[str, Any]]:
    meta = raw.get("meta")
    if not isinstance(meta, dict):
        return []
    pre: dict[tuple[str, str], int] = {}
    post: dict[tuple[str, str], int] = {}

    def _ingest(rows: object, target: dict[tuple[str, str], int]) -> None:
        if not isinstance(rows, list):
            return
        for row in rows:
            if not isinstance(row, dict):
                continue
            owner = row.get("owner")
            mint = row.get("mint")
            ui = row.get("uiTokenAmount")
            amount = ui.get("amount") if isinstance(ui, dict) else None
            if not isinstance(owner, str) or not isinstance(mint, str) or amount is None:
                continue
            try:
                qty = int(str(amount))
            except ValueError:
                continue
            key = (owner, mint)
            target[key] = target.get(key, 0) + qty

    _ingest(meta.get("preTokenBalances"), pre)
    _ingest(meta.get("postTokenBalances"), post)
    deltas: list[dict[str, Any]] = []
    for owner, mint in sorted(set(pre) | set(post)):
        change = post.get((owner, mint), 0) - pre.get((owner, mint), 0)
        if change == 0:
            continue
        deltas.append({"owner": owner, "mint": mint, "delta": change})
    return deltas


def _parsed_info(instruction: dict[str, Any]) -> tuple[str | None, str | None, dict[str, Any]]:
    program = instruction.get("program")
    parsed = instruction.get("parsed")
    if not isinstance(parsed, dict):
        return (program if isinstance(program, str) else None), None, {}
    kind = parsed.get("type")
    info = parsed.get("info")
    return (
        program if isinstance(program, str) else None,
        kind if isinstance(kind, str) else None,
        info if isinstance(info, dict) else {},
    )


def _asset_for_mint(mint: str | None) -> str:
    if mint is None or mint == WRAPPED_SOL:
        return WRAPPED_SOL if mint == WRAPPED_SOL else NATIVE_SOL
    if mint in STABLECOIN_MINTS:
        return mint
    return mint


def parse_transaction_evidence(
    raw: dict[str, Any] | None,
    *,
    tx_hash: str | None = None,
    status: str | None = None,
    block_time: str | None = None,
    slot: int | None = None,
) -> dict[str, Any]:
    """Return observed transfers. Truncated or unparsed payloads stay unused."""
    if is_truncated_raw(raw) or not isinstance(raw, dict):
        return {
            "parsed": False,
            "reason": "Transaction payload was truncated or missing account keys.",
            "status": status or "unknown",
            "tx_hash": tx_hash,
            "transfers": [],
            "token_deltas": [],
            "signers": [],
            "account_keys": [],
            "slot": slot,
            "block_time": block_time,
        }
    meta_obj = raw.get("meta")
    meta: dict[str, Any] = meta_obj if isinstance(meta_obj, dict) else {}
    failed = meta.get("err") is not None or status == "failed"
    keys = _account_keys(raw)
    signers: list[str] = []
    message = raw.get("transaction")
    inner = message.get("message") if isinstance(message, dict) else None
    account_keys = inner.get("accountKeys") if isinstance(inner, dict) else None
    if isinstance(account_keys, list):
        for item in account_keys:
            if isinstance(item, dict) and item.get("signer") is True:
                pubkey = item.get("pubkey")
                if isinstance(pubkey, str):
                    signers.append(pubkey)
    observed_slot = slot if slot is not None else raw.get("slot")
    observed_time = block_time
    if observed_time is None and isinstance(raw.get("blockTime"), int):
        observed_time = str(raw["blockTime"])
    if failed:
        return {
            "parsed": True,
            "reason": "Failed transactions are recorded and unused for relationship edges.",
            "status": "failed",
            "tx_hash": tx_hash,
            "transfers": [],
            "token_deltas": [],
            "signers": signers,
            "account_keys": keys,
            "slot": observed_slot if isinstance(observed_slot, int) else None,
            "block_time": observed_time,
        }

    owners = _token_account_owners(raw)
    transfers: list[dict[str, Any]] = []
    for instruction in _instructions(raw):
        program, kind, info = _parsed_info(instruction)
        if program == "system" and kind in {"transfer", "createAccount"}:
            source = info.get("source")
            destination = info.get("destination") or info.get("newAccount")
            lamports = info.get("lamports")
            if isinstance(source, str) and isinstance(destination, str) and source != destination:
                transfers.append(
                    {
                        "source": source,
                        "destination": destination,
                        "asset": NATIVE_SOL,
                        "amount": str(lamports) if lamports is not None else None,
                        "kind": "native",
                        "instruction": kind,
                    }
                )
        if program in {"spl-token", "spl-token-2022"} and kind in {"transfer", "transferChecked"}:
            source_acct = info.get("source")
            dest_acct = info.get("destination")
            mint = info.get("mint") if isinstance(info.get("mint"), str) else None
            source_owner = None
            dest_owner = None
            if isinstance(source_acct, str) and source_acct in owners:
                source_owner = owners[source_acct]["owner"]
                mint = mint or owners[source_acct]["mint"]
            if isinstance(dest_acct, str) and dest_acct in owners:
                dest_owner = owners[dest_acct]["owner"]
                mint = mint or owners[dest_acct]["mint"]
            authority = info.get("authority") or info.get("multisigAuthority")
            if source_owner is None and isinstance(authority, str):
                source_owner = authority
            if (
                isinstance(source_owner, str)
                and isinstance(dest_owner, str)
                and source_owner != dest_owner
            ):
                amount = None
                token_amount = info.get("tokenAmount")
                if isinstance(token_amount, dict) and token_amount.get("amount") is not None:
                    amount = str(token_amount["amount"])
                elif info.get("amount") is not None:
                    amount = str(info["amount"])
                transfers.append(
                    {
                        "source": source_owner,
                        "destination": dest_owner,
                        "asset": _asset_for_mint(mint),
                        "mint": mint,
                        "amount": amount,
                        "kind": "stablecoin" if mint in STABLECOIN_MINTS else "token",
                        "instruction": kind,
                    }
                )

    usable_transfers = [
        row
        for row in transfers
        if not is_infrastructure_address(row["source"])
        and not is_infrastructure_address(row["destination"])
    ]
    return {
        "parsed": True,
        "reason": None,
        "status": "confirmed",
        "tx_hash": tx_hash,
        "transfers": usable_transfers,
        "token_deltas": [
            row for row in _owner_deltas(raw) if not is_infrastructure_address(row["owner"])
        ],
        "signers": signers,
        "account_keys": keys,
        "slot": observed_slot if isinstance(observed_slot, int) else None,
        "block_time": observed_time,
    }
