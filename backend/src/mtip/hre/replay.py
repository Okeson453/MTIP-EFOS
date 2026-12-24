"""Chronological replay of persisted launches, prices, liquidity, and wallet activity."""

from __future__ import annotations

from typing import Any

from mtip.core.time import utcnow
from mtip.db.models.research import ReplayRun
from mtip.hre.coverage import measure_coverage
from mtip.hre.persist import HreStore
from mtip.hre.types import RESULT_SIMULATED


async def run_replay(store: HreStore, *, token_limit: int) -> ReplayRun:
    coverage = await measure_coverage(store.session)
    run = ReplayRun(
        status="running",
        started_at=utcnow(),
        coverage=coverage,
        summary={},
        result_label=RESULT_SIMULATED,
    )
    await store.save_replay(run)
    if not coverage["sufficient"]:
        run.status = "insufficient_coverage"
        run.finished_at = utcnow()
        run.summary = {
            "events": 0,
            "token_discoveries": 0,
            "wallet_events": 0,
            "price_points": 0,
            "liquidity_points": 0,
            "reason": "; ".join(coverage["reasons"]) or "historical coverage is insufficient",
            "result_label": RESULT_SIMULATED,
            "synthetic_candles": False,
        }
        await store.session.flush()
        return run

    tokens = await store.tokens_for_replay(limit=token_limit)
    launches = await store.launches_in_window()
    transactions = await store.transactions_chronological()
    events: list[dict[str, Any]] = []
    price_points = 0
    liquidity_points = 0
    for launch in launches:
        stamp = launch.launched_at or launch.created_at
        events.append(
            {
                "kind": "token_discovery",
                "at": stamp.isoformat() if stamp is not None else None,
                "token_id": str(launch.token_id),
                "launchpad": launch.launchpad,
            }
        )
    for token in tokens:
        bars = await store.load_token_bars(token.id)
        for bar in bars:
            if bar.get("price_usd") is not None:
                price_points += 1
            if bar.get("liquidity_usd") is not None:
                liquidity_points += 1
            events.append(
                {
                    "kind": "market_observation",
                    "at": bar["observed_at"],
                    "token_id": str(token.id),
                    "price_usd": bar.get("price_usd"),
                    "liquidity_usd": bar.get("liquidity_usd"),
                    "source": bar.get("source"),
                }
            )
    wallet_events = 0
    for tx in transactions:
        wallet_events += 1
        events.append(
            {
                "kind": "wallet_activity",
                "at": tx.block_time.isoformat(),
                "tx_hash": tx.tx_hash,
                "status": tx.status,
                "from_wallet_id": str(tx.from_wallet_id) if tx.from_wallet_id else None,
            }
        )
    events.sort(key=lambda item: item.get("at") or "")
    run.status = "succeeded"
    run.finished_at = utcnow()
    run.summary = {
        "events": len(events),
        "token_discoveries": len(launches),
        "wallet_events": wallet_events,
        "price_points": price_points,
        "liquidity_points": liquidity_points,
        "tokens_replayed": len(tokens),
        "first_event_at": events[0]["at"] if events else None,
        "last_event_at": events[-1]["at"] if events else None,
        "chronological": True,
        "result_label": RESULT_SIMULATED,
        "synthetic_candles": False,
        "note": (
            "Replay uses persisted launches, token performance, and transactions only. "
            "No synthetic candles were generated."
        ),
    }
    await store.session.flush()
    return run
