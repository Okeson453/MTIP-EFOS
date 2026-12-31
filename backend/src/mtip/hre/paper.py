"""Mode 1 paper trading against real ingested market data."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from mtip.cache.redis import RedisClient
from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.research import PaperTrade
from mtip.db.models.risk import OperationalModeState
from mtip.db.models.trading import Position, TradingStrategy
from mtip.hre.fills import simulate_fill
from mtip.hre.persist import HreStore
from mtip.hre.series import parse_time, priced_bars
from mtip.hre.signals import (
    bar_liquidity,
    bar_price,
    bar_volume,
    evaluate_family,
    latest_visible,
    wants_entry,
    wants_exit,
)
from mtip.hre.types import DEFAULT_DELAY_SECONDS, LIQUIDITY_CAP_PCT, RESULT_PAPER
from mtip.mse.independent import evaluate_independent
from mtip.providers.integrity import IntegrityStore
from mtip.rme.checks import (
    evaluate_pre_trade,
    should_trigger_stop,
    should_trigger_take_profit,
    stop_price,
    take_profit_price,
    trailing_activated,
    trailing_stop_price,
)
from mtip.rme.exposure import measure_exposure
from mtip.rme.persist import RmeStore
from mtip.rme.types import MODES, Mode, PreTradeContext, RiskLimits
from mtip.tae.metrics import match_fifo


async def run_paper_cycle(
    session: AsyncSession,
    settings: Settings,
    redis: RedisClient,
    *,
    token_limit: int,
) -> dict[str, Any]:
    store = HreStore(session)
    rme = RmeStore(session)
    mode_row, _config = await rme.ensure_defaults(settings)
    limits = await rme.load_limits(settings)
    integrity_state = await IntegrityStore(redis).load()
    integrity_reliable = bool(integrity_state and integrity_state.market_data_reliable)
    integrity_reasons = (
        tuple(integrity_state.reasons) if integrity_state else ("integrity unknown",)
    )
    snapshot = await measure_exposure(rme, mode=mode_row.mode, limits=limits)
    capital = limits.paper_capital_usd
    capital_source = (
        "owner_configured_paper_capital" if capital is not None else "paper_capital_unconfigured"
    )
    account = await store.paper_account()
    cash = account.cash_usd if account is not None and account.cash_usd is not None else capital
    if capital is not None and cash is None:
        cash = capital
    await store.upsert_paper_account(
        cash_usd=cash,
        equity_usd=account.equity_usd if account is not None else cash,
        realized_pnl_usd=account.realized_pnl_usd if account is not None else None,
        capital_source=capital_source,
    )
    filled = await _settle_pending(store, settings)
    account = await store.paper_account()
    if account is not None and account.cash_usd is not None:
        cash = account.cash_usd
    if capital is not None:
        reconstructed = await reconstruct_paper_cash(store, capital)
        if reconstructed is not None:
            cash = reconstructed
            if account is not None:
                account.cash_usd = cash
    opened = 0
    closed = 0
    blocked_reason = None
    if mode_row.mode == "emergency_suspension":
        blocked_reason = "emergency_suspension_blocks_new_entries"
        await cancel_pending_paper_entries(store)
        closed = await _evaluate_emergency_exits(
            store,
            mode_row=mode_row,
            token_limit=token_limit,
        )
    elif capital is None:
        blocked_reason = "paper_capital_unconfigured"
        closed = await evaluate_paper_risk_exits(store, limits)
    elif not integrity_reliable:
        blocked_reason = "market_data_integrity_failed"
        closed = await evaluate_paper_risk_exits(store, limits)
    else:
        closed = await evaluate_paper_risk_exits(store, limits)
        opened, strategy_closed = await _evaluate_entries_and_exits(
            store,
            settings,
            mode_row=mode_row,
            limits=limits,
            snapshot=snapshot,
            integrity_reliable=integrity_reliable,
            integrity_reasons=integrity_reasons,
            cash=cash if cash is not None else Decimal("0"),
            token_limit=token_limit,
        )
        closed += strategy_closed
    await sync_paper_positions_from_ledger(store)
    if capital is not None:
        reconstructed = await reconstruct_paper_cash(store, capital)
        if reconstructed is not None:
            cash = reconstructed
    positions = await store.open_paper_positions()
    equity, equity_ok = await _mark_equity(store, cash, positions)
    realized = await realized_paper_pnl(store)
    filled_trades = await store.filled_paper_trades()
    if capital is None and not filled_trades:
        realized = None
    await store.upsert_paper_account(
        cash_usd=cash,
        equity_usd=equity if equity_ok else None,
        realized_pnl_usd=realized,
        capital_source=capital_source,
    )
    return {
        "result_label": RESULT_PAPER,
        "live_realized_pnl": False,
        "mode": mode_row.mode,
        "capital_usd": str(capital) if capital is not None else None,
        "capital_source": capital_source,
        "cash_usd": _fmt(cash),
        "equity_usd": _fmt(equity) if equity_ok else None,
        "paper_realized_pnl_usd": _fmt(realized),
        "open_positions": len(positions),
        "filled": filled,
        "opened": opened,
        "closed": closed,
        "blocked_reason": blocked_reason,
        "note": (
            "Paper fills use real ingested prices with fees, slippage, and delays. "
            "Paper PnL is never live realized profit."
        ),
    }


async def _settle_pending(store: HreStore, settings: Settings) -> int:
    filled = 0
    now = utcnow()
    for trade in await store.pending_paper_trades():
        bars = priced_bars(await store.load_token_bars(trade.token_id))
        size = Decimal(trade.quantity)
        fill = simulate_fill(
            bars,
            signal_at=trade.executed_at,
            side=trade.side,
            size_usd=size if size > 0 else Decimal("0"),
            max_slippage_bps=settings.max_slippage_bps,
        )
        if fill["status"] != "filled":
            if now - trade.executed_at > timedelta(seconds=DEFAULT_DELAY_SECONDS * 8):
                trade.status = "failed"
                trade.failure_reason = fill["failure_reason"]
                trade.result_label = RESULT_PAPER
            continue
        trade.status = "filled"
        trade.simulated_fill_price_usd = fill["fill_price_usd"]
        trade.quantity = fill["quantity"]
        trade.fees_usd = fill["fees_usd"]
        trade.slippage_bps = fill["slippage_bps"]
        trade.delay_ms = fill["delay_ms"]
        trade.executed_at = fill["filled_at"]
        trade.market_data_source = fill["source"] or "persisted_observation"
        trade.result_label = RESULT_PAPER
        await apply_paper_fill(store, trade)
        filled += 1
    await store.session.flush()
    return filled


async def _evaluate_emergency_exits(
    store: HreStore,
    *,
    mode_row: OperationalModeState,
    token_limit: int,
) -> int:
    closed = 0
    strategies = [row for row in await store.strategies() if row.is_enabled]
    active: list[TradingStrategy | None] = list(strategies) or [None]
    pending_tokens = {row.token_id for row in await store.pending_paper_trades()}
    flatten = mode_row.emergency_policy == "flatten"
    for position in await store.open_paper_positions():
        if position.token_id in pending_tokens:
            continue
        bars = priced_bars(await store.load_token_bars(position.token_id))
        latest = latest_visible(bars, utcnow()) if bars else None
        price = bar_price(latest) if latest is not None else None
        should_exit = flatten or position.status == "closing"
        strategy_id = position.strategy_id
        if not should_exit and bars:
            report = await store.report_for(position.token_id)
            verdict = report.verdict if report is not None else None
            independent = evaluate_independent(
                bars,
                mcie_verdict=verdict,
                market_data_reliable=True,
            )
            for strategy in active:
                family = strategy.family if strategy is not None else "independent"
                evaluation = evaluate_family(
                    family,
                    bars=bars,
                    as_of=utcnow(),
                    mcie_verdict=verdict,
                    market_data_reliable=True,
                    liquidity_usd=bar_liquidity(latest) if latest is not None else None,
                    volume_60m_usd=bar_volume(latest) if latest is not None else None,
                    top10_max_pct=Decimal("1"),
                )
                if wants_exit(family, evaluation, independent):
                    should_exit = True
                    strategy_id = strategy.id if strategy is not None else strategy_id
                    break
        if not should_exit or price is None or price <= 0:
            continue
        await _queue_trade(
            store,
            token_id=position.token_id,
            strategy_id=strategy_id,
            side="sell",
            size_usd=cap_paper_exit_size(
                quantity=Decimal(position.quantity),
                price=price,
                liquidity=bar_liquidity(latest) if latest is not None else None,
            ),
        )
        closed += 1
        if closed >= token_limit:
            break
    await store.session.flush()
    return closed


async def _evaluate_entries_and_exits(
    store: HreStore,
    settings: Settings,
    *,
    mode_row: OperationalModeState,
    limits: Any,
    snapshot: Any,
    integrity_reliable: bool,
    integrity_reasons: tuple[str, ...],
    cash: Decimal,
    token_limit: int,
) -> tuple[int, int]:
    opened = 0
    closed = 0
    strategies = [row for row in await store.strategies() if row.is_enabled]
    active: list[TradingStrategy | None] = list(strategies) or [None]
    positions = {row.token_id: row for row in await store.open_paper_positions()}
    pending_tokens = {row.token_id for row in await store.pending_paper_trades()}
    size = (cash * settings.max_position_pct).quantize(Decimal("0.00000001"))
    chain_exposure = snapshot.exposure_usd if snapshot.exposure_available else Decimal("0")
    for token in await store.tokens_for_replay(limit=token_limit):
        if token.id in pending_tokens:
            continue
        bars = priced_bars(await store.load_token_bars(token.id))
        if not bars:
            continue
        latest = latest_visible(bars, utcnow())
        report = await store.report_for(token.id)
        verdict = report.verdict if report is not None else None
        independent = evaluate_independent(
            bars,
            mcie_verdict=verdict,
            market_data_reliable=integrity_reliable,
        )
        position = positions.get(token.id)
        chosen = None
        evaluation: dict[str, Any] = {}
        for strategy in active:
            family = strategy.family if strategy is not None else "independent"
            evaluation = evaluate_family(
                family,
                bars=bars,
                as_of=utcnow(),
                mcie_verdict=verdict,
                market_data_reliable=integrity_reliable,
                liquidity_usd=bar_liquidity(latest),
                volume_60m_usd=bar_volume(latest),
                top10_max_pct=settings.screen_top10_holder_max_pct,
            )
            if position is not None and wants_exit(family, evaluation, independent):
                chosen = strategy
                break
            if position is None and wants_entry(family, evaluation):
                chosen = strategy
                break
        if chosen is None and position is None:
            continue
        family = chosen.family if chosen is not None else "independent"
        strategy_id = chosen.id if chosen is not None else None
        if position is not None and wants_exit(family, evaluation, independent):
            await _queue_trade(
                store,
                token_id=token.id,
                strategy_id=strategy_id,
                side="sell",
                size_usd=cap_paper_exit_size(
                    quantity=Decimal(position.quantity),
                    price=bar_price(latest) or Decimal("0"),
                    liquidity=bar_liquidity(latest),
                ),
            )
            closed += 1
            continue
        if position is not None or not wants_entry(family, evaluation):
            continue
        mode: Mode = mode_row.mode if mode_row.mode in MODES else "paper"
        context = PreTradeContext(
            mode=mode,
            integrity_reliable=integrity_reliable,
            integrity_reasons=integrity_reasons,
            capital_usd=limits.paper_capital_usd,
            capital_source="owner_configured_paper_capital",
            open_position_count=snapshot.open_positions,
            daily_loss_pct=snapshot.daily_loss_pct,
            daily_loss_source=snapshot.daily_loss_source,
            drawdown_pct=snapshot.drawdown_pct,
            drawdown_source=snapshot.drawdown_source,
            liquidity_usd=bar_liquidity(latest),
            slippage_bps=None,
            mcie_verdict=verdict,
            strategy_enabled=True if strategies else None,
            chain_exposure_usd=chain_exposure,
            strategy_exposure_usd=chain_exposure,
            cluster_exposure_usd=chain_exposure,
            correlation_status="unverified",
            requested_size_usd=size,
            side="buy",
            token_id=token.id,
        )
        decision = evaluate_pre_trade(context, limits)
        if decision.decision != "approve" or decision.sized_usd is None:
            continue
        await _queue_trade(
            store,
            token_id=token.id,
            strategy_id=strategy_id,
            side="buy",
            size_usd=decision.sized_usd,
        )
        opened += 1
        if opened >= limits.max_concurrent_positions:
            break
    await store.session.flush()
    return opened, closed


async def _queue_trade(
    store: HreStore,
    *,
    token_id: uuid.UUID,
    strategy_id: uuid.UUID | None,
    side: str,
    size_usd: Decimal,
) -> None:
    store.session.add(
        PaperTrade(
            strategy_id=strategy_id,
            token_id=token_id,
            side=side,
            mode="paper",
            status="pending",
            quantity=size_usd,
            executed_at=utcnow(),
            market_data_source="pending_observed_fill",
            result_label=RESULT_PAPER,
        )
    )


async def cancel_pending_paper_entries(store: HreStore) -> int:
    cancelled = 0
    for trade in await store.pending_paper_trades():
        if trade.side != "buy":
            continue
        trade.status = "failed"
        trade.failure_reason = "emergency_suspension_cancels_pending_order"
        trade.result_label = RESULT_PAPER
        cancelled += 1
    await store.session.flush()
    return cancelled


async def evaluate_paper_risk_exits(store: HreStore, limits: RiskLimits) -> int:
    """Close paper positions when a real observed stop or trailing stop triggers."""
    closed = 0
    pending_tokens = {row.token_id for row in await store.pending_paper_trades()}
    strategies = [row for row in await store.strategies() if row.is_enabled]
    strategy_id = strategies[0].id if strategies else None
    for position in await store.open_paper_positions():
        if position.token_id in pending_tokens or position.avg_entry_price_usd is None:
            continue
        bars = priced_bars(await store.load_token_bars(position.token_id))
        latest = latest_visible(bars, utcnow()) if bars else None
        price = bar_price(latest) if latest is not None else None
        if price is None or price <= 0:
            continue
        entry = Decimal(position.avg_entry_price_usd)
        stop = stop_price(entry, limits.initial_stop_loss_pct)
        stop_hit = should_trigger_stop(current_price_usd=price, stop_price_usd=stop)
        target = take_profit_price(entry, limits.take_profit_pct)
        take_profit_hit = limits.take_profit_pct > 0 and should_trigger_take_profit(
            current_price_usd=price, take_profit_price_usd=target
        )
        trail_hit = _paper_trailing_triggered(
            bars,
            opened_at=position.opened_at,
            entry=entry,
            price=price,
            activation_pct=limits.trailing_activation_pct,
            trail_pct=limits.trailing_stop_pct,
        )
        if not stop_hit and not trail_hit and not take_profit_hit and position.status != "closing":
            continue
        if position.status != "closing":
            position.status = "closing"
        await _queue_trade(
            store,
            token_id=position.token_id,
            strategy_id=strategy_id or position.strategy_id,
            side="sell",
            size_usd=cap_paper_exit_size(
                quantity=Decimal(position.quantity),
                price=price,
                liquidity=bar_liquidity(latest) if latest is not None else None,
            ),
        )
        closed += 1
    await store.session.flush()
    return closed


def cap_paper_exit_size(
    *,
    quantity: Decimal,
    price: Decimal,
    liquidity: Decimal | None,
) -> Decimal:
    """Keep a paper exit inside the observed liquidity cap so a later fill can settle."""
    if quantity <= 0 or price <= 0:
        return Decimal("0")
    notional = (quantity * price).quantize(Decimal("0.00000001"))
    if liquidity is None or liquidity <= 0:
        return notional
    cap = (liquidity * LIQUIDITY_CAP_PCT).quantize(Decimal("0.00000001"))
    if cap <= 0:
        return notional
    return min(notional, cap)


def _paper_trailing_triggered(
    bars: list[dict[str, Any]],
    *,
    opened_at: Any,
    entry: Decimal,
    price: Decimal,
    activation_pct: Decimal,
    trail_pct: Decimal,
) -> bool:
    high_water = entry
    activated = False
    opened = opened_at
    for bar in bars:
        stamp = parse_time(bar.get("observed_at"))
        if stamp is None or (opened is not None and stamp < opened):
            continue
        bar_px = bar_price(bar)
        if bar_px is None or bar_px <= 0:
            continue
        if bar_px > high_water:
            high_water = bar_px
        if trailing_activated(
            entry_price_usd=entry,
            current_price_usd=bar_px,
            activation_pct=activation_pct,
        ):
            activated = True
    if not activated:
        return False
    trail = trailing_stop_price(high_water_mark_usd=high_water, trail_pct=trail_pct)
    return price <= trail


async def apply_paper_fill(store: HreStore, trade: PaperTrade) -> None:
    account = await store.paper_account()
    cash = account.cash_usd if account is not None else None
    if trade.simulated_fill_price_usd is None or trade.fees_usd is None:
        return
    notional = Decimal(trade.quantity) * Decimal(trade.simulated_fill_price_usd)
    fees = Decimal(trade.fees_usd)
    positions = {row.token_id: row for row in await store.open_paper_positions()}
    if trade.side == "buy":
        if cash is not None:
            cash = cash - notional - fees
        existing = positions.get(trade.token_id)
        fill_price = Decimal(trade.simulated_fill_price_usd)
        fill_qty = Decimal(trade.quantity)
        if existing is None:
            store.session.add(
                Position(
                    token_id=trade.token_id,
                    strategy_id=trade.strategy_id,
                    mode="paper",
                    status="open",
                    quantity=fill_qty,
                    avg_entry_price_usd=fill_price,
                    opened_at=trade.executed_at,
                )
            )
        else:
            previous_qty = Decimal(existing.quantity)
            previous_avg = (
                Decimal(existing.avg_entry_price_usd)
                if existing.avg_entry_price_usd is not None
                else fill_price
            )
            total_qty = previous_qty + fill_qty
            existing.quantity = total_qty
            if total_qty > 0:
                existing.avg_entry_price_usd = (
                    (previous_avg * previous_qty) + (fill_price * fill_qty)
                ) / total_qty
        if account is not None:
            account.cash_usd = cash
        return
    existing = positions.get(trade.token_id)
    fill_qty = Decimal(trade.quantity)
    fill_price = Decimal(trade.simulated_fill_price_usd)
    if existing is not None:
        held = Decimal(existing.quantity)
        sold = min(fill_qty, held)
        if sold < fill_qty:
            trade.quantity = sold
            notional = sold * fill_price
        remaining = held - sold
        if remaining <= Decimal("0.000000000000000001"):
            existing.quantity = Decimal("0")
            existing.status = "closed"
            existing.closed_at = trade.executed_at
        else:
            existing.quantity = remaining
            existing.status = "open"
    if cash is not None:
        cash = cash + notional - fees
    if account is not None:
        account.cash_usd = cash


async def _mark_equity(
    store: HreStore,
    cash: Decimal | None,
    positions: list[Position],
) -> tuple[Decimal | None, bool]:
    if cash is None:
        return None, False
    equity = cash
    for position in positions:
        price = await store.latest_price(position.token_id)
        if price is None:
            return None, False
        equity += Decimal(position.quantity) * price
    return equity, True


def _fmt(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return format(value, "f")


def paper_fill_payload(trade: PaperTrade) -> dict[str, Any] | None:
    if trade.simulated_fill_price_usd is None or trade.fees_usd is None:
        return None
    return {
        "id": getattr(trade, "id", None),
        "token_id": trade.token_id,
        "side": trade.side,
        "quantity": trade.quantity,
        "price_usd": trade.simulated_fill_price_usd,
        "fees_usd": trade.fees_usd,
        "executed_at": trade.executed_at,
        "strategy_id": trade.strategy_id,
    }


def reconstruct_paper_cash_from_trades(
    capital: Decimal, trades: list[PaperTrade]
) -> Decimal | None:
    cash = Decimal(capital)
    for trade in trades:
        if trade.status != "filled":
            continue
        if trade.simulated_fill_price_usd is None or trade.fees_usd is None:
            return None
        notional = Decimal(trade.quantity) * Decimal(trade.simulated_fill_price_usd)
        fees = Decimal(trade.fees_usd)
        if trade.side == "buy":
            cash -= notional + fees
        else:
            cash += notional - fees
    return cash.quantize(Decimal("0.00000001"))


def realized_paper_pnl_from_trades(trades: list[PaperTrade]) -> Decimal | None:
    if not trades:
        return Decimal("0")
    fills: list[dict[str, Any]] = []
    for trade in trades:
        payload = paper_fill_payload(trade)
        if payload is None:
            return None
        fills.append(payload)
    lots, skipped = match_fifo(fills)
    if skipped:
        return None
    return sum((lot.pnl_usd for lot in lots), Decimal("0")).quantize(Decimal("0.00000001"))


def leftover_paper_inventory(
    trades: list[PaperTrade],
) -> dict[uuid.UUID, tuple[Decimal, Decimal, datetime]] | None:
    inventory: dict[uuid.UUID, list[tuple[Decimal, Decimal, datetime]]] = {}
    ordered = sorted(
        trades,
        key=lambda item: (
            item.executed_at,
            0 if item.side == "buy" else 1,
            str(getattr(item, "id", "")),
        ),
    )
    for trade in ordered:
        if trade.simulated_fill_price_usd is None or trade.fees_usd is None:
            return None
        qty = Decimal(trade.quantity)
        price = Decimal(trade.simulated_fill_price_usd)
        lots = inventory.setdefault(trade.token_id, [])
        if trade.side == "buy":
            lots.append((qty, price, trade.executed_at))
            continue
        remaining = qty
        while remaining > 0 and lots:
            lot_qty, lot_price, opened_at = lots[0]
            matched = min(remaining, lot_qty)
            remaining -= matched
            remaining_lot = lot_qty - matched
            if remaining_lot <= 0:
                lots.pop(0)
            else:
                lots[0] = (remaining_lot, lot_price, opened_at)
        if remaining > 0:
            return None
    leftover: dict[uuid.UUID, tuple[Decimal, Decimal, datetime]] = {}
    for token_id, lots in inventory.items():
        qty = sum((lot[0] for lot in lots), Decimal("0"))
        if qty <= Decimal("0.000000000000000001"):
            continue
        cost = sum((lot[0] * lot[1] for lot in lots), Decimal("0"))
        leftover[token_id] = (qty, cost / qty, lots[0][2])
    return leftover


async def reconstruct_paper_cash(store: HreStore, capital: Decimal) -> Decimal | None:
    return reconstruct_paper_cash_from_trades(capital, await store.filled_paper_trades())


async def realized_paper_pnl(store: HreStore) -> Decimal | None:
    return realized_paper_pnl_from_trades(await store.filled_paper_trades())


async def reconcile_paper_account(store: HreStore, capital: Decimal) -> None:
    await sync_paper_positions_from_ledger(store)
    cash = await reconstruct_paper_cash(store, capital)
    realized = await realized_paper_pnl(store)
    positions = await store.open_paper_positions()
    equity, equity_ok = await _mark_equity(store, cash, positions)
    await store.upsert_paper_account(
        cash_usd=cash,
        equity_usd=equity if equity_ok else None,
        realized_pnl_usd=realized,
        capital_source="owner_configured_paper_capital",
    )


async def sync_paper_positions_from_ledger(store: HreStore) -> None:
    leftover = leftover_paper_inventory(await store.filled_paper_trades())
    if leftover is None:
        return
    open_positions = {row.token_id: row for row in await store.open_paper_positions()}
    for token_id, (quantity, avg_entry, opened_at) in leftover.items():
        existing = open_positions.pop(token_id, None)
        if existing is None:
            store.session.add(
                Position(
                    token_id=token_id,
                    mode="paper",
                    status="open",
                    quantity=quantity,
                    avg_entry_price_usd=avg_entry,
                    opened_at=opened_at,
                )
            )
            continue
        existing.quantity = quantity
        existing.avg_entry_price_usd = avg_entry
        existing.status = "open"
        existing.closed_at = None
    for stale in open_positions.values():
        stale.quantity = Decimal("0")
        stale.status = "closed"
        stale.closed_at = utcnow()
    await store.session.flush()
