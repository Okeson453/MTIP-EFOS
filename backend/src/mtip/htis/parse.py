"""Parse Solana jsonParsed transactions into wallet token and quote deltas."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from mtip.chains.solana.adapter import WRAPPED_SOL
from mtip.htis.types import QUOTE_MINTS


def _decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _account_keys(raw: dict[str, Any]) -> list[str]:
    message = raw.get("transaction")
    if not isinstance(message, dict):
        return []
    inner = message.get("message")
    if not isinstance(inner, dict):
        return []
    keys = inner.get("accountKeys")
    if not isinstance(keys, list):
        return []
    addresses: list[str] = []
    for item in keys:
        if isinstance(item, str):
            addresses.append(item)
        elif isinstance(item, dict) and isinstance(item.get("pubkey"), str):
            addresses.append(item["pubkey"])
    return addresses


def _token_balances(rows: object, wallet: str) -> dict[str, Decimal]:
    balances: dict[str, Decimal] = {}
    if not isinstance(rows, list):
        return balances
    for row in rows:
        if not isinstance(row, dict) or row.get("owner") != wallet:
            continue
        mint = row.get("mint")
        amount = None
        ui = row.get("uiTokenAmount")
        if isinstance(ui, dict):
            amount = _decimal(ui.get("amount"))
        if isinstance(mint, str) and amount is not None:
            balances[mint] = balances.get(mint, Decimal("0")) + amount
    return balances


def parse_wallet_transaction(raw: dict[str, Any] | None, wallet: str) -> dict[str, Any]:
    """Return observed deltas. Missing chain fields stay explicit rather than inferred."""
    if not isinstance(raw, dict):
        return {
            "parsed": False,
            "reason": "Transaction payload was not available.",
            "status": "unknown",
            "token_deltas": {},
            "sol_delta_lamports": None,
            "fee_lamports": None,
        }
    meta_obj = raw.get("meta")
    meta: dict[str, Any] = meta_obj if isinstance(meta_obj, dict) else {}
    failed = meta.get("err") is not None
    pre = _token_balances(meta.get("preTokenBalances"), wallet)
    post = _token_balances(meta.get("postTokenBalances"), wallet)
    mints = set(pre) | set(post)
    token_deltas = {
        mint: str(post.get(mint, Decimal("0")) - pre.get(mint, Decimal("0")))
        for mint in sorted(mints)
        if post.get(mint, Decimal("0")) != pre.get(mint, Decimal("0"))
    }
    keys = _account_keys(raw)
    sol_delta = None
    if wallet in keys:
        index = keys.index(wallet)
        pre_bal = meta.get("preBalances")
        post_bal = meta.get("postBalances")
        if (
            isinstance(pre_bal, list)
            and isinstance(post_bal, list)
            and index < len(pre_bal)
            and index < len(post_bal)
        ):
            try:
                sol_delta = int(post_bal[index]) - int(pre_bal[index])
            except (TypeError, ValueError):
                sol_delta = None
    fee = meta.get("fee") if isinstance(meta.get("fee"), int) else None
    return {
        "parsed": True,
        "reason": None,
        "status": "failed" if failed else "confirmed",
        "token_deltas": token_deltas,
        "sol_delta_lamports": sol_delta,
        "fee_lamports": fee,
        "quote_mints": sorted(QUOTE_MINTS | {WRAPPED_SOL}),
    }


def _primary_quote(deltas: dict[str, Any]) -> tuple[str | None, Decimal | None]:
    best_mint: str | None = None
    best_qty: Decimal | None = None
    for mint, amount in deltas.items():
        if mint not in QUOTE_MINTS:
            continue
        qty = _decimal(amount)
        if qty is None or qty == 0:
            continue
        if best_qty is None or abs(qty) > abs(best_qty):
            best_mint = mint
            best_qty = qty
    return best_mint, best_qty


def classify_flow(parsed: dict[str, Any]) -> list[dict[str, Any]]:
    """Turn token deltas into buy/sell/transfer observations without inventing fills."""
    if parsed.get("status") == "failed" or not parsed.get("parsed"):
        return []
    raw_deltas = parsed.get("token_deltas")
    deltas = raw_deltas if isinstance(raw_deltas, dict) else {}
    quote_mint, quote_delta = _primary_quote(deltas)
    sol_delta = parsed.get("sol_delta_lamports")
    fee_raw = parsed.get("fee_lamports")
    fee = fee_raw if isinstance(fee_raw, int) else 0
    sol_ex_fee = None
    if isinstance(sol_delta, int):
        sol_ex_fee = sol_delta + fee
    flows: list[dict[str, Any]] = []
    for mint, amount in deltas.items():
        if mint in QUOTE_MINTS:
            continue
        qty = _decimal(amount)
        if qty is None or qty == 0:
            continue
        side = "buy" if qty > 0 else "sell"
        quote_spent = None
        used_quote = None
        quote_is_native_sol = False
        if side == "buy" and quote_delta is not None and quote_delta < 0 and quote_mint:
            quote_spent = abs(quote_delta)
            used_quote = quote_mint
        elif side == "sell" and quote_delta is not None and quote_delta > 0 and quote_mint:
            quote_spent = quote_delta
            used_quote = quote_mint
        elif side == "buy" and isinstance(sol_ex_fee, int) and sol_ex_fee < 0:
            quote_spent = Decimal(abs(sol_ex_fee))
            used_quote = WRAPPED_SOL
            quote_is_native_sol = True
        elif side == "sell" and isinstance(sol_ex_fee, int) and sol_ex_fee > 0:
            quote_spent = Decimal(sol_ex_fee)
            used_quote = WRAPPED_SOL
            quote_is_native_sol = True
        else:
            side = "transfer_in" if qty > 0 else "transfer_out"
        flows.append(
            {
                "mint": mint,
                "side": side,
                "quantity": str(abs(qty)),
                "quote_mint": used_quote,
                "quote_quantity": str(quote_spent) if quote_spent is not None else None,
                "quote_is_native_sol": quote_is_native_sol,
            }
        )
    return flows
