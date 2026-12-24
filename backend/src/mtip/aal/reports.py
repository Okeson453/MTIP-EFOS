"""Daily performance and weekly strategy reports from fail-closed TAE books."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from mtip.core.time import utcnow
from mtip.tae.engine import TaeEngine
from mtip.tae.types import BOOKS, TAE_NOTE


def daily_period(now: datetime | None = None) -> tuple[datetime, datetime]:
    current = now or utcnow()
    start = current.replace(hour=0, minute=0, second=0, microsecond=0)
    return start, start + timedelta(days=1)


def weekly_period(now: datetime | None = None) -> tuple[datetime, datetime]:
    current = now or utcnow()
    start = (current - timedelta(days=current.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return start, start + timedelta(days=7)


def _metric(payload: dict[str, Any], *path: str) -> dict[str, Any]:
    current: Any = payload
    for key in path:
        if not isinstance(current, dict):
            return {"available": False, "value": None, "reason": "unavailable"}
        current = current.get(key)
    if isinstance(current, dict) and "available" in current:
        return current
    return {"available": False, "value": None, "reason": "unavailable"}


def book_sample_state(book: dict[str, Any]) -> str:
    capital = str(book.get("capital_state") or "")
    if capital in {"unconfigured", "unavailable"}:
        return capital
    realized = _metric(book, "pnl", "realized")
    if realized.get("available") is True:
        return "sampled"
    reason = str(realized.get("reason") or "insufficient_sample")
    if reason in {"unconfigured", "unavailable", "insufficient_sample"}:
        return reason
    return "insufficient_sample"


async def build_daily_performance(engine: TaeEngine) -> dict[str, Any]:
    books: dict[str, Any] = {}
    states: list[str] = []
    for book in BOOKS:
        payload = await engine.compute_book(book)
        state = book_sample_state(payload)
        states.append(state)
        books[book] = {
            "book": book,
            "result_label": payload.get("result_label"),
            "capital_state": payload.get("capital_state"),
            "sample_state": state,
            "total_portfolio_value": payload.get("total_portfolio_value"),
            "available_capital": payload.get("available_capital"),
            "invested_capital": payload.get("invested_capital"),
            "pnl": payload.get("pnl"),
            "live_realized_pnl": payload.get("live_realized_pnl"),
            "note": payload.get("note") or TAE_NOTE,
        }
    sample_state = "sampled" if any(state == "sampled" for state in states) else states[0]
    if all(state in {"unconfigured", "unavailable"} for state in states):
        sample_state = "unconfigured" if "unconfigured" in states else "unavailable"
    elif sample_state != "sampled":
        sample_state = "insufficient_sample"
    return {
        "kind": "daily_performance",
        "books": books,
        "sample_state": sample_state,
        "live_pnl_available": bool(
            books["live"].get("pnl", {}).get("realized", {}).get("available")
        ),
        "note": TAE_NOTE,
    }


async def build_weekly_strategy(engine: TaeEngine) -> dict[str, Any]:
    rows = await engine.strategy_attribution()
    labeled: list[dict[str, Any]] = []
    sampled = 0
    for row in rows:
        sample_state = str(row.get("sample_state") or "insufficient_sample")
        if sample_state == "sampled":
            sampled += 1
        raw_performance = row.get("performance")
        performance = raw_performance if isinstance(raw_performance, dict) else {}
        win_rate = row.get("win_rate")
        if win_rate is None:
            win_rate = performance.get("win_rate")
        labeled.append(
            {
                "book": row.get("book"),
                "result_label": row.get("result_label"),
                "key": row.get("key"),
                "family": row.get("family"),
                "sample_state": sample_state,
                "realized_pnl": row.get("realized_pnl"),
                "win_rate": win_rate,
                "live_realized_pnl": row.get("live_realized_pnl"),
            }
        )
    sample_state = "sampled" if sampled else "insufficient_sample"
    if not labeled:
        sample_state = "insufficient_sample"
    return {
        "kind": "weekly_strategy",
        "strategies": labeled,
        "sample_state": sample_state,
        "sampled_rows": sampled,
        "note": (
            "Strategy rows stay insufficient_sample until closed trades exist. "
            "Paper, shadow, and simulated PnL are never live realized profit."
        ),
    }
