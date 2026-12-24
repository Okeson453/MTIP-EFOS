from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from mtip.hre.fills import simulate_fill
from mtip.hre.metrics import summarize_trades
from mtip.hre.series import bars_as_of, first_bar_at_or_after
from mtip.hre.signals import point_in_time_verdict
from mtip.hre.types import RESULT_SIMULATED, SIMULATED_NOTE


def _bar(stamp: datetime, price: str, liquidity: str = "100000") -> dict[str, str]:
    return {
        "observed_at": stamp.isoformat(),
        "price_usd": price,
        "liquidity_usd": liquidity,
        "volume_60m_usd": "50000",
        "source": "persisted_observation",
    }


def test_point_in_time_bars_exclude_future_observations() -> None:
    start = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    bars = [
        _bar(start, "1.00"),
        _bar(start + timedelta(minutes=1), "1.10"),
        _bar(start + timedelta(minutes=2), "9.99"),
    ]
    visible = bars_as_of(bars, start + timedelta(minutes=1))
    assert [item["price_usd"] for item in visible] == ["1.00", "1.10"]
    assert all(item["price_usd"] != "9.99" for item in visible)


def test_fill_uses_later_observed_price_and_applies_costs() -> None:
    start = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    bars = [
        _bar(start, "1.00"),
        _bar(start + timedelta(seconds=20), "1.05"),
    ]
    fill = simulate_fill(
        bars,
        signal_at=start,
        side="buy",
        size_usd=Decimal("100"),
        max_slippage_bps=150,
        delay_seconds=15,
    )
    assert fill["status"] == "filled"
    assert fill["observed_price_usd"] == Decimal("1.05")
    assert fill["fill_price_usd"] > Decimal("1.05")
    assert fill["fees_usd"] == Decimal("0.30000000")
    assert fill["filled_at"] >= start + timedelta(seconds=15)


def test_fill_fails_without_liquidity_or_future_coverage() -> None:
    start = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    missing = simulate_fill(
        [_bar(start, "1.00")],
        signal_at=start,
        side="buy",
        size_usd=Decimal("100"),
        max_slippage_bps=150,
    )
    assert missing["status"] == "failed"
    illiquid = simulate_fill(
        [_bar(start + timedelta(seconds=20), "1.00", liquidity="")],
        signal_at=start,
        side="buy",
        size_usd=Decimal("100"),
        max_slippage_bps=150,
    )
    assert illiquid["status"] == "failed"
    oversized = simulate_fill(
        [_bar(start + timedelta(seconds=20), "1.00", liquidity="1000")],
        signal_at=start,
        side="buy",
        size_usd=Decimal("100"),
        max_slippage_bps=150,
    )
    assert oversized["status"] == "failed"


def test_future_mcie_verdict_is_unused() -> None:
    as_of = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    assert (
        point_in_time_verdict(
            verdict="pass",
            assessed_at=as_of + timedelta(minutes=5),
            as_of=as_of,
        )
        is None
    )
    assert point_in_time_verdict(verdict="pass", assessed_at=as_of, as_of=as_of) == "pass"


def test_first_bar_at_or_after_never_looks_backward() -> None:
    start = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    bars = [_bar(start, "1.00"), _bar(start + timedelta(seconds=30), "1.20")]
    chosen = first_bar_at_or_after(bars, start + timedelta(seconds=15))
    assert chosen is not None
    assert chosen["price_usd"] == "1.20"


def test_simulated_metrics_are_never_live_pnl() -> None:
    summary = summarize_trades(
        [{"status": "closed", "pnl_usd": "12.5"}, {"status": "failed"}],
        capital=Decimal("10000"),
    )
    assert summary["result_label"] == RESULT_SIMULATED
    assert summary["live_realized_pnl"] is False
    assert summary["simulated_pnl_usd"] == "12.5"
    assert "never actual realized live profit" in SIMULATED_NOTE
