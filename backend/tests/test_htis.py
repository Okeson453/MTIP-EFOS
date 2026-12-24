from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from mtip.htis.addresses import is_solana_address
from mtip.htis.classify import classify_wallet, is_profitable_label_allowed, matched_classifications
from mtip.htis.lots import LedgerState, apply_fee, close_lots, mark_unrealized, open_lot
from mtip.htis.metrics import compute_metrics, max_drawdown
from mtip.htis.parse import classify_flow, parse_wallet_transaction
from mtip.htis.reconstruct import ObservedTransaction, reconstruct_transactions
from mtip.htis.types import CLASSIFICATIONS

WALLET = "Wallet1111111111111111111111111111111111111"
MINT = "Mint111111111111111111111111111111111111111"


def _ts(minutes: int = 0) -> datetime:
    return datetime(2026, 12, 1, 12, 0, tzinfo=UTC) + timedelta(minutes=minutes)


def test_fifo_lots_are_lot_accurate() -> None:
    state = LedgerState()
    open_lot(
        state,
        mint=MINT,
        quantity=Decimal("10"),
        cost_usd=Decimal("100"),
        opened_at=_ts(0),
        tx_hash="buy-1",
    )
    open_lot(
        state,
        mint=MINT,
        quantity=Decimal("10"),
        cost_usd=Decimal("200"),
        opened_at=_ts(1),
        tx_hash="buy-2",
    )
    close_lots(
        state,
        mint=MINT,
        quantity=Decimal("12"),
        proceeds_usd=Decimal("180"),
        closed_at=_ts(10),
        tx_hash="sell-1",
    )
    assert len(state.closed) == 2
    first, second = state.closed
    assert first.quantity == Decimal("10")
    assert first.cost_usd == Decimal("100")
    assert first.proceeds_usd == Decimal("150")
    assert first.pnl_usd == Decimal("50")
    assert second.quantity == Decimal("2")
    assert second.cost_usd == Decimal("40")
    assert second.proceeds_usd == Decimal("30")
    assert second.pnl_usd == Decimal("-10")
    remaining = state.lots[MINT][0]
    assert remaining.quantity == Decimal("8")
    assert remaining.cost_usd == Decimal("160")


def test_fees_reduce_realized_pnl() -> None:
    state = LedgerState()
    apply_fee(state, Decimal("2"))
    open_lot(
        state,
        mint=MINT,
        quantity=Decimal("1"),
        cost_usd=Decimal("10"),
        opened_at=_ts(0),
        tx_hash="buy",
    )
    close_lots(
        state,
        mint=MINT,
        quantity=Decimal("1"),
        proceeds_usd=Decimal("15"),
        closed_at=_ts(5),
        tx_hash="sell",
    )
    metrics = compute_metrics(state, unrealized_pnl_usd=None)
    assert metrics["realized_pnl_usd"] == Decimal("3")
    assert metrics["profitable"] is True


def test_inventory_gap_does_not_invent_lots() -> None:
    state = LedgerState()
    close_lots(
        state,
        mint=MINT,
        quantity=Decimal("5"),
        proceeds_usd=Decimal("50"),
        closed_at=_ts(1),
        tx_hash="sell-missing-history",
    )
    assert state.inventory_gaps == 1
    assert state.closed == []
    metrics = compute_metrics(state, unrealized_pnl_usd=Decimal("25"))
    assert metrics["includes_unrealized_only"] is True
    assert metrics["profitable"] is False
    assert is_profitable_label_allowed(metrics) is False


def test_incomplete_history_never_allows_profitable_label() -> None:
    metrics = {
        "includes_unrealized_only": False,
        "realized_pnl_usd": Decimal("12.5"),
        "priced_trade_count": 3,
        "profitable": True,
    }
    assert is_profitable_label_allowed(metrics, {"complete": False}) is False
    assert is_profitable_label_allowed(metrics, {"complete": True}) is True
    labels = classify_wallet(
        {
            **metrics,
            "win_rate": Decimal("0.80"),
            "profit_factor": Decimal("2.0"),
            "priced_trade_count": 8,
        },
        activity={},
        completeness={"complete": False},
    )
    matched = matched_classifications(labels)
    assert "smart_money" not in matched
    assert "consistently_profitable" not in matched


