"""Deterministic strategy and wallet-following backtests on persisted bars."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select

from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.research import HistoricalBacktest
from mtip.hre.coverage import measure_coverage
from mtip.hre.fills import simulate_fill
from mtip.hre.metrics import summarize_trades
from mtip.hre.persist import HreStore
from mtip.hre.series import bars_as_of, priced_bars
from mtip.hre.signals import (
    bar_liquidity,
    bar_price,
    bar_time,
    bar_volume,
    evaluate_family,
    latest_visible,
    point_in_time_verdict,
    smart_money_at,
    wants_entry,
    wants_exit,
)
from mtip.hre.types import (
    DEFAULT_DELAY_SECONDS,
    DEFAULT_FEE_BPS,
    DEFAULT_RESEARCH_CAPITAL_USD,
    RESULT_SIMULATED,
)
from mtip.mse.independent import evaluate_independent
from mtip.mse.types import MIN_BARS, STRATEGY_FAMILIES


async def run_strategy_backtest(
    store: HreStore,
    settings: Settings,
    *,
    family: str,
    token_limit: int,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
) -> HistoricalBacktest:
    coverage = await measure_coverage(store.session)
    strategies = await store.strategies()
    strategy = next((row for row in strategies if row.family == family), None)
    row = store.new_backtest(
        kind="strategy",
        strategy_id=strategy.id if strategy is not None else None,
        params={
            "family": family,
            "token_limit": token_limit,
            "fee_bps": str(DEFAULT_FEE_BPS),
            "delay_seconds": DEFAULT_DELAY_SECONDS,
            "research_capital_usd": str(DEFAULT_RESEARCH_CAPITAL_USD),
            "start_at": start_at.isoformat() if start_at else None,
            "end_at": end_at.isoformat() if end_at else None,
        },
        coverage=coverage,
    )
    row.status = "running"
    row.started_at = utcnow()
    await store.save_backtest(row)
    if family in {"short_hype", "short_breakdown"}:
        row.status = "failed"
        row.finished_at = utcnow()
        row.metrics = {
            "result_label": RESULT_SIMULATED,
            "reason": "short_exposure_unsupported",
            "live_realized_pnl": False,
            "simulated_pnl_usd": None,
            "pnl_available": False,
            "note": "Spot venues cannot simulate short exposure.",
        }
        await store.session.flush()
        return row
    if family not in STRATEGY_FAMILIES:
        row.status = "failed"
        row.finished_at = utcnow()
        row.metrics = {
            "result_label": RESULT_SIMULATED,
            "reason": "unknown strategy family",
            "live_realized_pnl": False,
        }
        await store.session.flush()
        return row
    if not coverage["sufficient"]:
        row.status = "failed"
        row.finished_at = utcnow()
        row.metrics = {
            "result_label": RESULT_SIMULATED,
            "reason": "historical coverage is insufficient",
            "coverage_reasons": coverage["reasons"],
            "live_realized_pnl": False,
            "simulated_pnl_usd": None,
            "pnl_available": False,
        }
        await store.session.flush()
        return row

    trades, diagnostics = await _simulate_family(
        store,
        settings,
        family=family,
        token_limit=token_limit,
        start_at=start_at,
        end_at=end_at,
    )
    metrics = summarize_trades(trades, capital=DEFAULT_RESEARCH_CAPITAL_USD)
    metrics.update(
        {
            "family": family,
            "trades": trades[:50],
            "diagnostics": diagnostics,
            "look_ahead_guard": True,
            "survivorship_guard": True,
            "includes_fees_and_slippage": True,
            "includes_failed_transactions": True,
            "includes_execution_delays": True,
        }
    )
    if metrics["closed_trades"] == 0 and metrics["failed_trades"] == 0:
        metrics["reason"] = diagnostics.get("reason")
    row.status = "succeeded"
    row.finished_at = utcnow()
    row.metrics = metrics
    await store.session.flush()
    return row


async def run_wallet_follow_backtest(
    store: HreStore,
    settings: Settings,
    *,
    token_limit: int,
) -> HistoricalBacktest:
    coverage = await measure_coverage(store.session)
    row = store.new_backtest(
        kind="wallet_follow",
        strategy_id=None,
        params={"token_limit": token_limit, "result_label": RESULT_SIMULATED},
        coverage=coverage,
    )
    row.status = "running"
    row.started_at = utcnow()
    await store.save_backtest(row)
    qualified = await store.qualified_wallets()
    if not coverage["sufficient"]:
        row.status = "failed"
        row.finished_at = utcnow()
        row.metrics = {
            "result_label": RESULT_SIMULATED,
            "reason": "historical coverage is insufficient",
            "qualified_wallets": len(qualified),
            "simulated_pnl_usd": None,
            "pnl_available": False,
            "live_realized_pnl": False,
        }
        await store.session.flush()
        return row
    if not qualified:
        row.status = "succeeded"
        row.finished_at = utcnow()
        row.metrics = {
            "result_label": RESULT_SIMULATED,
            "qualified_wallets": 0,
            "closed_trades": 0,
            "simulated_pnl_usd": None,
            "pnl_available": False,
            "live_realized_pnl": False,
            "reason": (
                "No wallets currently qualify from complete realized reconstruction. "
                "Shadow and wallet-following results stay empty rather than invented."
            ),
        }
        await store.session.flush()
        return row

    trades: list[dict[str, Any]] = []
    size = (DEFAULT_RESEARCH_CAPITAL_USD * settings.max_position_pct).quantize(
        Decimal("0.00000001")
    )
    for item in qualified:
        wallet = item["wallet"]
        for link in await store.wallet_purchases(wallet.id):
            if link.first_observed_at is None:
                trades.append(
                    {
                        "status": "failed",
                        "reason": "purchase timestamp is unverified",
                        "wallet_id": str(wallet.id),
                        "token_id": str(link.token_id),
                    }
                )
                continue
            as_of = link.first_observed_at
            point_qualified = await store.qualified_wallets(as_of=as_of)
            qualified_ids = {entry["wallet"].id for entry in point_qualified}
            bars = priced_bars(await store.load_token_bars(link.token_id))
            visible = bars_as_of(bars, as_of)
            latest = latest_visible(bars, as_of)
            report = await store.report_for(link.token_id)
            verdict = point_in_time_verdict(
                verdict=report.verdict if report is not None else None,
                assessed_at=report.assessed_at if report is not None else None,
                as_of=as_of,
            )
            evaluation = smart_money_at(
                qualified=wallet.id in qualified_ids,
                purchase_observed=True,
                purchased_at=as_of,
                as_of=as_of,
                mcie_verdict=verdict,
                market_data_reliable=True,
                liquidity_usd=bar_liquidity(latest),
                price_usd=bar_price(latest),
                entry_price_usd=bar_price(visible[0]) if visible else None,
            )
            if not evaluation.get("viable"):
                continue
            buy = simulate_fill(
                bars,
                signal_at=as_of,
                side="buy",
                size_usd=size,
                max_slippage_bps=settings.max_slippage_bps,
            )
            if buy["status"] != "filled":
                trades.append(
                    {
                        "status": "failed",
                        "reason": buy["failure_reason"],
                        "wallet_id": str(wallet.id),
                        "token_id": str(link.token_id),
                    }
                )
                continue
            exit_at = link.last_observed_at
            if exit_at is None and bars:
                exit_at = bar_time(bars[-1])
            if not isinstance(exit_at, datetime):
                trades.append(
                    {
                        "status": "failed",
                        "reason": "exit timestamp is unverified",
                        "token_id": str(link.token_id),
                    }
                )
                continue
            sell = simulate_fill(
                bars,
                signal_at=exit_at,
                side="sell",
                size_usd=size,
                max_slippage_bps=settings.max_slippage_bps,
            )
            if sell["status"] != "filled":
                trades.append(
                    {
                        "status": "failed",
                        "reason": sell["failure_reason"],
                        "token_id": str(link.token_id),
                    }
                )
                continue
            proceeds = (sell["quantity"] * sell["fill_price_usd"]) - sell["fees_usd"]
            cost = (buy["quantity"] * buy["fill_price_usd"]) + buy["fees_usd"]
            trades.append(
                {
                    "status": "closed",
                    "wallet_id": str(wallet.id),
                    "token_id": str(link.token_id),
                    "pnl_usd": str((proceeds - cost).quantize(Decimal("0.00000001"))),
                    "result_label": RESULT_SIMULATED,
                }
            )
    metrics = summarize_trades(trades, capital=DEFAULT_RESEARCH_CAPITAL_USD)
    metrics["qualified_wallets"] = len(qualified)
    metrics["family"] = "wallet_follow"
    row.status = "succeeded"
    row.finished_at = utcnow()
    row.metrics = metrics
    await store.session.flush()
    return row


async def _simulate_family(
    store: HreStore,
    settings: Settings,
    *,
    family: str,
    token_limit: int,
    start_at: datetime | None,
    end_at: datetime | None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    tokens = await store.tokens_for_replay(limit=token_limit)
    size = (DEFAULT_RESEARCH_CAPITAL_USD * settings.max_position_pct).quantize(
        Decimal("0.00000001")
    )
    stop = settings.initial_stop_loss_pct
    trades: list[dict[str, Any]] = []
    diagnostics: dict[str, Any] = {
        "tokens_considered": len(tokens),
        "tokens_skipped_short_history": 0,
        "bars_evaluated": 0,
        "point_in_time_mcie_missing": 0,
        "quantitative_entries": 0,
        "trade_candidates": 0,
        "fill_attempts": 0,
    }
    qualified = await store.qualified_wallets()
    qualified_ids = {item["wallet"].id for item in qualified}
    purchases: dict[UUID, list[Any]] = {}
    if family in {"smart_money", "hybrid"}:
        for item in qualified:
            purchases[item["wallet"].id] = await store.wallet_purchases(item["wallet"].id)

    for token in tokens:
        bars = priced_bars(await store.load_token_bars(token.id))
        if start_at is not None:
            bars = [bar for bar in bars if (bar_time(bar) or start_at) >= start_at]
        if end_at is not None:
            bars = [bar for bar in bars if (bar_time(bar) or end_at) <= end_at]
        if len(bars) < MIN_BARS + 1:
            diagnostics["tokens_skipped_short_history"] += 1
            continue
        report = await store.report_for(token.id)
        position: dict[str, Any] | None = None
        for index in range(MIN_BARS - 1, len(bars) - 1):
            as_of = bar_time(bars[index])
            if as_of is None:
                continue
            diagnostics["bars_evaluated"] += 1
            visible = bars_as_of(bars, as_of)
            latest = latest_visible(bars, as_of)
            verdict = point_in_time_verdict(
                verdict=report.verdict if report is not None else None,
                assessed_at=report.assessed_at if report is not None else None,
                as_of=as_of,
            )
            if verdict is None:
                diagnostics["point_in_time_mcie_missing"] += 1
            top10 = None
            if report is not None and report.assessed_at <= as_of:
                raw = (report.holder_distribution or {}).get("top10_pct_ex_infra")
                top10 = Decimal(str(raw)) if raw is not None else None
            smart = _smart_for_token(
                token.id,
                as_of=as_of,
                qualified_ids=qualified_ids,
                purchases=purchases,
                latest=latest,
                visible=visible,
                verdict=verdict,
            )
            from mtip.db.models.mse import MarketRegimeSnapshot

            regime_row = await store.session.scalar(
                select(MarketRegimeSnapshot)
                .where(MarketRegimeSnapshot.observed_at <= as_of)
                .order_by(MarketRegimeSnapshot.observed_at.desc())
                .limit(1)
            )
            evaluation = evaluate_family(
                family,
                bars=bars,
                as_of=as_of,
                mcie_verdict=verdict,
                market_data_reliable=True,
                liquidity_usd=bar_liquidity(latest),
                volume_60m_usd=bar_volume(latest),
                smart_money=smart,
                top10_pct_ex_infra=top10,
                top10_max_pct=settings.screen_top10_holder_max_pct,
                regime=regime_row.regime if regime_row is not None else "unknown",
            )
            independent = evaluate_independent(
                visible,
                mcie_verdict=verdict,
                market_data_reliable=True,
            )
            if independent.get("entry"):
                diagnostics["quantitative_entries"] += 1
            if wants_entry(family, evaluation):
                diagnostics["trade_candidates"] += 1
            price = bar_price(latest)
            if position is not None and price is not None and position["entry_price"] > 0:
                change = (price - position["entry_price"]) / position["entry_price"]
                stop_hit = change <= stop
            else:
                stop_hit = False
            if position is not None and (wants_exit(family, evaluation, independent) or stop_hit):
                sell = simulate_fill(
                    bars,
                    signal_at=as_of,
                    side="sell",
                    size_usd=position["size_usd"],
                    max_slippage_bps=settings.max_slippage_bps,
                )
                if sell["status"] != "filled":
                    trades.append(
                        {
                            "status": "failed",
                            "reason": sell["failure_reason"],
                            "token_id": str(token.id),
                            "side": "sell",
                        }
                    )
                    continue
                proceeds = (position["quantity"] * sell["fill_price_usd"]) - sell["fees_usd"]
                cost = position["cost_usd"]
                trades.append(
                    {
                        "status": "closed",
                        "token_id": str(token.id),
                        "family": family,
                        "entry_at": position["entry_at"].isoformat(),
                        "exit_at": sell["filled_at"].isoformat(),
                        "pnl_usd": str((proceeds - cost).quantize(Decimal("0.00000001"))),
                        "fees_usd": str(position["fees_usd"] + sell["fees_usd"]),
                        "result_label": RESULT_SIMULATED,
                    }
                )
                position = None
                continue
            if position is None and wants_entry(family, evaluation):
                diagnostics["fill_attempts"] += 1
                buy = simulate_fill(
                    bars,
                    signal_at=as_of,
                    side="buy",
                    size_usd=size,
                    max_slippage_bps=settings.max_slippage_bps,
                )
                if buy["status"] != "filled":
                    trades.append(
                        {
                            "status": "failed",
                            "reason": buy["failure_reason"],
                            "token_id": str(token.id),
                            "side": "buy",
                        }
                    )
                    continue
                position = {
                    "quantity": buy["quantity"],
                    "entry_price": buy["fill_price_usd"],
                    "size_usd": size,
                    "fees_usd": buy["fees_usd"],
                    "cost_usd": (buy["quantity"] * buy["fill_price_usd"]) + buy["fees_usd"],
                    "entry_at": buy["filled_at"],
                }
        if position is not None:
            last_at = bar_time(bars[-1])
            if last_at is None:
                continue
            sell = simulate_fill(
                bars,
                signal_at=last_at,
                side="sell",
                size_usd=position["size_usd"],
                max_slippage_bps=settings.max_slippage_bps,
            )
            if sell["status"] != "filled":
                trades.append(
                    {
                        "status": "failed",
                        "reason": sell["failure_reason"] or "open position could not be closed",
                        "token_id": str(token.id),
                    }
                )
            else:
                proceeds = (position["quantity"] * sell["fill_price_usd"]) - sell["fees_usd"]
                trades.append(
                    {
                        "status": "closed",
                        "token_id": str(token.id),
                        "family": family,
                        "pnl_usd": str(
                            (proceeds - position["cost_usd"]).quantize(Decimal("0.00000001"))
                        ),
                        "result_label": RESULT_SIMULATED,
                    }
                )
    if diagnostics["trade_candidates"] == 0 and diagnostics["point_in_time_mcie_missing"] > 0:
        diagnostics["reason"] = (
            "No simulated fills: MCIE verdicts assessed after the replay timestamp were unused, "
            "and point-in-time security evidence was unavailable."
        )
    elif diagnostics["trade_candidates"] == 0:
        diagnostics["reason"] = (
            "No simulated fills: persisted bars did not produce a point-in-time trade candidate."
        )
    elif not trades:
        diagnostics["reason"] = "Trade candidates appeared, but no simulated fill completed."
    else:
        diagnostics["reason"] = None
    return trades, diagnostics


def _smart_for_token(
    token_id: UUID,
    *,
    as_of: datetime,
    qualified_ids: set[UUID],
    purchases: dict[UUID, list[Any]],
    latest: dict[str, Any],
    visible: list[dict[str, Any]],
    verdict: str | None,
) -> dict[str, Any]:
    purchase = None
    wallet_id = None
    for candidate_id, links in purchases.items():
        if candidate_id not in qualified_ids:
            continue
        for link in links:
            if link.token_id != token_id or link.first_observed_at is None:
                continue
            if link.first_observed_at > as_of:
                continue
            purchase = link
            wallet_id = candidate_id
            break
        if purchase is not None:
            break
    return smart_money_at(
        qualified=wallet_id is not None,
        purchase_observed=purchase is not None,
        purchased_at=purchase.first_observed_at if purchase is not None else None,
        as_of=as_of,
        mcie_verdict=verdict,
        market_data_reliable=True,
        liquidity_usd=bar_liquidity(latest),
        price_usd=bar_price(latest),
        entry_price_usd=bar_price(visible[0]) if visible else None,
    )
