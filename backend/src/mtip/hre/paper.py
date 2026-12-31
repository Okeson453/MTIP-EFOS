"""Mode 1 paper trading against real ingested market data."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.cache.redis import RedisClient
from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.capital import PortfolioCashflow
from mtip.db.models.research import PaperTrade
from mtip.db.models.risk import OperationalModeState
from mtip.db.models.trading import Position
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
    stop_price,
    trailing_activated,
    trailing_stop_price,
)
from mtip.rme.exposure import measure_exposure
from mtip.rme.persist import RmeStore
from mtip.rme.reservations import lock_risk_book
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
    locked = await lock_risk_book(session)
    if locked is not None:
        mode_row = locked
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
    by_id = {row.id: row for row in strategies}
    family = strategies[0].family if strategies else "independent"
    strategy_id = strategies[0].id if strategies else None
    pending_tokens = {row.token_id for row in await store.pending_paper_trades()}
    flatten = mode_row.emergency_policy == "flatten"
    for position in await store.open_paper_positions():
        if position.token_id in pending_tokens:
            continue
        bars = priced_bars(await store.load_token_bars(position.token_id))
        latest = latest_visible(bars, utcnow()) if bars else None
        price = bar_price(latest) if latest is not None else None
        should_exit = flatten or position.status == "closing"
        if not should_exit and bars:
            report = await store.report_for(position.token_id)
            verdict = report.verdict if report is not None else None
            position_strategy = by_id.get(position.strategy_id) if position.strategy_id else None
            exit_family = position_strategy.family if position_strategy is not None else family
            evaluation = evaluate_family(
                exit_family,
                bars=bars,
                as_of=utcnow(),
                mcie_verdict=verdict,
                market_data_reliable=True,
                liquidity_usd=bar_liquidity(latest) if latest is not None else None,
                volume_60m_usd=bar_volume(latest) if latest is not None else None,
                top10_max_pct=Decimal("1"),
                regime="unknown",
            )
            independent = evaluate_independent(
                bars,
                mcie_verdict=verdict,
                market_data_reliable=True,
            )
            should_exit = wants_exit(exit_family, evaluation, independent)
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
    from mtip.db.models.mse import MarketRegimeSnapshot
    from mtip.mse.adaptive import selected_families, venue_supports_short

    latest_regime = await store.session.scalar(
        select(MarketRegimeSnapshot).order_by(MarketRegimeSnapshot.observed_at.desc()).limit(1)
    )
    regime = latest_regime.regime if latest_regime is not None else "unknown"
    chosen = selected_families(regime, short_supported=venue_supports_short("solana"))
    selected = next(
        (
            row
            for row in strategies
            if row.family in chosen
            and bool((row.performance_history or {}).get("tournament", {}).get("paper_eligible"))
        ),
        None,
    )
    family = selected.family if selected is not None else "independent"
    strategy_id = selected.id if selected is not None else None
    strategies_by_id = {row.id: row for row in await store.strategies()}
    positions = {row.token_id: row for row in await store.open_paper_positions()}
    pending_tokens = {row.token_id for row in await store.pending_paper_trades()}
    pending_notional = sum(
        (Decimal(row.quantity) for row in await store.pending_paper_trades() if row.side == "buy"),
        Decimal("0"),
    )
    deployable_cash = cash - pending_notional
    if deployable_cash < 0:
        deployable_cash = Decimal("0")
    from mtip.rme.capital import observed_volatility, strategy_position_cap_pct

    size_pct = settings.max_position_pct
    if selected is not None:
        size_pct = strategy_position_cap_pct(selected.risk_params, settings.max_position_pct)
    size = (deployable_cash * size_pct).quantize(Decimal("0.00000001"))
    open_and_pending = len(positions) + len(pending_tokens)
    for token in await store.tokens_for_replay(limit=token_limit):
        if token.id in pending_tokens:
            continue
        bars = priced_bars(await store.load_token_bars(token.id))
        if not bars:
            continue
        latest = latest_visible(bars, utcnow())
        report = await store.report_for(token.id)
        verdict = report.verdict if report is not None else None
        evaluation = evaluate_family(
            family,
            bars=bars,
            as_of=utcnow(),
            mcie_verdict=verdict,
            market_data_reliable=integrity_reliable,
            liquidity_usd=bar_liquidity(latest),
            volume_60m_usd=bar_volume(latest),
            top10_max_pct=settings.screen_top10_holder_max_pct,
            regime=regime,
        )
        independent = evaluate_independent(
            bars,
            mcie_verdict=verdict,
            market_data_reliable=integrity_reliable,
        )
        position = positions.get(token.id)
        exit_family = family
        if position is not None and position.strategy_id in strategies_by_id:
            exit_family = strategies_by_id[position.strategy_id].family
            evaluation = evaluate_family(
                exit_family,
                bars=bars,
                as_of=utcnow(),
                mcie_verdict=verdict,
                market_data_reliable=integrity_reliable,
                liquidity_usd=bar_liquidity(latest),
                volume_60m_usd=bar_volume(latest),
                top10_max_pct=settings.screen_top10_holder_max_pct,
                regime=regime,
            )
        if position is not None and wants_exit(exit_family, evaluation, independent):
            await _queue_trade(
                store,
                token_id=token.id,
                strategy_id=position.strategy_id or strategy_id,
                side="sell",
                size_usd=cap_paper_exit_size(
                    quantity=Decimal(position.quantity),
                    price=bar_price(latest) or Decimal("0"),
                    liquidity=bar_liquidity(latest),
                ),
            )
            closed += 1
            continue
        if position is not None or selected is None or not wants_entry(family, evaluation):
            continue
        mode: Mode = mode_row.mode if mode_row.mode in MODES else "paper"
        context = PreTradeContext(
            mode=mode,
            integrity_reliable=integrity_reliable,
            integrity_reasons=integrity_reasons,
            capital_usd=limits.paper_capital_usd,
            current_exposure_usd=snapshot.exposure_usd + pending_notional,
            capital_source="owner_configured_paper_capital",
            open_position_count=max(snapshot.open_positions, open_and_pending),
            daily_loss_pct=snapshot.daily_loss_pct,
            daily_loss_source=snapshot.daily_loss_source,
            drawdown_pct=snapshot.drawdown_pct,
            drawdown_source=snapshot.drawdown_source,
            liquidity_usd=bar_liquidity(latest),
            slippage_bps=None,
            mcie_verdict=verdict,
            strategy_enabled=True if strategies else None,
            chain_exposure_usd=Decimal("0"),
            strategy_exposure_usd=Decimal("0"),
            cluster_exposure_usd=Decimal("0"),
            correlation_status=await _paper_correlation_status(store, token.id, positions),
            requested_size_usd=size,
            side="buy",
            token_id=token.id,
            available_balance_usd=deployable_cash,
            volatility=observed_volatility(
                [price for bar in bars if (price := bar_price(bar)) is not None]
            ),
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
        if open_and_pending + opened >= limits.max_concurrent_positions:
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
    from mtip.db.models.intel import WhaleEvent
    from mtip.db.models.risk import ExitOptimizationEvent
    from mtip.rme.exit_optimizer import optimize_exit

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
        trail_hit = _paper_trailing_triggered(
            bars,
            opened_at=position.opened_at,
            entry=entry,
            price=price,
            activation_pct=limits.trailing_activation_pct,
            trail_pct=limits.trailing_stop_pct,
        )
        previous = bars[-2] if len(bars) >= 2 else None
        previous_liq = bar_liquidity(previous) if previous is not None else None
        current_liq = bar_liquidity(latest) if latest is not None else None
        liquidity_change = None
        if previous_liq is not None and current_liq is not None and previous_liq > 0:
            liquidity_change = (current_liq - previous_liq) / previous_liq
        whale = await store.session.scalar(
            select(WhaleEvent)
            .where(
                WhaleEvent.token_id == position.token_id,
                WhaleEvent.event_type.in_(("distribution", "distribution_exit")),
                WhaleEvent.observed_at >= position.opened_at,
            )
            .order_by(WhaleEvent.observed_at.desc())
            .limit(1)
        )
        from mtip.db.models.risk import CapitalAllocation

        allocation = await store.session.scalar(
            select(CapitalAllocation).where(CapitalAllocation.position_id == position.id)
        )
        prior_partial = allocation is not None and allocation.status == "partial"
        decision = optimize_exit(
            entry_price_usd=entry,
            current_price_usd=price,
            quantity=Decimal(position.quantity),
            liquidity_change=liquidity_change,
            whale_distribution=True if whale is not None else None,
            already_partial=prior_partial,
            trailing_triggered=trail_hit,
            stop_triggered=stop_hit,
        )
        from mtip.db.models.profit import PositionProfitState

        profit_state = await store.session.scalar(
            select(PositionProfitState).where(PositionProfitState.position_id == position.id)
        )
        if profit_state is not None and not stop_hit and not trail_hit:
            latest_decision = (profit_state.evidence or {}).get("decision") or {}
            action = str(latest_decision.get("action") or "")
            quote = (profit_state.evidence or {}).get("quote") or {}
            if action == "HOLD" or action == "TIGHTEN_TRAILING_PROTECTION":
                decision = {
                    "action": "hold",
                    "quantity": None,
                    "reasons": [str(latest_decision.get("reason") or "adaptive_hold")],
                    "partial": False,
                }
            elif action == "PARTIAL_EXIT" and quote.get("executable") is True:
                fraction = Decimal(str(latest_decision.get("partial_fraction") or "0.40"))
                decision = {
                    "action": "partial_exit",
                    "quantity": (Decimal(position.quantity) * fraction).quantize(
                        Decimal("0.000000000000000001")
                    ),
                    "reasons": [str(latest_decision.get("reason") or "adaptive_partial")],
                    "partial": True,
                }
            elif action in {"FULL_EXIT", "EMERGENCY_REVIEW"} and quote.get("executable") is True:
                decision = {
                    "action": "full_exit",
                    "quantity": Decimal(position.quantity),
                    "reasons": [str(latest_decision.get("reason") or "adaptive_full_exit")],
                    "partial": False,
                }
            elif quote.get("executable") is not True:
                decision = {
                    "action": "hold",
                    "quantity": None,
                    "reasons": ["executable_sell_quote_unavailable"],
                    "partial": False,
                }
        if decision["action"] != "hold" or position.status == "closing":
            store.session.add(
                ExitOptimizationEvent(
                    position_id=position.id,
                    action=str(decision["action"]),
                    quantity=decision["quantity"],
                    reasons=list(decision["reasons"]),
                    evidence={
                        "price_usd": str(price),
                        "entry_price_usd": str(entry),
                        "liquidity_change": (
                            str(liquidity_change) if liquidity_change is not None else None
                        ),
                        "fabricated": False,
                    },
                    observed_at=utcnow(),
                )
            )
        if decision["action"] == "hold" and position.status != "closing":
            continue
        exit_qty = (
            decision["quantity"] if decision["quantity"] is not None else Decimal(position.quantity)
        )
        if decision["action"] != "partial_exit" and position.status != "closing":
            position.status = "closing"
        await _queue_trade(
            store,
            token_id=position.token_id,
            strategy_id=strategy_id or position.strategy_id,
            side="sell",
            size_usd=cap_paper_exit_size(
                quantity=Decimal(exit_qty),
                price=price,
                liquidity=bar_liquidity(latest) if latest is not None else None,
            ),
        )
        closed += 1
    await store.session.flush()
    return closed


async def _paper_correlation_status(
    store: HreStore,
    token_id: uuid.UUID,
    positions: dict[uuid.UUID, Position],
) -> str:
    if not positions:
        return "verified"
    rme = RmeStore(store.session)
    deployer = await rme.deployer_wallet_id(token_id)
    if deployer is None:
        return "unverified"
    cluster_ids = await rme.cluster_ids_for_wallet(deployer)
    for position in positions.values():
        other = await rme.deployer_wallet_id(position.token_id)
        if other is None:
            return "unverified"
        related = other == deployer
        if not related and cluster_ids:
            other_clusters = await rme.cluster_ids_for_wallet(other)
            related = bool(cluster_ids & other_clusters)
        if related:
            price = await store.latest_price(position.token_id)
            if price is None:
                return "unverified"
    return "verified"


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
            if cash < notional + fees:
                trade.status = "failed"
                trade.failure_reason = "paper_cash_insufficient"
                return
            cash = cash - notional - fees
        existing = positions.get(trade.token_id)
        fill_price = Decimal(trade.simulated_fill_price_usd)
        fill_qty = Decimal(trade.quantity)
        if existing is None:
            position = Position(
                token_id=trade.token_id,
                strategy_id=trade.strategy_id,
                mode="paper",
                status="open",
                quantity=fill_qty,
                avg_entry_price_usd=fill_price,
                opened_at=trade.executed_at,
            )
            store.session.add(position)
            await store.session.flush()
            from mtip.db.models.risk import CapitalAllocation

            store.session.add(
                CapitalAllocation(
                    position_id=position.id,
                    allocated_usd=notional,
                    recovered_usd=None,
                    status="open",
                    evidence={
                        "mode": "paper",
                        "fill_price_usd": str(fill_price),
                        "quantity": str(fill_qty),
                        "fabricated": False,
                    },
                    observed_at=utcnow(),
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
        from mtip.db.models.risk import CapitalAllocation

        allocation = await store.session.scalar(
            select(CapitalAllocation).where(CapitalAllocation.position_id == existing.id)
        )
        if allocation is not None:
            recovered = (allocation.recovered_usd or Decimal("0")) + (sold * fill_price)
            allocation.recovered_usd = recovered
            allocation.status = "closed" if existing.status == "closed" else "partial"
            allocation.observed_at = utcnow()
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


async def paper_cashflow_net(session: AsyncSession, *, book: str = "paper") -> Decimal:
    rows = (
        await session.scalars(select(PortfolioCashflow).where(PortfolioCashflow.book == book))
    ).all()
    return sum(
        (Decimal(row.amount_usd) for row in rows if not row.trading_profit),
        Decimal("0"),
    )


async def reconstruct_paper_cash(store: HreStore, capital: Decimal) -> Decimal | None:
    cash = reconstruct_paper_cash_from_trades(capital, await store.filled_paper_trades())
    if cash is None:
        return None
    return (cash + await paper_cashflow_net(store.session)).quantize(Decimal("0.00000001"))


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