def test_unrealized_gains_alone_never_classify_profitable() -> None:
    state = LedgerState()
    open_lot(
        state,
        mint=MINT,
        quantity=Decimal("4"),
        cost_usd=Decimal("40"),
        opened_at=_ts(0),
        tx_hash="buy",
    )
    unrealized, missing = mark_unrealized(state, {MINT: Decimal("20")})
    assert missing == 0
    assert unrealized == Decimal("40")
    metrics = compute_metrics(state, unrealized_pnl_usd=unrealized)
    assert metrics["includes_unrealized_only"] is True
    assert metrics["profitable"] is False
    labels = classify_wallet(
        metrics,
        activity={"early_entries": 0},
        completeness={"complete": True},
    )
    matched = matched_classifications(labels)
    assert "smart_money" not in matched
    assert "consistently_profitable" not in matched


def test_drawdown_and_metric_math() -> None:
    assert max_drawdown([Decimal("0"), Decimal("10"), Decimal("4"), Decimal("12")]) == Decimal(
        "0.6"
    )
    assert max_drawdown([Decimal("0"), Decimal("-2"), Decimal("-12")]) == Decimal("1")
    state = LedgerState()
    open_lot(
        state,
        mint=MINT,
        quantity=Decimal("1"),
        cost_usd=Decimal("10"),
        opened_at=_ts(0),
        tx_hash="b1",
    )
    close_lots(
        state,
        mint=MINT,
        quantity=Decimal("1"),
        proceeds_usd=Decimal("20"),
        closed_at=_ts(60),
        tx_hash="s1",
    )
    open_lot(
        state,
        mint=MINT,
        quantity=Decimal("1"),
        cost_usd=Decimal("10"),
        opened_at=_ts(70),
        tx_hash="b2",
    )
    close_lots(
        state,
        mint=MINT,
        quantity=Decimal("1"),
        proceeds_usd=Decimal("5"),
        closed_at=_ts(80),
        tx_hash="s2",
    )
    metrics = compute_metrics(state, unrealized_pnl_usd=None)
    assert metrics["win_rate"] == Decimal("0.5")
    assert metrics["average_roi"] == Decimal("0.25")
    assert metrics["median_roi"] == Decimal("0.25")
    assert metrics["realized_pnl_usd"] == Decimal("5")
    assert metrics["average_winning_trade_usd"] == Decimal("10")
    assert metrics["average_losing_trade_usd"] == Decimal("-5")
    assert metrics["profit_factor"] == Decimal("2")
    assert metrics["priced_trade_count"] == 2
    assert metrics["median_hold_seconds"] is not None


def _metrics(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "realized_pnl_usd": Decimal("100"),
        "win_rate": Decimal("0.70"),
        "profit_factor": Decimal("2.0"),
        "max_drawdown": Decimal("0.10"),
        "median_hold_seconds": Decimal("20000"),
        "consistency_score": Decimal("0.80"),
        "priced_trade_count": 10,
        "trade_count": 12,
        "includes_unrealized_only": False,
        "profitable": True,
        "failed_transactions": 0,
    }
    base.update(overrides)
    return base


def test_classification_output_covers_all_eleven_categories() -> None:
    labels = classify_wallet(_metrics(), activity={}, completeness={"complete": True})
    assert [row["classification"] for row in labels] == list(CLASSIFICATIONS)


@pytest.mark.parametrize(
    ("name", "metrics", "activity", "completeness"),
    [
        ("smart_money", _metrics(), {}, {"complete": True}),
        ("consistently_profitable", _metrics(), {}, {"complete": True}),
        (
            "early_buyer",
            _metrics(profitable=False, priced_trade_count=1),
            {"early_entries": 2},
            {"complete": True},
        ),
        (
            "momentum_trader",
            _metrics(profitable=False, priced_trade_count=1),
            {"momentum_entries": 2},
            {"complete": True},
        ),
        (
            "swing_trader",
            _metrics(median_hold_seconds=Decimal("20000"), trade_count=4, profitable=False),
            {},
            {"complete": True},
        ),
        (
            "high_frequency_trader",
            _metrics(median_hold_seconds=Decimal("300"), trade_count=12, profitable=False),
            {"trades_per_day": Decimal("25")},
            {"complete": True},
        ),
        (
            "insider_associated",
            _metrics(profitable=False, priced_trade_count=1),
            {"is_deployer": True},
            {"complete": True},
        ),
        (
            "sniper",
            _metrics(profitable=False, priced_trade_count=1),
            {"sniper_entries": 1},
            {"complete": True},
        ),
        (
            "market_maker",
            _metrics(profitable=False, priced_trade_count=1),
            {"buy_count": 10, "sell_count": 9},
            {"complete": True},
        ),
        (
            "suspected_coordinated",
            _metrics(profitable=False, priced_trade_count=1),
            {"coordinated_matches": 2},
            {"complete": True},
        ),
        (
            "high_risk",
            _metrics(max_drawdown=Decimal("0.55"), profitable=False),
            {},
            {"complete": True},
        ),
    ],
)
def test_each_classification_can_match(
    name: str,
    metrics: dict[str, object],
    activity: dict[str, object],
    completeness: dict[str, object],
) -> None:
    labels = classify_wallet(metrics, activity=activity, completeness=completeness)
    matched = matched_classifications(labels)
    assert name in matched


