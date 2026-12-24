"""Portfolio exposure, capital, drawdown, and daily-loss measurement."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from mtip.core.time import utcnow
from mtip.db.models.research import PaperTrade
from mtip.db.models.trading import PortfolioBalance, Position
from mtip.rme.persist import RmeStore
from mtip.rme.types import RiskLimits
from mtip.tae.metrics import match_fifo


@dataclass(frozen=True, slots=True)
class ExposureSnapshot:
    mode: str
    capital_usd: Decimal | None
    capital_source: str
    exposure_usd: Decimal
    exposure_available: bool
    open_positions: int
    daily_loss_pct: Decimal | None
    daily_loss_source: str
    drawdown_pct: Decimal | None
    drawdown_source: str
    chain_exposure_usd: dict[str, str]
    prices_missing: int

    def as_dict(self) -> dict[str, object]:
        return {
            "mode": self.mode,
            "capital_usd": str(self.capital_usd) if self.capital_usd is not None else None,
            "capital_source": self.capital_source,
            "capital_available": self.capital_usd is not None,
            "exposure_usd": str(self.exposure_usd) if self.exposure_available else None,
            "exposure_available": self.exposure_available,
            "open_positions": self.open_positions,
            "daily_loss_pct": (
                str(self.daily_loss_pct) if self.daily_loss_pct is not None else None
            ),
            "daily_loss_source": self.daily_loss_source,
            "drawdown_pct": str(self.drawdown_pct) if self.drawdown_pct is not None else None,
            "drawdown_source": self.drawdown_source,
            "chain_exposure_usd": self.chain_exposure_usd,
            "prices_missing": self.prices_missing,
            "pnl_available": False,
        }


async def measure_exposure(
    store: RmeStore,
    *,
    mode: str,
    limits: RiskLimits,
) -> ExposureSnapshot:
    positions = await store.open_positions(mode if mode in {"paper", "live"} else None)
    exposure = Decimal("0")
    prices_missing = 0
    chain_exposure: dict[str, Decimal] = {}
    for position in positions:
        price = await store.latest_price(position.token_id)
        token = await store.load_token(position.token_id)
        chain_slug = "unknown"
        if token is not None:
            chain = await store.load_chain(token.chain_id)
            if chain is not None:
                chain_slug = chain.slug
        if price is None:
            prices_missing += 1
            continue
        notional = (Decimal(position.quantity) * price).quantize(Decimal("0.00000001"))
        exposure += notional
        chain_exposure[chain_slug] = chain_exposure.get(chain_slug, Decimal("0")) + notional

    capital, capital_source = await _capital(store, mode=mode, limits=limits)
    daily_loss_pct, daily_source = await _daily_loss(store, capital=capital, mode=mode)
    drawdown_pct, drawdown_source = await _drawdown(
        store,
        capital=capital,
        positions=positions,
    )
    exposure_available = prices_missing == 0
    return ExposureSnapshot(
        mode=mode,
        capital_usd=capital,
        capital_source=capital_source,
        exposure_usd=exposure,
        exposure_available=exposure_available or len(positions) == 0,
        open_positions=len(positions),
        daily_loss_pct=daily_loss_pct,
        daily_loss_source=daily_source,
        drawdown_pct=drawdown_pct,
        drawdown_source=drawdown_source,
        chain_exposure_usd={key: str(value) for key, value in chain_exposure.items()},
        prices_missing=prices_missing,
    )


async def _capital(store: RmeStore, *, mode: str, limits: RiskLimits) -> tuple[Decimal | None, str]:
    if mode == "paper":
        if limits.paper_capital_usd is not None and limits.paper_capital_usd > 0:
            return limits.paper_capital_usd, "owner_configured_paper_capital"
        return None, "paper_capital_unconfigured"
    balances = await store.latest_balances("live")
    usd = await _usd_from_balances(store, balances)
    if usd is not None:
        return usd, "ledger"
    if limits.live_capital_usd is not None and limits.live_capital_usd > 0:
        return limits.live_capital_usd, "owner_configured_live_capital"
    return None, "live_capital_unconfigured"


_STABLES = {"USD", "USDC", "USDT"}
_NATIVE_ALIASES = {
    "SOL": ("SOL", "WSOL"),
    "WSOL": ("SOL", "WSOL"),
    "ETH": ("ETH", "WETH"),
    "WETH": ("ETH", "WETH"),
    "BNB": ("BNB", "WBNB"),
    "WBNB": ("BNB", "WBNB"),
    "POL": ("POL", "MATIC", "WPOL", "WMATIC"),
    "MATIC": ("POL", "MATIC", "WPOL", "WMATIC"),
    "AVAX": ("AVAX", "WAVAX"),
    "WAVAX": ("AVAX", "WAVAX"),
}


async def _usd_from_balances(store: RmeStore, balances: list[PortfolioBalance]) -> Decimal | None:
    total = Decimal("0")
    found = False
    for row in balances:
        amount = Decimal(row.balance)
        if amount == 0:
            continue
        symbol = row.asset_symbol.upper()
        if symbol in _STABLES:
            total += amount
            found = True
            continue
        price = None
        if row.token_id is not None:
            price = await store.latest_price(row.token_id)
        if price is None and row.chain_id is not None:
            aliases = _NATIVE_ALIASES.get(symbol, (symbol,))
            price = await store.latest_price_for_symbol(row.chain_id, aliases)
        if price is None:
            return None
        total += amount * price
        found = True
    if not found:
        return None
    return total


async def _daily_loss(
    store: RmeStore, *, capital: Decimal | None, mode: str
) -> tuple[Decimal | None, str]:
    closed = await store.closed_positions_today()
    trades = await store.filled_paper_trades() if mode == "paper" else []
    today_trades = await store.paper_trades_today() if mode == "paper" else []
    if not closed and not today_trades:
        return Decimal("0"), "empty_ledger"
    if capital is None or capital <= 0:
        return None, "capital_unavailable"
    realized = _realized_from_paper_trades(trades) if mode == "paper" else None
    if realized is None:
        return None, "realized_pnl_unavailable"
    if realized >= 0:
        return Decimal("0"), "realized_paper_trades"
    loss_pct = (abs(realized) / capital).quantize(Decimal("0.00000001"))
    return loss_pct, "realized_paper_trades"


def _realized_from_paper_trades(trades: list[PaperTrade]) -> Decimal | None:
    if not trades:
        return Decimal("0")
    fills: list[dict[str, Any]] = []
    for trade in trades:
        if trade.simulated_fill_price_usd is None or trade.fees_usd is None:
            return None
        fills.append(
            {
                "id": trade.id,
                "token_id": trade.token_id,
                "side": trade.side,
                "quantity": trade.quantity,
                "price_usd": trade.simulated_fill_price_usd,
                "fees_usd": trade.fees_usd,
                "executed_at": trade.executed_at,
                "strategy_id": trade.strategy_id,
            }
        )
    lots, skipped = match_fifo(fills)
    if skipped:
        return None
    start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    closed_today = [lot for lot in lots if lot.closed_at >= start]
    if not closed_today:
        return Decimal("0")
    return sum((lot.pnl_usd for lot in closed_today), Decimal("0"))


async def _drawdown(
    store: RmeStore,
    *,
    capital: Decimal | None,
    positions: list[Position],
) -> tuple[Decimal | None, str]:
    if not positions:
        return Decimal("0"), "empty_ledger"
    if capital is None or capital <= 0:
        return None, "capital_unavailable"
    marked_loss = Decimal("0")
    for position in positions:
        price = await store.latest_price(position.token_id)
        if price is None or position.avg_entry_price_usd is None:
            return None, "mark_or_entry_unavailable"
        entry = Decimal(position.avg_entry_price_usd)
        qty = Decimal(position.quantity)
        change = (price - entry) * qty
        if change < 0:
            marked_loss += abs(change)
    drawdown = (marked_loss / capital).quantize(Decimal("0.00000001"))
    return drawdown, "marked_open_positions"
