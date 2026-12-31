"""Phase 3 wallet qualification, copy modes, and fail-closed entry rules."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from mtip.copytrade.engines import (
    classify_source_event,
    classify_wallet_maturity,
    consensus_copy,
    copy_exit_decision,
    detect_position_change,
    entry_price_deviation,
    follower_attribution,
    follower_size,
    intelligent_entry_quality,
    qualify_wallet,
    signal_freshness,
    trading_pnl_excludes_transfers,
    validate_copy_entry,
)
from mtip.htis.lots import LedgerState, close_lots, open_lot
from mtip.htis.metrics import compute_metrics


def test_established_and_emerging_wallets_are_distinct() -> None:
    one = classify_wallet_maturity(complete=True, priced_trades=1, window_days=90)
    assert one["maturity"] == "unclassified"
    emerging = classify_wallet_maturity(complete=False, priced_trades=5, window_days=7)
    assert emerging["maturity"] == "emerging"
    established = classify_wallet_maturity(complete=True, priced_trades=24, window_days=90)
    assert established["maturity"] == "established"


def test_qualification_rejects_single_metric_and_unrealized_profit() -> None:
    rejected = qualify_wallet(
        maturity="established",
        complete=True,
        realized_pnl_usd=Decimal("100"),
        net_realized_pnl_usd=Decimal("90"),
        win_rate=None,
        profit_factor=None,
        max_drawdown=None,
        trade_count=30,
        consistency=None,
        includes_unrealized_only=False,
        manipulation=False,
        insider=False,
        follower_delay_penalty=Decimal("0.02"),
    )
    assert rejected["qualification_status"] == "rejected"
    assert rejected["single_metric_qualification"] is False
    emerging = qualify_wallet(
        maturity="emerging",
        complete=False,
        realized_pnl_usd=Decimal("20"),
        net_realized_pnl_usd=Decimal("18"),
        win_rate=Decimal("0.70"),
        profit_factor=Decimal("1.4"),
        max_drawdown=Decimal("0.20"),
        trade_count=5,
        consistency=Decimal("0.60"),
        includes_unrealized_only=False,
        manipulation=False,
        insider=False,
        follower_delay_penalty=Decimal("0.02"),
    )
    assert emerging["qualification_status"] == "emerging_watch"
    assert Decimal(emerging["confidence"]) < Decimal("0.50")


def test_transfers_are_not_genuine_purchases_or_trading_profit() -> None:
    classified = classify_source_event(
        side=None,
        quote_amount=None,
        token_delta=Decimal("10"),
        status="confirmed",
    )
    assert classified["event_type"] == "transfer_in"
    assert classified["genuine_purchase"] is False
    summary = trading_pnl_excludes_transfers(
        [{"side": "buy"}, {"side": "transfer_in"}, {"side": "sell"}]
    )
    assert summary["transfer_count"] == 1
    assert summary["transfers_excluded_from_pnl"] is True
    state = LedgerState()
    open_lot(
        state,
        mint="mint",
        quantity=Decimal("10"),
        cost_usd=None,
        opened_at=datetime(2026, 12, 1, tzinfo=UTC),
        tx_hash="transfer-in",
    )
    close_lots(
        state,
        mint="mint",
        quantity=Decimal("10"),
        proceeds_usd=Decimal("50"),
        closed_at=datetime(2026, 12, 2, tzinfo=UTC),
        tx_hash="sell",
    )
    metrics = compute_metrics(state, unrealized_pnl_usd=None)
    assert metrics["realized_pnl_usd"] is None
    assert metrics["profitable"] is False


def test_monitoring_detects_buys_partial_sells_and_full_exits() -> None:
    assert detect_position_change(previous_qty=None, current_qty=Decimal("5")) == "new_purchase"
    assert (
        detect_position_change(previous_qty=Decimal("5"), current_qty=Decimal("8"))
        == "additional_purchase"
    )
    assert (
        detect_position_change(previous_qty=Decimal("8"), current_qty=Decimal("3"))
        == "partial_sell"
    )
    assert (
        detect_position_change(previous_qty=Decimal("3"), current_qty=Decimal("0")) == "full_exit"
    )
    buy = classify_source_event(
        side="buy",
        quote_amount=Decimal("1000"),
        token_delta=Decimal("10"),
        status="confirmed",
    )
    assert buy["genuine_purchase"] is True


def test_stale_signals_and_entry_deviation_are_rejected() -> None:
    now = datetime(2026, 12, 31, 12, 0, tzinfo=UTC)
    stale = signal_freshness(
        observed_at=now - timedelta(seconds=300),
        now=now,
        max_age_seconds=120,
    )
    assert stale["fresh"] is False
    deviation = entry_price_deviation(
        source_price=Decimal("1.00"),
        follower_price=Decimal("1.20"),
        max_deviation=Decimal("0.08"),
    )
    assert deviation["allowed"] is False
    blocked = validate_copy_entry(
        mint="mint",
        chain="solana",
        mcie_verdict="pass",
        qualification_status="qualified",
        signal_fresh=False,
        buy_quote=Decimal("1"),
        sell_quote=Decimal("1"),
        liquidity_usd=Decimal("50000"),
        slippage_bps=40,
        max_slippage_bps=150,
        price_deviation_allowed=True,
        holder_concentration=Decimal("0.10"),
        max_holder_concentration=Decimal("0.25"),
        adversarial_high_risk=False,
        available_capital=Decimal("1000"),
        risk_authorized=False,
    )
    assert blocked["eligible"] is False
    assert "risk_authorization_required" in blocked["reasons"]
    assert blocked["copied_only_because_wallet_bought"] is False


def test_follower_sizing_never_copies_source_size() -> None:
    sized = follower_size(
        mode="confidence",
        capital_usd=Decimal("1000"),
        reliability=Decimal("0.70"),
        opportunity_score=Decimal("0.80"),
        liquidity_usd=Decimal("80000"),
        reserved_usd=Decimal("0"),
        requested_usd=Decimal("50"),
        max_allocation_pct=Decimal("0.05"),
        open_positions=0,
        max_positions=5,
    )
    assert sized["copies_source_size"] is False
    assert sized["size_usd"] is not None
    missing = follower_size(
        mode="confidence",
        capital_usd=Decimal("1000"),
        reliability=None,
        opportunity_score=Decimal("0.80"),
        liquidity_usd=Decimal("80000"),
        reserved_usd=Decimal("0"),
        requested_usd=Decimal("50"),
        max_allocation_pct=Decimal("0.05"),
        open_positions=0,
        max_positions=5,
    )
    assert missing["size_usd"] is None


def test_direct_intelligent_and_consensus_modes() -> None:
    direct = copy_exit_decision(
        mode="direct",
        source_exited=True,
        source_partial=False,
        mt_momentum="up",
        liquidity_change=Decimal("0"),
        emergency=False,
        trailing_triggered=False,
    )
    assert direct["action"] == "full_exit"
    assert direct["mirror_source"] is True
    intelligent = copy_exit_decision(
        mode="intelligent",
        source_exited=True,
        source_partial=False,
        mt_momentum="up",
        liquidity_change=Decimal("0"),
        emergency=False,
        trailing_triggered=False,
    )
    assert intelligent["action"] == "hold"
    assert intelligent["continue_monitoring"] is True
    quality = intelligent_entry_quality(
        momentum_direction="up",
        opportunity_score=Decimal("0.70"),
        reliability=Decimal("0.66"),
        adversarial_high_risk=False,
    )
    assert quality["passed"] is True
    wallets = [uuid4() for _ in range(3)]
    cluster = uuid4()
    consensus = consensus_copy(
        token_id=uuid4(),
        qualified_buyers=[
            {"wallet_id": wallet_id, "address": f"w{index}", "realized_pnl_usd": "10"}
            for index, wallet_id in enumerate(wallets)
        ],
        relationships=[],
        cluster_members={cluster: set(wallets)},
        cluster_meta={cluster: {"cluster_type": "coordinated_trading", "confidence": "verified"}},
        timing_spread_seconds=12,
    )
    assert consensus["eligible"] is False
    assert consensus["false_consensus"] is True


def test_follower_attribution_uses_follower_prices() -> None:
    result = follower_attribution(
        source_entry=Decimal("1.00"),
        source_exit=Decimal("1.40"),
        follower_entry=Decimal("1.10"),
        follower_exit=Decimal("1.30"),
        fees_usd=Decimal("0.20"),
        failed_cost_usd=None,
        entry_delay_seconds=8,
        exit_delay_seconds=5,
    )
    assert result["uses_source_returns_as_follower_pnl"] is False
    assert result["follower_return"] != result["source_return"]


def test_fee_aware_realized_metrics_stay_separate_from_unrealized() -> None:
    state = LedgerState()
    open_lot(
        state,
        mint="mint",
        quantity=Decimal("10"),
        cost_usd=Decimal("100"),
        opened_at=datetime(2026, 12, 1, tzinfo=UTC),
        tx_hash="buy",
    )
    close_lots(
        state,
        mint="mint",
        quantity=Decimal("10"),
        proceeds_usd=Decimal("130"),
        closed_at=datetime(2026, 12, 1, 1, tzinfo=UTC),
        tx_hash="sell",
    )
    state.fees_usd = Decimal("2")
    metrics = compute_metrics(state, unrealized_pnl_usd=Decimal("50"))
    assert metrics["realized_pnl_usd"] == Decimal("28")
    assert metrics["unrealized_pnl_usd"] == Decimal("50")
    assert metrics["includes_unrealized_only"] is False
