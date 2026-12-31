"""Apply observed wallet transactions to FIFO lots without inventing missing history."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from mtip.chains.solana.adapter import WRAPPED_SOL
from mtip.htis.lots import LedgerState, apply_fee, close_lots, mark_unrealized, open_lot
from mtip.htis.metrics import compute_metrics
from mtip.htis.parse import classify_flow, parse_wallet_transaction

PriceAt = Callable[[str, datetime], Decimal | None]
DecimalsOf = Callable[[str], int | None]
LaunchAt = Callable[[str], datetime | None]
LiquidityAt = Callable[[str, datetime], Decimal | None]
LAMPORTS = Decimal(1_000_000_000)


def _decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def ui_amount(raw: Decimal, decimals: int | None) -> Decimal | None:
    if decimals is None or decimals < 0:
        return None
    return raw / (Decimal(10) ** decimals)


@dataclass
class ObservedTransaction:
    tx_hash: str
    block_time: datetime
    slot: int | None
    raw: dict[str, Any] | None
    status_hint: str | None = None


@dataclass
class ReconstructionResult:
    state: LedgerState
    activity: dict[str, Any]
    completeness: dict[str, Any]
    holdings: dict[str, Decimal] = field(default_factory=dict)
    closed_payloads: list[dict[str, Any]] = field(default_factory=list)


def _quote_usd(
    flow: dict[str, Any],
    *,
    at: datetime,
    price_at: PriceAt,
    decimals_of: DecimalsOf,
) -> Decimal | None:
    quote_mint = flow.get("quote_mint")
    quote_qty = _decimal(flow.get("quote_quantity"))
    if not isinstance(quote_mint, str) or quote_qty is None:
        return None
    if flow.get("quote_is_native_sol") is True:
        sol_ui = quote_qty / LAMPORTS
        price = price_at(WRAPPED_SOL, at)
        if price is None:
            return None
        return sol_ui * price
    decimals = decimals_of(quote_mint)
    ui = ui_amount(quote_qty, decimals)
    price = price_at(quote_mint, at)
    if ui is None or price is None:
        return None
    return ui * price


def _token_usd(
    mint: str,
    raw_qty: Decimal,
    *,
    at: datetime,
    price_at: PriceAt,
    decimals_of: DecimalsOf,
) -> Decimal | None:
    ui = ui_amount(raw_qty, decimals_of(mint))
    price = price_at(mint, at)
    if ui is None or price is None:
        return None
    return ui * price


def reconstruct_transactions(
    wallet: str,
    transactions: list[ObservedTransaction],
    *,
    price_at: PriceAt,
    decimals_of: DecimalsOf,
    launch_at: LaunchAt,
    liquidity_at: LiquidityAt,
    current_marks: dict[str, Decimal | None],
    history_meta: dict[str, Any],
    deployer_mints: set[str] | None = None,
    momentum_mints: set[str] | None = None,
    coordinated_matches: int = 0,
    illiquid_usd: Decimal = Decimal("1000"),
) -> ReconstructionResult:
    state = LedgerState()
    buy_count = 0
    sell_count = 0
    early_entries = 0
    sniper_entries = 0
    momentum_entries = 0
    illiquid_trades = 0
    deployer_token_buys = 0
    capital_deployed = Decimal("0")
    capital_observed = False
    slippage_samples: list[Decimal] = []
    holdings: dict[str, Decimal] = {}
    first_time: datetime | None = None
    last_time: datetime | None = None
    parsed_ok = 0
    missing_payloads = 0
    deployer_mints = deployer_mints or set()
    momentum_mints = momentum_mints or set()

    ordered = sorted(transactions, key=lambda item: (item.block_time, item.tx_hash))
    for item in ordered:
        if first_time is None or item.block_time < first_time:
            first_time = item.block_time
        if last_time is None or item.block_time > last_time:
            last_time = item.block_time
        parsed = parse_wallet_transaction(item.raw, wallet)
        if not parsed.get("parsed"):
            missing_payloads += 1
            state.unpriced_events += 1
            continue
        parsed_ok += 1
        fee_lamports = parsed.get("fee_lamports")
        fee_usd = None
        if isinstance(fee_lamports, int):
            sol_price = price_at(WRAPPED_SOL, item.block_time)
            if sol_price is not None:
                fee_usd = (Decimal(fee_lamports) / LAMPORTS) * sol_price
        apply_fee(state, fee_usd)
        if parsed.get("status") == "failed":
            state.failed_transactions += 1
            continue
        raw_deltas = parsed.get("token_deltas")
        if isinstance(raw_deltas, dict):
            for mint, amount in raw_deltas.items():
                qty = _decimal(amount)
                if isinstance(mint, str) and qty is not None:
                    holdings[mint] = holdings.get(mint, Decimal("0")) + qty
        for flow in classify_flow(parsed):
            mint = flow["mint"]
            raw_qty = _decimal(flow.get("quantity"))
            if raw_qty is None or raw_qty <= 0:
                continue
            side = flow["side"]
            launched = launch_at(mint)
            liquidity = liquidity_at(mint, item.block_time)
            if liquidity is not None and liquidity < illiquid_usd:
                illiquid_trades += 1
            quote_usd = _quote_usd(
                flow, at=item.block_time, price_at=price_at, decimals_of=decimals_of
            )
            mark_usd = _token_usd(
                mint,
                raw_qty,
                at=item.block_time,
                price_at=price_at,
                decimals_of=decimals_of,
            )
            fill_usd = quote_usd if quote_usd is not None else mark_usd
            if quote_usd is not None and mark_usd is not None and mark_usd != 0:
                slippage_samples.append(abs(quote_usd - mark_usd) / mark_usd)
            if side == "buy":
                buy_count += 1
                if fill_usd is not None:
                    capital_deployed += fill_usd
                    capital_observed = True
                if launched is not None:
                    lag = (item.block_time - launched).total_seconds()
                    if 0 <= lag <= 300:
                        early_entries += 1
                    if 0 <= lag <= 60:
                        sniper_entries += 1
                if mint in momentum_mints:
                    momentum_entries += 1
                if mint in deployer_mints:
                    deployer_token_buys += 1
                open_lot(
                    state,
                    mint=mint,
                    quantity=raw_qty,
                    cost_usd=fill_usd,
                    opened_at=item.block_time,
                    tx_hash=item.tx_hash,
                    slot=item.slot,
                )
            elif side == "transfer_in":
                # Inventory can arrive without a purchase. Cost stays unverified so a later
                # sale cannot be scored as trading profit from the transfer itself.
                open_lot(
                    state,
                    mint=mint,
                    quantity=raw_qty,
                    cost_usd=None,
                    opened_at=item.block_time,
                    tx_hash=item.tx_hash,
                    slot=item.slot,
                )
            elif side == "sell":
                sell_count += 1
                close_lots(
                    state,
                    mint=mint,
                    quantity=raw_qty,
                    proceeds_usd=fill_usd,
                    closed_at=item.block_time,
                    tx_hash=item.tx_hash,
                    launch_at=launched,
                )
            elif side == "transfer_out":
                close_lots(
                    state,
                    mint=mint,
                    quantity=raw_qty,
                    proceeds_usd=None,
                    closed_at=item.block_time,
                    tx_hash=item.tx_hash,
                    launch_at=launched,
                )

    unrealized, missing_marks = mark_unrealized(state, current_marks)
    span_seconds = None
    trades_per_day = None
    if first_time is not None and last_time is not None:
        span_seconds = max((last_time - first_time).total_seconds(), 1.0)
        trade_events = buy_count + sell_count
        trades_per_day = Decimal(str(trade_events / (span_seconds / 86400)))
    completeness = dict(history_meta)
    reasons = list(completeness.get("reasons") or [])
    if missing_payloads:
        reasons.append("one or more transaction payloads were unavailable")
    if state.inventory_gaps:
        reasons.append("sell quantity exceeded reconstructed inventory")
    if state.unpriced_events:
        reasons.append("one or more events lacked a verified historical price")
    if missing_marks:
        reasons.append("open lots lack a verified current mark")
    complete = (
        bool(completeness.get("walk_complete"))
        and missing_payloads == 0
        and state.inventory_gaps == 0
        and not bool(completeness.get("truncated_transactions"))
    )
    completeness.update(
        {
            "complete": complete,
            "parsed_transactions": parsed_ok,
            "missing_payloads": missing_payloads,
            "inventory_gaps": state.inventory_gaps,
            "unpriced_events": state.unpriced_events,
            "failed_transactions": state.failed_transactions,
            "reasons": reasons,
        }
    )
    activity = {
        "buy_count": buy_count,
        "sell_count": sell_count,
        "early_entries": early_entries,
        "sniper_entries": sniper_entries,
        "momentum_entries": momentum_entries,
        "illiquid_trades": illiquid_trades,
        "is_deployer": bool(deployer_mints),
        "deployer_token_buys": deployer_token_buys,
        "coordinated_matches": coordinated_matches,
        "trades_per_day": str(trades_per_day) if trades_per_day is not None else None,
        "capital_deployed_usd": str(capital_deployed) if capital_observed else None,
        "average_slippage": str(sum(slippage_samples) / Decimal(len(slippage_samples)))
        if slippage_samples
        else None,
        "fees_usd": str(state.fees_usd),
        "first_observed_at": first_time.isoformat() if first_time else None,
        "last_observed_at": last_time.isoformat() if last_time else None,
        "open_lot_count": sum(len(lots) for lots in state.lots.values()),
    }
    metrics = compute_metrics(state, unrealized_pnl_usd=unrealized)
    return ReconstructionResult(
        state=state,
        activity={**activity, "metrics": metrics},
        completeness=completeness,
        holdings={mint: qty for mint, qty in holdings.items() if qty != 0},
    )