def test_each_classification_has_a_negative_case() -> None:
    labels = classify_wallet(
        _metrics(
            realized_pnl_usd=Decimal("-5"),
            win_rate=Decimal("0.20"),
            profit_factor=Decimal("0.4"),
            max_drawdown=Decimal("0.10"),
            median_hold_seconds=Decimal("100"),
            consistency_score=Decimal("0.10"),
            priced_trade_count=1,
            trade_count=1,
            profitable=False,
            failed_transactions=0,
        ),
        activity={
            "early_entries": 0,
            "momentum_entries": 0,
            "trades_per_day": Decimal("1"),
            "is_deployer": False,
            "deployer_token_buys": 0,
            "sniper_entries": 0,
            "buy_count": 1,
            "sell_count": 0,
            "coordinated_matches": 0,
            "illiquid_trades": 0,
        },
        completeness={"complete": True},
    )
    assert matched_classifications(labels) == []


def test_failed_transaction_does_not_open_lots() -> None:
    raw = {
        "meta": {
            "err": {"InstructionError": [0, "Custom"]},
            "fee": 5000,
            "preBalances": [1_000_000_000],
            "postBalances": [999_995_000],
            "preTokenBalances": [],
            "postTokenBalances": [
                {
                    "owner": WALLET,
                    "mint": MINT,
                    "uiTokenAmount": {"amount": "1000"},
                }
            ],
        },
        "transaction": {"message": {"accountKeys": [WALLET]}},
    }
    parsed = parse_wallet_transaction(raw, WALLET)
    assert parsed["status"] == "failed"
    assert classify_flow(parsed) == []


def test_parse_buy_against_native_sol() -> None:
    raw = {
        "meta": {
            "err": None,
            "fee": 5000,
            "preBalances": [2_000_000_000],
            "postBalances": [999_995_000],
            "preTokenBalances": [],
            "postTokenBalances": [
                {
                    "owner": WALLET,
                    "mint": MINT,
                    "uiTokenAmount": {"amount": "1000000"},
                }
            ],
        },
        "transaction": {"message": {"accountKeys": [{"pubkey": WALLET}]}},
    }
    parsed = parse_wallet_transaction(raw, WALLET)
    flows = classify_flow(parsed)
    assert len(flows) == 1
    assert flows[0]["side"] == "buy"
    assert flows[0]["quote_is_native_sol"] is True


def test_reconstruct_marks_missing_prices_unpriced() -> None:
    raw = {
        "meta": {
            "err": None,
            "fee": 5000,
            "preBalances": [2_000_000_000],
            "postBalances": [999_995_000],
            "preTokenBalances": [],
            "postTokenBalances": [
                {
                    "owner": WALLET,
                    "mint": MINT,
                    "uiTokenAmount": {"amount": "1000000"},
                }
            ],
        },
        "transaction": {"message": {"accountKeys": [WALLET]}},
    }
    result = reconstruct_transactions(
        WALLET,
        [ObservedTransaction(tx_hash="sig-1", block_time=_ts(0), slot=1, raw=raw)],
        price_at=lambda _mint, _at: None,
        decimals_of=lambda _mint: 6,
        launch_at=lambda _mint: None,
        liquidity_at=lambda _mint, _at: None,
        current_marks={MINT: None},
        history_meta={"walk_complete": False, "truncated_transactions": True, "reasons": []},
    )
    assert result.completeness["complete"] is False
    assert result.state.unpriced_events >= 1
    metrics = result.activity["metrics"]
    assert metrics["profitable"] is False
    assert metrics["realized_pnl_usd"] is None


def test_solana_address_validation() -> None:
    assert is_solana_address("11111111111111111111111111111111") is True
    assert is_solana_address("not a wallet") is False
