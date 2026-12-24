from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

from mtip.hre.paper import (
    _paper_trailing_triggered,
    cap_paper_exit_size,
    leftover_paper_inventory,
    realized_paper_pnl_from_trades,
    reconstruct_paper_cash_from_trades,
)
from mtip.rme.checks import should_trigger_stop, stop_price, trailing_stop_price


def _bar(stamp: datetime, price: str) -> dict[str, str]:
    return {
        "observed_at": stamp.isoformat(),
        "price_usd": price,
        "liquidity_usd": "100000",
        "volume_60m_usd": "50000",
        "source": "persisted_observation",
    }


def test_paper_stop_uses_configured_loss_threshold() -> None:
    entry = Decimal("1.00")
    stop = stop_price(entry, Decimal("-0.08"))
    assert stop == Decimal("0.920000000000000000")
    assert should_trigger_stop(current_price_usd=Decimal("0.92"), stop_price_usd=stop)
    assert not should_trigger_stop(current_price_usd=Decimal("0.93"), stop_price_usd=stop)


def test_paper_trailing_triggers_after_real_retracement() -> None:
    start = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    bars = [
        _bar(start, "1.00"),
        _bar(start + timedelta(minutes=1), "1.20"),
        _bar(start + timedelta(minutes=2), "1.10"),
    ]
    assert _paper_trailing_triggered(
        bars,
        opened_at=start,
        entry=Decimal("1.00"),
        price=Decimal("1.10"),
        activation_pct=Decimal("0.15"),
        trail_pct=Decimal("0.08"),
    )
    trail = trailing_stop_price(high_water_mark_usd=Decimal("1.20"), trail_pct=Decimal("0.08"))
    assert Decimal("1.10") <= trail


def test_paper_exit_size_respects_observed_liquidity_cap() -> None:
    capped = cap_paper_exit_size(
        quantity=Decimal("1000000"),
        price=Decimal("0.01"),
        liquidity=Decimal("10000"),
    )
    assert capped == Decimal("200.00000000")
    uncapped = cap_paper_exit_size(
        quantity=Decimal("10"),
        price=Decimal("1"),
        liquidity=Decimal("100000"),
    )
    assert uncapped == Decimal("10.00000000")


def _trade(
    *,
    token_id: UUID,
    side: str,
    quantity: str,
    price: str,
    fees: str,
    executed_at: datetime,
) -> SimpleNamespace:
    return SimpleNamespace(
        token_id=token_id,
        side=side,
        status="filled",
        quantity=Decimal(quantity),
        simulated_fill_price_usd=Decimal(price),
        fees_usd=Decimal(fees),
        executed_at=executed_at,
        strategy_id=None,
    )


def test_paper_realized_pnl_and_cash_include_verified_fees() -> None:
    token_id = uuid4()
    start = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    trades = [
        _trade(
            token_id=token_id,
            side="buy",
            quantity="10",
            price="1.00",
            fees="0.10",
            executed_at=start,
        ),
        _trade(
            token_id=token_id,
            side="sell",
            quantity="10",
            price="1.20",
            fees="0.12",
            executed_at=start + timedelta(minutes=1),
        ),
    ]
    realized = realized_paper_pnl_from_trades(trades)  # type: ignore[arg-type]
    cash = reconstruct_paper_cash_from_trades(Decimal("10000"), trades)  # type: ignore[arg-type]
    leftover = leftover_paper_inventory(trades)  # type: ignore[arg-type]
    assert realized == Decimal("1.78000000")
    assert cash == Decimal("10001.78000000")
    assert leftover == {}
    assert cash == Decimal("10000") + realized
