"""Deterministic wallet classification. Unrealized gains never imply profit."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from mtip.htis.types import CLASSIFICATIONS


def _dec(value: object) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def classify_wallet(
    metrics: dict[str, Any],
    *,
    activity: dict[str, Any],
    completeness: dict[str, Any],
) -> list[dict[str, Any]]:
    labels: list[dict[str, Any]] = []
    realized = _dec(metrics.get("realized_pnl_usd"))
    win_rate = _dec(metrics.get("win_rate"))
    profit_factor = _dec(metrics.get("profit_factor"))
    drawdown = _dec(metrics.get("max_drawdown"))
    hold = _dec(metrics.get("median_hold_seconds"))
    consistency = _dec(metrics.get("consistency_score"))
    priced = int(metrics.get("priced_trade_count") or 0)
    trades = int(metrics.get("trade_count") or 0)
    unrealized_only = bool(metrics.get("includes_unrealized_only"))
    profitable = (
        bool(metrics.get("profitable"))
        and not unrealized_only
        and bool(completeness.get("complete"))
    )

    def add(name: str, matched: bool, reason: str, evidence: dict[str, Any]) -> None:
        labels.append(
            {
                "classification": name,
                "matched": matched,
                "reason": reason,
                "evidence": evidence,
            }
        )

    add(
        "smart_money",
        profitable
        and priced >= 5
        and win_rate is not None
        and win_rate >= Decimal("0.55")
        and (profit_factor is None or profit_factor >= Decimal("1.3")),
        "Requires realized profit, sample size, and win rate. Unrealized gains are ignored.",
        {"priced_trade_count": priced, "realized_pnl_usd": str(realized) if realized else None},
    )
    add(
        "consistently_profitable",
        profitable
        and priced >= 8
        and win_rate is not None
        and win_rate >= Decimal("0.50")
        and consistency is not None
        and consistency >= Decimal("0.60"),
        "Requires realized profit across multiple weeks.",
        {"consistency_score": str(consistency) if consistency is not None else None},
    )
    early_entries = int(activity.get("early_entries") or 0)
    add(
        "early_buyer",
        early_entries >= 2,
        "Matched when reconstructed entries occur shortly after observed launches.",
        {"early_entries": early_entries},
    )
    momentum_entries = int(activity.get("momentum_entries") or 0)
    add(
        "momentum_trader",
        momentum_entries >= 2,
        "Matched when entries coincide with verified volume acceleration.",
        {"momentum_entries": momentum_entries},
    )
    add(
        "swing_trader",
        trades >= 3 and hold is not None and Decimal("14400") <= hold <= Decimal("1209600"),
        "Median reconstructed hold is between 4 hours and 14 days.",
        {"median_hold_seconds": str(hold) if hold is not None else None},
    )
    trades_per_day = _dec(activity.get("trades_per_day"))
    add(
        "high_frequency_trader",
        trades >= 10
        and (
            (trades_per_day is not None and trades_per_day >= Decimal("20"))
            or (hold is not None and hold <= Decimal("900") and trades >= 10)
        ),
        "High reconstructed trade frequency or very short holds.",
        {"trades_per_day": str(trades_per_day) if trades_per_day is not None else None},
    )
    add(
        "insider_associated",
        bool(activity.get("is_deployer")) or int(activity.get("deployer_token_buys") or 0) >= 1,
        "Wallet deployed a tracked token or bought a token it deployed.",
        {
            "is_deployer": bool(activity.get("is_deployer")),
            "deployer_token_buys": int(activity.get("deployer_token_buys") or 0),
        },
    )
    sniper_entries = int(activity.get("sniper_entries") or 0)
    add(
        "sniper",
        sniper_entries >= 1,
        "Buy observed in the first slots or seconds after a tracked launch.",
        {"sniper_entries": sniper_entries},
    )
    buys = int(activity.get("buy_count") or 0)
    sells = int(activity.get("sell_count") or 0)
    add(
        "market_maker",
        buys >= 8 and sells >= 8 and abs(buys - sells) <= max(2, (buys + sells) // 5),
        "Balanced reconstructed buy and sell flow at elevated frequency.",
        {"buy_count": buys, "sell_count": sells},
    )
    coordinated = int(activity.get("coordinated_matches") or 0)
    add(
        "suspected_coordinated",
        coordinated >= 2,
        "Repeated same-token entries near other reconstructed wallets. Suspected, not identity.",
        {"coordinated_matches": coordinated},
    )
    failed = int(metrics.get("failed_transactions") or 0)
    incomplete = not bool(completeness.get("complete"))
    illiquid = int(activity.get("illiquid_trades") or 0)
    add(
        "high_risk",
        (drawdown is not None and drawdown >= Decimal("0.50"))
        or failed >= 3
        or illiquid >= 2
        or (incomplete and trades > 0),
        "Elevated drawdown, failed transactions, illiquid tokens, or incomplete history.",
        {
            "max_drawdown": str(drawdown) if drawdown is not None else None,
            "failed_transactions": failed,
            "history_complete": bool(completeness.get("complete")),
        },
    )
    present = {row["classification"] for row in labels}
    missing = [name for name in CLASSIFICATIONS if name not in present]
    if missing:
        raise RuntimeError(f"classification coverage missing: {missing}")
    return labels


def matched_classifications(rows: list[dict[str, Any]]) -> list[str]:
    return [row["classification"] for row in rows if row.get("matched") is True]


def is_profitable_label_allowed(
    metrics: dict[str, Any],
    completeness: dict[str, Any] | None = None,
) -> bool:
    """A wallet is never profitable from unrealized gains or incomplete history."""
    if metrics.get("includes_unrealized_only"):
        return False
    if completeness is not None and not bool(completeness.get("complete")):
        return False
    realized = _dec(metrics.get("realized_pnl_usd"))
    priced = int(metrics.get("priced_trade_count") or 0)
    return bool(priced) and realized is not None and realized > 0
