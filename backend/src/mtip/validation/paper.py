"""Isolated paper-trading validation against persisted market observations.

Validation fills use real later prices, fees, slippage, and delay. They never
write live orders, live positions, or live realized PnL.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.cache.redis import RedisClient
from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.market import Token
from mtip.db.models.research import PaperTrade
from mtip.db.models.trading import Order, Position
from mtip.events.runtime import get_event_bus
from mtip.hre.fills import simulate_fill
from mtip.hre.paper import (
    apply_paper_fill,
    cap_paper_exit_size,
    evaluate_paper_risk_exits,
    realized_paper_pnl,
)
from mtip.hre.persist import HreStore
from mtip.hre.series import parse_time, priced_bars
from mtip.hre.signals import bar_liquidity, bar_price
from mtip.hre.types import DEFAULT_DELAY_SECONDS, LIQUIDITY_CAP_PCT, RESULT_PAPER
from mtip.ingestion.publisher import IngestionPublisher
from mtip.rme.checks import stop_price, trailing_activated, trailing_stop_price
from mtip.rme.persist import RmeStore
from mtip.tae.engine import TaeEngine

VALIDATION_CAPITAL_USD = Decimal("10000")
VALIDATION_BUY_USD = Decimal("50")
MIN_FILL_LIQUIDITY_USD = Decimal("5000")
VALIDATION_NOTE = (
    "Paper validation uses persisted observations only. Fills stay labelled paper. "
    "Live orders, live positions, and live realized PnL are never written."
)


def _paper_book_summary(tae: dict[str, Any]) -> dict[str, Any]:
    books = tae.get("books") if isinstance(tae, dict) else None
    paper = books.get("paper") if isinstance(books, dict) else None
    if not isinstance(paper, dict):
        return {"available": False, "result_label": RESULT_PAPER, "live_realized_pnl": False}
    pnl = paper.get("pnl") if isinstance(paper.get("pnl"), dict) else {}
    realized = pnl.get("realized") if isinstance(pnl, dict) else {}
    return {
        "result_label": paper.get("result_label"),
        "live_realized_pnl": paper.get("live_realized_pnl"),
        "realized_pnl": realized,
        "sample_state": paper.get("sample_state"),
        "capital_state": paper.get("capital_state"),
    }


async def snapshot_live_book(session: AsyncSession) -> dict[str, Any]:
    live_orders = int(
        await session.scalar(select(func.count()).select_from(Order).where(Order.mode == "live"))
        or 0
    )
    live_positions = int(
        await session.scalar(
            select(func.count()).select_from(Position).where(Position.mode == "live")
        )
        or 0
    )
    live_open = int(
        await session.scalar(
            select(func.count())
            .select_from(Position)
            .where(Position.mode == "live", Position.status.in_(("open", "closing")))
        )
        or 0
    )
    return {
        "live_orders": live_orders,
        "live_positions": live_positions,
        "live_open_positions": live_open,
    }


async def run_paper_validation(
    session: AsyncSession,
    settings: Settings,
    redis: RedisClient,
    *,
    capital_usd: Decimal = VALIDATION_CAPITAL_USD,
) -> dict[str, Any]:
    store = HreStore(session)
    rme = RmeStore(session)
    mode_row, config = await rme.ensure_defaults(settings)
    live_before = await snapshot_live_book(session)
    await _fail_unsettled_pending(store)
    flattened = await _flatten_open_paper_positions(store, settings)
    config.paper_capital_usd = capital_usd
    await session.flush()
    limits = await rme.load_limits(settings)
    await store.upsert_paper_account(
        cash_usd=capital_usd,
        equity_usd=capital_usd,
        realized_pnl_usd=None,
        capital_source="owner_configured_paper_capital",
    )

    fill_token = await _token_with_fillable_bars(store, settings)
    if fill_token is None:
        raise RuntimeError("no token has persisted bars and liquidity for a paper fill")
    open_signal = await _fillable_signal(
        store, settings, fill_token.id, side="buy", size_usd=VALIDATION_BUY_USD
    )
    if open_signal is None:
        raise RuntimeError("no later observed bar can fill the paper open")
    opened = await _paper_fill(
        store,
        settings,
        token_id=fill_token.id,
        side="buy",
        size_usd=VALIDATION_BUY_USD,
        signal_at=open_signal,
    )
    if opened["status"] != "filled":
        raise RuntimeError(f"paper open failed: {opened.get('reason')}")
    merge_signal = await _fillable_signal(
        store,
        settings,
        fill_token.id,
        side="buy",
        size_usd=VALIDATION_BUY_USD,
        after=parse_time(opened.get("filled_at")),
    )
    if merge_signal is None:
        raise RuntimeError("no later observed bar can fill the paper merge")
    merged = await _paper_fill(
        store,
        settings,
        token_id=fill_token.id,
        side="buy",
        size_usd=VALIDATION_BUY_USD,
        signal_at=merge_signal,
    )
    if merged["status"] != "filled":
        raise RuntimeError(f"paper merge failed: {merged.get('reason')}")
    merged_position = await _paper_position(store, fill_token.id)
    if merged_position is None:
        raise RuntimeError("paper merge did not leave an open paper position")
    closed_fills = await _close_paper_position(store, settings, fill_token.id)
    closed = closed_fills[-1]

    stop = await _validate_stop_loss(store, settings, limits)
    trailing = await _validate_trailing_stop(store, settings, limits)
    if not stop.get("triggered"):
        raise RuntimeError(str(stop.get("reason") or "paper stop-loss did not trigger"))
    if not trailing.get("triggered"):
        raise RuntimeError(str(trailing.get("reason") or "paper trailing stop did not trigger"))

    realized = await realized_paper_pnl(store)
    account = await store.paper_account()
    if account is not None:
        await store.upsert_paper_account(
            cash_usd=account.cash_usd,
            equity_usd=account.equity_usd,
            realized_pnl_usd=realized,
            capital_source="owner_configured_paper_capital",
        )
    publisher = IngestionPublisher(get_event_bus(), redis, producer="phase14-validation")
    tae = await TaeEngine(settings, session, publisher, redis).run_cycle()
    live_after = await snapshot_live_book(session)
    paper_positions = await store.open_paper_positions()
    live_orders = (await session.scalars(select(Order).where(Order.mode == "live"))).all()
    leaked_live = [
        row for row in live_orders if row.tx_hash or (row.status == "filled" and row.mode == "live")
    ]
    return {
        "result_label": RESULT_PAPER,
        "live_realized_pnl": False,
        "mode": mode_row.mode,
        "capital_usd": str(capital_usd),
        "capital_source": "owner_configured_paper_capital",
        "flattened_prior_positions": flattened,
        "open_close": {
            "token_id": str(fill_token.id),
            "token_address": fill_token.address,
            "opened": opened,
            "merged": merged,
            "merged_quantity": str(merged_position.quantity),
            "closed": closed,
            "close_fills": closed_fills,
        },
        "stop_loss": stop,
        "trailing_stop": trailing,
        "paper_realized_pnl_usd": str(realized) if realized is not None else None,
        "open_paper_positions": len(paper_positions),
        "tae_paper": _paper_book_summary(tae),
        "tae_live_pnl_available": (
            tae.get("summary", {}).get("live_pnl_available") if isinstance(tae, dict) else None
        ),
        "live_book_before": live_before,
        "live_book_after": live_after,
        "live_book_unchanged": live_before == live_after,
        "live_fill_leak": bool(leaked_live),
        "note": VALIDATION_NOTE,
        "validated_at": utcnow().isoformat(),
    }


async def _validate_stop_loss(
    store: HreStore,
    settings: Settings,
    limits: Any,
) -> dict[str, Any]:
    candidate = await _stop_candidate(store, settings, limits.initial_stop_loss_pct)
    if candidate is None:
        return {
            "triggered": False,
            "reason": (
                "no persisted token currently sits at or below the configured stop from a real peak"
            ),
        }
    token, peak_price, peak_at, last_price, buy_signal = candidate
    opened = await _paper_fill(
        store,
        settings,
        token_id=token.id,
        side="buy",
        size_usd=VALIDATION_BUY_USD,
        signal_at=buy_signal,
        forced_entry=peak_price,
        opened_at=peak_at,
    )
    if opened["status"] != "filled":
        return {
            "triggered": False,
            "reason": f"paper stop entry failed: {opened.get('reason')}",
        }
    triggered = await evaluate_paper_risk_exits(store, limits)
    await _fail_pending_for_token(
        store,
        token.id,
        "validation_closes_stop_from_later_observed_bar",
    )
    closed_fills = await _close_paper_position(store, settings, token.id)
    return {
        "triggered": triggered > 0,
        "token_id": str(token.id),
        "token_address": token.address,
        "entry_price_usd": str(peak_price),
        "stop_price_usd": str(stop_price(peak_price, limits.initial_stop_loss_pct)),
        "observed_price_usd": str(last_price),
        "queued_exits": triggered,
        "opened": opened,
        "closed": closed_fills[-1] if closed_fills else None,
        "result_label": RESULT_PAPER,
    }


async def _validate_trailing_stop(
    store: HreStore,
    settings: Settings,
    limits: Any,
) -> dict[str, Any]:
    candidate = await _trailing_candidate(
        store,
        settings,
        limits.trailing_activation_pct,
        limits.trailing_stop_pct,
    )
    if candidate is None:
        return {
            "triggered": False,
            "reason": "no persisted token rose through trailing activation and then retraced",
        }
    token, entry_price, entry_at, peak_price, last_price, buy_signal = candidate
    opened = await _paper_fill(
        store,
        settings,
        token_id=token.id,
        side="buy",
        size_usd=VALIDATION_BUY_USD,
        signal_at=buy_signal,
        forced_entry=entry_price,
        opened_at=entry_at,
    )
    if opened["status"] != "filled":
        return {
            "triggered": False,
            "reason": f"paper trailing entry failed: {opened.get('reason')}",
        }
    triggered = await evaluate_paper_risk_exits(store, limits)
    await _fail_pending_for_token(
        store,
        token.id,
        "validation_closes_trail_from_later_observed_bar",
    )
    closed_fills = await _close_paper_position(store, settings, token.id)
    return {
        "triggered": triggered > 0,
        "token_id": str(token.id),
        "token_address": token.address,
        "entry_price_usd": str(entry_price),
        "high_water_mark_usd": str(peak_price),
        "trail_price_usd": str(
            trailing_stop_price(high_water_mark_usd=peak_price, trail_pct=limits.trailing_stop_pct)
        ),
        "observed_price_usd": str(last_price),
        "queued_exits": triggered,
        "opened": opened,
        "closed": closed_fills[-1] if closed_fills else None,
        "result_label": RESULT_PAPER,
    }


async def _paper_fill(
    store: HreStore,
    settings: Settings,
    *,
    token_id: uuid.UUID,
    side: str,
    size_usd: Decimal,
    signal_at: datetime,
    forced_entry: Decimal | None = None,
    opened_at: datetime | None = None,
) -> dict[str, Any]:
    trade = PaperTrade(
        token_id=token_id,
        side=side,
        mode="paper",
        status="pending",
        quantity=size_usd,
        executed_at=signal_at,
        market_data_source="pending_observed_fill",
        result_label=RESULT_PAPER,
    )
    store.session.add(trade)
    await store.session.flush()
    bars = priced_bars(await store.load_token_bars(token_id))
    fill = simulate_fill(
        bars,
        signal_at=signal_at,
        side=side,
        size_usd=size_usd,
        max_slippage_bps=settings.max_slippage_bps,
    )
    if fill["status"] != "filled":
        trade.status = "failed"
        trade.failure_reason = fill["failure_reason"]
        await store.session.flush()
        return {
            "status": "failed",
            "reason": fill["failure_reason"],
            "result_label": RESULT_PAPER,
            "live_realized_pnl": False,
        }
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
    if forced_entry is not None and side == "buy":
        position = await _paper_position(store, token_id)
        if position is not None:
            position.avg_entry_price_usd = forced_entry
            if opened_at is not None:
                position.opened_at = opened_at
    await store.session.flush()
    filled_at = fill["filled_at"]
    return {
        "status": "filled",
        "side": side,
        "fill_price_usd": str(trade.simulated_fill_price_usd),
        "observed_price_usd": str(fill["observed_price_usd"]),
        "fees_usd": str(trade.fees_usd),
        "slippage_bps": str(trade.slippage_bps),
        "delay_ms": trade.delay_ms,
        "quantity": str(trade.quantity),
        "filled_at": filled_at.isoformat() if isinstance(filled_at, datetime) else None,
        "market_data_source": trade.market_data_source,
        "result_label": RESULT_PAPER,
        "live_realized_pnl": False,
    }


async def _close_paper_position(
    store: HreStore,
    settings: Settings,
    token_id: uuid.UUID,
) -> list[dict[str, Any]]:
    fills: list[dict[str, Any]] = []
    for _ in range(24):
        position = await _paper_position(store, token_id)
        if position is None:
            return fills
        bars = priced_bars(await store.load_token_bars(token_id))
        price = await store.latest_price(token_id)
        if price is None or price <= 0:
            raise RuntimeError("paper close cannot price the open position")
        notional = (Decimal(position.quantity) * price).quantize(Decimal("0.00000001"))
        if notional < Decimal("0.01"):
            position.quantity = Decimal("0")
            position.status = "closed"
            position.closed_at = utcnow()
            await store.session.flush()
            return fills
        earliest_signal = await _latest_filled_buy_at(store, token_id)
        filled = False
        for bar in bars:
            stamp = parse_time(bar.get("observed_at"))
            if stamp is None:
                continue
            if earliest_signal is not None and stamp < earliest_signal:
                continue
            probe = simulate_fill(
                bars,
                signal_at=stamp,
                side="sell",
                size_usd=Decimal("1"),
                max_slippage_bps=settings.max_slippage_bps,
            )
            if probe["status"] != "filled":
                continue
            liquidity = probe.get("liquidity_usd")
            if liquidity is None or Decimal(liquidity) < MIN_FILL_LIQUIDITY_USD:
                continue
            size = cap_paper_exit_size(
                quantity=Decimal(position.quantity),
                price=price,
                liquidity=Decimal(liquidity),
            )
            size = min(size, notional, (Decimal(liquidity) * LIQUIDITY_CAP_PCT))
            if size <= 0:
                continue
            preview = simulate_fill(
                bars,
                signal_at=stamp,
                side="sell",
                size_usd=size,
                max_slippage_bps=settings.max_slippage_bps,
            )
            if preview["status"] != "filled":
                continue
            result = await _paper_fill(
                store,
                settings,
                token_id=token_id,
                side="sell",
                size_usd=size,
                signal_at=stamp,
            )
            if result["status"] == "filled":
                fills.append(result)
                filled = True
                break
        if not filled:
            raise RuntimeError("no later observed bar can fill the paper close")
    raise RuntimeError("paper close exceeded the partial-fill limit")


async def _flatten_open_paper_positions(store: HreStore, settings: Settings) -> int:
    flattened = 0
    for position in list(await store.open_paper_positions()):
        await _close_paper_position(store, settings, position.token_id)
        flattened += 1
    return flattened


async def _fail_unsettled_pending(store: HreStore) -> None:
    for trade in await store.pending_paper_trades():
        trade.status = "failed"
        trade.failure_reason = "validation_clears_unsettled_pending_without_later_bar"
        trade.result_label = RESULT_PAPER
    await store.session.flush()


async def _fail_pending_for_token(store: HreStore, token_id: uuid.UUID, reason: str) -> None:
    for trade in await store.pending_paper_trades():
        if trade.token_id != token_id:
            continue
        trade.status = "failed"
        trade.failure_reason = reason
        trade.result_label = RESULT_PAPER
    await store.session.flush()


async def _token_with_fillable_bars(store: HreStore, settings: Settings) -> Token | None:
    for token in await store.tokens_for_replay(limit=40):
        first = await _fillable_signal(
            store, settings, token.id, side="buy", size_usd=VALIDATION_BUY_USD
        )
        if first is None:
            continue
        second = await _fillable_signal(
            store,
            settings,
            token.id,
            side="buy",
            size_usd=VALIDATION_BUY_USD,
            after=first + timedelta(seconds=DEFAULT_DELAY_SECONDS),
        )
        if second is None:
            continue
        close = await _fillable_signal(
            store,
            settings,
            token.id,
            side="sell",
            size_usd=VALIDATION_BUY_USD,
            after=second + timedelta(seconds=DEFAULT_DELAY_SECONDS),
        )
        if close is not None:
            return token
    return None


async def _fillable_signal(
    store: HreStore,
    settings: Settings,
    token_id: uuid.UUID,
    *,
    side: str,
    size_usd: Decimal,
    after: datetime | None = None,
) -> datetime | None:
    bars = priced_bars(await store.load_token_bars(token_id))
    for bar in bars:
        stamp = parse_time(bar.get("observed_at"))
        if stamp is None:
            continue
        if after is not None and stamp <= after:
            continue
        fill = simulate_fill(
            bars,
            signal_at=stamp,
            side=side,
            size_usd=size_usd,
            max_slippage_bps=settings.max_slippage_bps,
        )
        if fill["status"] != "filled":
            continue
        liquidity = fill.get("liquidity_usd")
        if liquidity is None or Decimal(liquidity) < MIN_FILL_LIQUIDITY_USD:
            continue
        return stamp
    return None


async def _latest_filled_buy_at(store: HreStore, token_id: uuid.UUID) -> datetime | None:
    stamps = [
        trade.executed_at
        for trade in await store.paper_trades(limit=500)
        if trade.token_id == token_id and trade.side == "buy" and trade.status == "filled"
    ]
    return max(stamps) if stamps else None


async def _paper_position(store: HreStore, token_id: uuid.UUID) -> Position | None:
    for position in await store.open_paper_positions():
        if position.token_id == token_id:
            return position
    return None


async def _stop_candidate(
    store: HreStore,
    settings: Settings,
    stop_loss_pct: Decimal,
) -> tuple[Token, Decimal, datetime, Decimal, datetime] | None:
    for token in await store.tokens_for_replay(limit=80):
        bars = priced_bars(await store.load_token_bars(token.id))
        peak_price: Decimal | None = None
        peak_at: datetime | None = None
        last_price: Decimal | None = None
        for bar in bars:
            price = bar_price(bar)
            stamp = parse_time(bar.get("observed_at"))
            liquidity = bar_liquidity(bar)
            if price is None or stamp is None or price <= 0:
                continue
            last_price = price
            if liquidity is None or liquidity < MIN_FILL_LIQUIDITY_USD:
                continue
            if peak_price is None or price > peak_price:
                peak_price = price
                peak_at = stamp
        if peak_price is None or peak_at is None or last_price is None:
            continue
        if last_price > stop_price(peak_price, stop_loss_pct):
            continue
        buy_signal = await _fillable_signal(
            store, settings, token.id, side="buy", size_usd=VALIDATION_BUY_USD
        )
        if buy_signal is None:
            continue
        return token, peak_price, peak_at, last_price, buy_signal
    return None


async def _trailing_candidate(
    store: HreStore,
    settings: Settings,
    activation_pct: Decimal,
    trail_pct: Decimal,
) -> tuple[Token, Decimal, datetime, Decimal, Decimal, datetime] | None:
    for token in await store.tokens_for_replay(limit=80):
        bars = priced_bars(await store.load_token_bars(token.id))
        entry_price: Decimal | None = None
        entry_at: datetime | None = None
        peak_price: Decimal | None = None
        last_price: Decimal | None = None
        activated = False
        for bar in bars:
            price = bar_price(bar)
            stamp = parse_time(bar.get("observed_at"))
            liquidity = bar_liquidity(bar)
            if price is None or stamp is None or price <= 0:
                continue
            last_price = price
            if liquidity is None or liquidity < MIN_FILL_LIQUIDITY_USD:
                continue
            if entry_price is None:
                entry_price = price
                entry_at = stamp
                peak_price = price
                continue
            if price > (peak_price or price):
                peak_price = price
            if trailing_activated(
                entry_price_usd=entry_price,
                current_price_usd=price,
                activation_pct=activation_pct,
            ):
                activated = True
        if (
            not activated
            or entry_price is None
            or entry_at is None
            or peak_price is None
            or last_price is None
        ):
            continue
        trail = trailing_stop_price(high_water_mark_usd=peak_price, trail_pct=trail_pct)
        if last_price > trail:
            continue
        buy_signal = await _fillable_signal(
            store, settings, token.id, side="buy", size_usd=VALIDATION_BUY_USD
        )
        if buy_signal is None:
            continue
        return token, entry_price, entry_at, peak_price, last_price, buy_signal
    return None
