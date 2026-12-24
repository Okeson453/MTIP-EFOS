from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from mtip.tae.metrics import match_fifo, performance_from_lots, window_pnl
from mtip.tae.types import BOOKS, TAE_NOTE


def test_fifo_skips_fills_without_verified_price_or_fees() -> None:
    token_id = uuid4()
    start = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    lots, skipped = match_fifo(
        [
            {
                "token_id": token_id,
                "side": "buy",
                "quantity": Decimal("2"),
                "price_usd": None,
                "fees_usd": Decimal("0.10"),
                "executed_at": start,
            },
            {
                "token_id": token_id,
                "side": "buy",
                "quantity": Decimal("2"),
                "price_usd": Decimal("1.00"),
                "fees_usd": None,
                "executed_at": start + timedelta(minutes=1),
            },
        ]
    )
    assert lots == []
    assert skipped == 2


def test_fifo_realized_pnl_subtracts_verified_fees() -> None:
    token_id = uuid4()
    start = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    lots, skipped = match_fifo(
        [
            {
                "token_id": token_id,
                "side": "buy",
                "quantity": Decimal("2"),
                "price_usd": Decimal("1.00"),
                "fees_usd": Decimal("0.10"),
                "executed_at": start,
            },
            {
                "token_id": token_id,
                "side": "sell",
                "quantity": Decimal("2"),
                "price_usd": Decimal("1.50"),
                "fees_usd": Decimal("0.10"),
                "executed_at": start + timedelta(minutes=5),
            },
        ]
    )
    assert skipped == 0
    assert len(lots) == 1
    assert lots[0].pnl_usd == Decimal("0.80000000")
    realized = window_pnl(lots, since=None)
    assert realized["available"] is True
    assert realized["value"] == "0.80000000"


def test_fifo_partial_sell_keeps_remaining_buy_fees() -> None:
    token_id = uuid4()
    start = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    lots, skipped = match_fifo(
        [
            {
                "id": "buy-1",
                "token_id": token_id,
                "side": "buy",
                "quantity": Decimal("10"),
                "price_usd": Decimal("1.00"),
                "fees_usd": Decimal("0.10"),
                "executed_at": start,
            },
            {
                "id": "sell-1",
                "token_id": token_id,
                "side": "sell",
                "quantity": Decimal("4"),
                "price_usd": Decimal("1.00"),
                "fees_usd": Decimal("0.04"),
                "executed_at": start,
            },
            {
                "id": "sell-2",
                "token_id": token_id,
                "side": "sell",
                "quantity": Decimal("6"),
                "price_usd": Decimal("1.00"),
                "fees_usd": Decimal("0.06"),
                "executed_at": start + timedelta(minutes=1),
            },
        ]
    )
    assert skipped == 0
    assert len(lots) == 2
    assert sum((lot.fees_usd for lot in lots), Decimal("0")) == Decimal("0.20000000")
    assert sum((lot.pnl_usd for lot in lots), Decimal("0")) == Decimal("-0.20000000")


def test_empty_sample_stays_insufficient() -> None:
    realized = window_pnl([], since=None)
    assert realized["available"] is False
    assert realized["state"] == "insufficient_sample"
    assert realized["value"] is None
    performance = performance_from_lots([], capital=None, book="live")
    assert performance["sample_state"] == "insufficient_sample"
    assert performance["win_rate"]["available"] is False
    assert performance["max_drawdown"]["available"] is False


def test_drawdown_requires_configured_capital() -> None:
    token_id = uuid4()
    start = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    lots, _skipped = match_fifo(
        [
            {
                "token_id": token_id,
                "side": "buy",
                "quantity": Decimal("1"),
                "price_usd": Decimal("2.00"),
                "fees_usd": Decimal("0"),
                "executed_at": start,
            },
            {
                "token_id": token_id,
                "side": "sell",
                "quantity": Decimal("1"),
                "price_usd": Decimal("1.00"),
                "fees_usd": Decimal("0"),
                "executed_at": start + timedelta(minutes=2),
            },
        ]
    )
    performance = performance_from_lots(lots, capital=None, book="paper")
    assert performance["max_drawdown"]["available"] is False
    assert performance["max_drawdown"]["state"] == "unconfigured"
    funded = performance_from_lots(lots, capital=Decimal("100"), book="paper")
    assert funded["max_drawdown"]["available"] is True
    assert funded["win_rate"]["value"] == "0.000000"


def test_books_and_note_keep_labels_separate() -> None:
    assert BOOKS == ("live", "paper", "shadow", "simulated")
    assert "never live realized profit" in TAE_NOTE
