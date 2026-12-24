"""Shadow portfolio that follows qualified wallets without risking capital."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.research import ShadowTrade
from mtip.hre.fills import simulate_fill
from mtip.hre.persist import HreStore
from mtip.hre.series import priced_bars
from mtip.hre.signals import bar_time
from mtip.hre.types import DEFAULT_RESEARCH_CAPITAL_USD, RESULT_SHADOW


async def run_shadow_cycle(
    store: HreStore,
    settings: Settings,
    *,
    token_limit: int,
) -> dict[str, Any]:
    del token_limit
    qualified = await store.qualified_wallets()
    existing = await store.shadow_trades(limit=500)
    seen = {
        (str(row.wallet_id), str(row.token_id), row.side, row.observed_at.isoformat())
        for row in existing
    }
    if not qualified:
        detail = {
            "reason": (
                "No wallets currently qualify from complete realized reconstruction. "
                "Shadow PnL stays unavailable rather than invented."
            ),
            "result_label": RESULT_SHADOW,
            "live_realized_pnl": False,
        }
        await store.upsert_shadow(
            status="idle",
            qualified_wallets=0,
            cash_usd=None,
            equity_usd=None,
            simulated_pnl_usd=None,
            detail=detail,
        )
        return {
            "status": "idle",
            "qualified_wallets": 0,
            "simulated_pnl_usd": None,
            "pnl_available": False,
            "result_label": RESULT_SHADOW,
            "live_realized_pnl": False,
            "detail": detail,
        }

    size = (DEFAULT_RESEARCH_CAPITAL_USD * settings.max_position_pct).quantize(
        Decimal("0.00000001")
    )
    cash = DEFAULT_RESEARCH_CAPITAL_USD
    realized = Decimal("0")
    inventory: dict[str, tuple[Decimal, Decimal]] = {}
    filled = 0
    for item in qualified:
        wallet = item["wallet"]
        for link in await store.wallet_purchases(wallet.id):
            if link.first_observed_at is None:
                continue
            key = (str(wallet.id), str(link.token_id), "buy", link.first_observed_at.isoformat())
            bars = priced_bars(await store.load_token_bars(link.token_id))
            if key not in seen:
                buy = simulate_fill(
                    bars,
                    signal_at=link.first_observed_at,
                    side="buy",
                    size_usd=size,
                    max_slippage_bps=settings.max_slippage_bps,
                )
                store.session.add(
                    ShadowTrade(
                        wallet_id=wallet.id,
                        token_id=link.token_id,
                        side="buy",
                        status=buy["status"] if buy["status"] in {"filled", "failed"} else "failed",
                        quantity=buy["quantity"],
                        simulated_fill_price_usd=buy["fill_price_usd"],
                        fees_usd=buy["fees_usd"],
                        slippage_bps=buy["slippage_bps"],
                        observed_at=link.first_observed_at,
                        reason=buy["failure_reason"],
                        result_label=RESULT_SHADOW,
                    )
                )
                if buy["status"] == "filled":
                    cash -= (buy["quantity"] * buy["fill_price_usd"]) + buy["fees_usd"]
                    inventory[str(link.token_id)] = (buy["quantity"], buy["fill_price_usd"])
                    filled += 1
            exit_at = link.last_observed_at
            if exit_at is None and bars:
                exit_at = bar_time(bars[-1])
            if exit_at is None or str(link.token_id) not in inventory:
                continue
            sell_key = (str(wallet.id), str(link.token_id), "sell", exit_at.isoformat())
            if sell_key in seen:
                continue
            sell = simulate_fill(
                bars,
                signal_at=exit_at,
                side="sell",
                size_usd=size,
                max_slippage_bps=settings.max_slippage_bps,
            )
            store.session.add(
                ShadowTrade(
                    wallet_id=wallet.id,
                    token_id=link.token_id,
                    side="sell",
                    status=sell["status"] if sell["status"] in {"filled", "failed"} else "failed",
                    quantity=sell["quantity"],
                    simulated_fill_price_usd=sell["fill_price_usd"],
                    fees_usd=sell["fees_usd"],
                    slippage_bps=sell["slippage_bps"],
                    observed_at=exit_at,
                    reason=sell["failure_reason"],
                    result_label=RESULT_SHADOW,
                )
            )
            if sell["status"] == "filled":
                qty, entry = inventory.pop(str(link.token_id))
                proceeds = (qty * sell["fill_price_usd"]) - sell["fees_usd"]
                cost = qty * entry
                realized += proceeds - cost
                cash += proceeds
                filled += 1
    equity: Decimal | None = cash
    for token_id, (qty, _entry) in inventory.items():
        price = await store.latest_price(uuid.UUID(token_id))
        if price is None or equity is None:
            equity = None
            break
        equity = equity + (qty * price)
    detail = {
        "qualified_wallets": len(qualified),
        "filled": filled,
        "open_shadow_positions": len(inventory),
        "research_capital_usd": str(DEFAULT_RESEARCH_CAPITAL_USD),
        "result_label": RESULT_SHADOW,
        "live_realized_pnl": False,
        "as_of": utcnow().isoformat(),
        "note": "Shadow results follow qualified wallets without risking capital.",
    }
    await store.upsert_shadow(
        status="running",
        qualified_wallets=len(qualified),
        cash_usd=cash,
        equity_usd=equity,
        simulated_pnl_usd=realized,
        detail=detail,
    )
    await store.session.flush()
    return {
        "status": "running",
        "qualified_wallets": len(qualified),
        "simulated_pnl_usd": str(realized),
        "pnl_available": True,
        "result_label": RESULT_SHADOW,
        "live_realized_pnl": False,
        "detail": detail,
    }
