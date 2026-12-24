"""Walk-forward, out-of-sample, Monte Carlo, and regime validation."""

from __future__ import annotations

import random
from datetime import datetime
from decimal import Decimal
from typing import Any

from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.research import HistoricalBacktest
from mtip.hre.backtest import _simulate_family
from mtip.hre.coverage import measure_coverage
from mtip.hre.metrics import summarize_trades
from mtip.hre.persist import HreStore
from mtip.hre.series import parse_time, priced_bars
from mtip.hre.types import (
    DEFAULT_RESEARCH_CAPITAL_USD,
    MIN_MONTE_CARLO_TRADES,
    MONTE_CARLO_PATHS,
    REGIME_WINDOWS,
    RESULT_SIMULATED,
    WALK_FORWARD_FOLDS,
)
from mtip.mse.regime import classify_regime
from mtip.mse.types import MIN_OOS_SAMPLE, OOS_FRACTION


async def run_walk_forward(
    store: HreStore,
    settings: Settings,
    *,
    family: str,
    token_limit: int,
) -> HistoricalBacktest:
    coverage = await measure_coverage(store.session)
    row = store.new_backtest(
        kind="walk_forward",
        strategy_id=None,
        params={"family": family, "folds": WALK_FORWARD_FOLDS},
        coverage=coverage,
    )
    row.status = "running"
    row.started_at = utcnow()
    await store.save_backtest(row)
    if not coverage["sufficient"]:
        return await _fail(store, row, coverage, "historical coverage is insufficient")
    stamps = await _timeline(store, token_limit)
    if len(stamps) < WALK_FORWARD_FOLDS * 2:
        return await _fail(store, row, coverage, "timeline is too short for walk-forward folds")
    fold_size = max(1, len(stamps) // WALK_FORWARD_FOLDS)
    folds: list[dict[str, Any]] = []
    oos_trades: list[dict[str, Any]] = []
    for index in range(1, WALK_FORWARD_FOLDS):
        start = stamps[index * fold_size]
        end_index = min(len(stamps) - 1, ((index + 1) * fold_size) - 1)
        end = stamps[end_index]
        trades, _diagnostics = await _simulate_family(
            store,
            settings,
            family=family,
            token_limit=token_limit,
            start_at=start,
            end_at=end,
        )
        metrics = summarize_trades(trades, capital=DEFAULT_RESEARCH_CAPITAL_USD)
        folds.append(
            {
                "fold": index,
                "start_at": start.isoformat(),
                "end_at": end.isoformat(),
                "metrics": metrics,
            }
        )
        oos_trades.extend(trades)
    split = stamps[int(len(stamps) * (1 - float(OOS_FRACTION)))]
    oos, _oos_diagnostics = await _simulate_family(
        store,
        settings,
        family=family,
        token_limit=token_limit,
        start_at=split,
        end_at=stamps[-1],
    )
    oos_metrics = summarize_trades(oos, capital=DEFAULT_RESEARCH_CAPITAL_USD)
    closed = int(oos_metrics["closed_trades"])
    row.status = "succeeded"
    row.finished_at = utcnow()
    row.metrics = {
        "result_label": RESULT_SIMULATED,
        "live_realized_pnl": False,
        "family": family,
        "folds": folds,
        "out_of_sample": oos_metrics,
        "oos_fraction": str(OOS_FRACTION),
        "oos_sample_ok": closed >= MIN_OOS_SAMPLE,
        "note": (
            "Walk-forward and out-of-sample windows use only observations inside each fold. "
            "Simulated PnL is never live realized profit."
        ),
    }
    await store.session.flush()
    return row


async def run_monte_carlo(
    store: HreStore,
    settings: Settings,
    *,
    family: str,
    token_limit: int,
    seed: int = 9,
) -> HistoricalBacktest:
    coverage = await measure_coverage(store.session)
    row = store.new_backtest(
        kind="monte_carlo",
        strategy_id=None,
        params={"family": family, "paths": MONTE_CARLO_PATHS, "seed": seed},
        coverage=coverage,
    )
    row.status = "running"
    row.started_at = utcnow()
    await store.save_backtest(row)
    if not coverage["sufficient"]:
        return await _fail(store, row, coverage, "historical coverage is insufficient")
    trades, _diagnostics = await _simulate_family(
        store,
        settings,
        family=family,
        token_limit=token_limit,
        start_at=None,
        end_at=None,
    )
    closed = [
        Decimal(str(item["pnl_usd"]))
        for item in trades
        if item.get("status") == "closed" and item.get("pnl_usd") is not None
    ]
    if len(closed) < MIN_MONTE_CARLO_TRADES:
        row.status = "succeeded"
        row.finished_at = utcnow()
        row.metrics = {
            "result_label": RESULT_SIMULATED,
            "live_realized_pnl": False,
            "closed_trades": len(closed),
            "paths": 0,
            "simulated_pnl_usd": None,
            "pnl_available": False,
            "reason": "insufficient simulated trades to resample observed outcomes",
        }
        await store.session.flush()
        return row
    rng = random.Random(seed)  # noqa: S311 - deterministic research resampling, not crypto
    terminals: list[Decimal] = []
    for _path in range(MONTE_CARLO_PATHS):
        equity = DEFAULT_RESEARCH_CAPITAL_USD
        for _step in range(len(closed)):
            equity += rng.choice(closed)
        terminals.append(equity)
    terminals.sort()
    row.status = "succeeded"
    row.finished_at = utcnow()
    row.metrics = {
        "result_label": RESULT_SIMULATED,
        "live_realized_pnl": False,
        "closed_trades": len(closed),
        "paths": MONTE_CARLO_PATHS,
        "seed": seed,
        "p05_equity_usd": str(terminals[int(0.05 * (len(terminals) - 1))]),
        "p50_equity_usd": str(terminals[int(0.50 * (len(terminals) - 1))]),
        "p95_equity_usd": str(terminals[int(0.95 * (len(terminals) - 1))]),
        "note": (
            "Monte Carlo resamples observed simulated trade outcomes only. "
            "Prices are never invented."
        ),
    }
    await store.session.flush()
    return row


async def run_regime_report(
    store: HreStore,
    settings: Settings,
    *,
    family: str,
    token_limit: int,
) -> HistoricalBacktest:
    coverage = await measure_coverage(store.session)
    row = store.new_backtest(
        kind="regime",
        strategy_id=None,
        params={"family": family, "regimes": list(REGIME_WINDOWS)},
        coverage=coverage,
    )
    row.status = "running"
    row.started_at = utcnow()
    await store.save_backtest(row)
    if not coverage["sufficient"]:
        return await _fail(store, row, coverage, "historical coverage is insufficient")
    tokens = await store.tokens_for_replay(limit=token_limit)
    series: dict[str, list[dict[str, Any]]] = {}
    stamps: list[datetime] = []
    for token in tokens:
        bars = priced_bars(await store.load_token_bars(token.id))
        series[str(token.id)] = bars
        for bar in bars:
            stamp = parse_time(bar.get("observed_at"))
            if stamp is not None:
                stamps.append(stamp)
    stamps = sorted(set(stamps))
    reports: dict[str, Any] = {}
    for regime in REGIME_WINDOWS:
        windows = 0
        if len(stamps) >= 8:
            step = max(1, len(stamps) // 6)
            for index in range(0, len(stamps) - step, step):
                start = stamps[index]
                end = stamps[min(len(stamps) - 1, index + step)]
                sliced = {
                    key: [
                        bar
                        for bar in bars
                        if (stamp := parse_time(bar.get("observed_at"))) is not None
                        and start <= stamp <= end
                    ]
                    for key, bars in series.items()
                }
                classified = classify_regime(sliced)
                if classified.get("regime") == regime:
                    windows += 1
        if windows == 0:
            reports[regime] = {
                "windows": 0,
                "status": "insufficient_coverage",
                "simulated_pnl_usd": None,
                "pnl_available": False,
                "reason": f"no persisted window classified as {regime}",
                "result_label": RESULT_SIMULATED,
            }
            continue
        regime_trades: list[dict[str, Any]] = []
        if len(stamps) >= 8:
            step = max(1, len(stamps) // 6)
            for index in range(0, len(stamps) - step, step):
                start = stamps[index]
                end = stamps[min(len(stamps) - 1, index + step)]
                sliced = {
                    key: [
                        bar
                        for bar in bars
                        if (stamp := parse_time(bar.get("observed_at"))) is not None
                        and start <= stamp <= end
                    ]
                    for key, bars in series.items()
                }
                classified = classify_regime(sliced)
                if classified.get("regime") != regime:
                    continue
                window_trades, _window_diagnostics = await _simulate_family(
                    store,
                    settings,
                    family=family,
                    token_limit=token_limit,
                    start_at=start,
                    end_at=end,
                )
                regime_trades.extend(window_trades)
        metrics = summarize_trades(regime_trades, capital=DEFAULT_RESEARCH_CAPITAL_USD)
        metrics["windows"] = windows
        metrics["status"] = "reported"
        reports[regime] = metrics
    row.status = "succeeded"
    row.finished_at = utcnow()
    row.metrics = {
        "result_label": RESULT_SIMULATED,
        "live_realized_pnl": False,
        "family": family,
        "regimes": reports,
        "note": (
            "Each of the six regimes is reported from persisted observations. "
            "Missing regimes stay insufficient_coverage."
        ),
    }
    await store.session.flush()
    return row


async def _timeline(store: HreStore, token_limit: int) -> list[datetime]:
    stamps: list[datetime] = []
    for token in await store.tokens_for_replay(limit=token_limit):
        for bar in priced_bars(await store.load_token_bars(token.id)):
            stamp = parse_time(bar.get("observed_at"))
            if stamp is not None:
                stamps.append(stamp)
    return sorted(set(stamps))


async def _fail(
    store: HreStore,
    row: HistoricalBacktest,
    coverage: dict[str, Any],
    reason: str,
) -> HistoricalBacktest:
    row.status = "failed"
    row.finished_at = utcnow()
    row.metrics = {
        "result_label": RESULT_SIMULATED,
        "live_realized_pnl": False,
        "reason": reason,
        "coverage_reasons": coverage.get("reasons"),
        "simulated_pnl_usd": None,
        "pnl_available": False,
    }
    await store.session.flush()
    return row
