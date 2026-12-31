"""Portfolio exposure, capital, drawdown, and daily-loss measurement."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import select

from mtip.core.time import utcnow
from mtip.db.models.research import PaperTrade
from mtip.db.models.trading import Order, PortfolioBalance, Position, TransactionReceipt
from mtip.rme.persist import RmeStore
from mtip.rme.reservations import active_reservations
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
    reservations = await active_reservations(
        store.session, mode=mode if mode in {"paper", "live"} else None
    )
    exposure = Decimal("0")
    prices_missing = 0
    chain_exposure: dict[str, Decimal] = {}
    reserved_slots = 0
    token_ids = [position.token_id for position in positions]
    tokens = await store.load_tokens(token_ids)
    prices = await store.latest_prices(token_ids)
    chain_ids = [reservation.chain_id for reservation in reservations if reservation.chain_id]
    chain_ids.extend(token.chain_id for token in tokens.values())
    chains = await store.load_chains(list(dict.fromkeys(chain_ids)))
    for reservation in reservations:
        exposure += Decimal(reservation.notional_usd)
        reserved_slots += 1
        if reservation.chain_id is not None:
            chain = chains.get(reservation.chain_id)
            slug = chain.slug if chain is not None else "unknown"
            chain_exposure[slug] = chain_exposure.get(slug, Decimal("0")) + Decimal(
                reservation.notional_usd
            )
    for position in positions:
        price = prices.get(position.token_id)
        token = tokens.get(position.token_id)
        chain_slug = "unknown"
        if token is not None:
            chain = chains.get(token.chain_id)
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
        mode=mode,
        exposure=exposure,
    )
    exposure_available = prices_missing == 0
    return ExposureSnapshot(
        mode=mode,
        capital_usd=capital,
        capital_source=capital_source,
        exposure_usd=exposure,
        exposure_available=exposure_available or (len(positions) == 0 and reserved_slots == 0),
        open_positions=len(positions) + reserved_slots,
        daily_loss_pct=daily_loss_pct,
        daily_loss_source=daily_source,
        drawdown_pct=drawdown_pct,
        drawdown_source=drawdown_source,
        chain_exposure_usd={key: str(value) for key, value in chain_exposure.items()},
        prices_missing=prices_missing,
    )


async def _capital(store: RmeStore, *, mode: str, limits: RiskLimits) -> tuple[Decimal | None, str]:
    if mode == "paper":
        from mtip.db.models.capital import PortfolioAccountingSnapshot

        snapshot = await store.session.scalar(
            select(PortfolioAccountingSnapshot)
            .order_by(PortfolioAccountingSnapshot.observed_at.desc())
            .limit(1)
        )
        if (
            snapshot is not None
            and snapshot.compounded_capital_usd is not None
            and limits.paper_capital_usd is not None
            and snapshot.starting_capital_usd == limits.paper_capital_usd
        ):
            return Decimal(snapshot.compounded_capital_usd), "phase9_compounded_paper_capital"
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
    if capital is None or capital <= 0:
        if mode == "live":
            return None, "realized_pnl_unavailable"
        closed = await store.closed_positions_today()
        today_trades = await store.paper_trades_today()
        if not closed and not today_trades:
            return Decimal("0"), "empty_ledger"
        return None, "capital_unavailable"
    if mode == "live":
        realized, source = await _realized_live_today(store)
        if realized is None:
            return None, source
        if realized >= 0:
            return Decimal("0"), source
        loss_pct = (abs(realized) / capital).quantize(Decimal("0.00000001"))
        return loss_pct, source
    closed = await store.closed_positions_today()
    trades = await store.filled_paper_trades()
    today_trades = await store.paper_trades_today()
    if not closed and not today_trades:
        return Decimal("0"), "empty_ledger"
    realized = _realized_from_paper_trades(trades)
    if realized is None:
        return None, "realized_pnl_unavailable"
    if realized >= 0:
        return Decimal("0"), "realized_paper_trades"
    loss_pct = (abs(realized) / capital).quantize(Decimal("0.00000001"))
    return loss_pct, "realized_paper_trades"


def _lifetime_realized_from_paper_trades(trades: list[PaperTrade]) -> Decimal | None:
    daily_or_none = _paper_lots_realized(trades, today_only=False)
    return daily_or_none


def _realized_from_paper_trades(trades: list[PaperTrade]) -> Decimal | None:
    return _paper_lots_realized(trades, today_only=True)


def _paper_lots_realized(trades: list[PaperTrade], *, today_only: bool) -> Decimal | None:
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
    selected = lots
    if today_only:
        start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        selected = [lot for lot in lots if lot.closed_at >= start]
    if not selected:
        return Decimal("0")
    return sum((lot.pnl_usd for lot in selected), Decimal("0"))


async def _realized_live_today(store: RmeStore) -> tuple[Decimal | None, str]:
    orders = await store.live_filled_orders()
    if not orders:
        stale = await store.live_reconciliation_stale()
        if stale:
            return None, "realized_pnl_unavailable"
        return Decimal("0"), "empty_live_ledger"
    fills: list[dict[str, Any]] = []
    for order in orders:
        receipt = await store.receipt_for_order(order.id)
        if receipt is not None and receipt.confirmation_status in {"failed", "dropped"}:
            continue
        if order.status == "partial" and (
            order.filled_qty is None or Decimal(order.filled_qty) <= 0
        ):
            return None, "realized_pnl_unavailable"
        price = _order_fill_price(order)
        fees = _order_fees_usd(order, receipt)
        executed_at = order.confirmed_at or order.submitted_at
        quantity = Decimal(order.filled_qty or 0)
        if price is None or fees is None or executed_at is None or quantity <= 0:
            return None, "realized_pnl_unavailable"
        fills.append(
            {
                "id": order.id,
                "token_id": order.token_id,
                "side": order.side,
                "quantity": quantity,
                "price_usd": price,
                "fees_usd": fees,
                "executed_at": executed_at,
            }
        )
    lots, skipped = match_fifo(fills)
    if skipped:
        return None, "realized_pnl_unavailable"
    start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    closed_today = [lot for lot in lots if lot.closed_at >= start]
    if not closed_today:
        return Decimal("0"), "realized_live_fills"
    return sum((lot.pnl_usd for lot in closed_today), Decimal("0")), "realized_live_fills"


async def _realized_live_lifetime(store: RmeStore) -> tuple[Decimal | None, str]:
    today, source = await _realized_live_today(store)
    if today is None:
        return None, source
    orders = await store.live_filled_orders()
    if not orders:
        return Decimal("0"), source
    fills: list[dict[str, Any]] = []
    for order in orders:
        receipt = await store.receipt_for_order(order.id)
        if receipt is not None and receipt.confirmation_status in {"failed", "dropped"}:
            continue
        price = _order_fill_price(order)
        fees = _order_fees_usd(order, receipt)
        executed_at = order.confirmed_at or order.submitted_at
        quantity = Decimal(order.filled_qty or 0)
        if price is None or fees is None or executed_at is None or quantity <= 0:
            return None, "realized_pnl_unavailable"
        fills.append(
            {
                "id": order.id,
                "token_id": order.token_id,
                "side": order.side,
                "quantity": quantity,
                "price_usd": price,
                "fees_usd": fees,
                "executed_at": executed_at,
            }
        )
    lots, skipped = match_fifo(fills)
    if skipped:
        return None, "realized_pnl_unavailable"
    if not lots:
        return Decimal("0"), "realized_live_fills"
    return sum((lot.pnl_usd for lot in lots), Decimal("0")), "realized_live_fills"


def _order_fill_price(order: Order) -> Decimal | None:
    route = order.route or {}
    for key in ("fill_price_usd", "price_usd", "avg_fill_price_usd"):
        if route.get(key) is not None:
            try:
                price = Decimal(str(route[key]))
            except Exception:  # noqa: BLE001
                return None
            return price if price > 0 else None
    # Requested notional is not a verified fill price.
    return None


def _order_fees_usd(order: Order, receipt: TransactionReceipt | None) -> Decimal | None:
    route = order.route or {}
    if route.get("fees_usd") is not None:
        try:
            fee = Decimal(str(route["fees_usd"]))
        except Exception:  # noqa: BLE001
            return None
        return fee if fee >= 0 else None
    if receipt is not None and receipt.raw and receipt.raw.get("fees_usd") is not None:
        try:
            fee = Decimal(str(receipt.raw["fees_usd"]))
        except Exception:  # noqa: BLE001
            return None
        return fee if fee >= 0 else None
    return None


async def _drawdown(
    store: RmeStore,
    *,
    capital: Decimal | None,
    positions: list[Position],
    mode: str,
    exposure: Decimal,
) -> tuple[Decimal | None, str]:
    if capital is None or capital <= 0:
        if not positions:
            return Decimal("0"), "empty_ledger"
        return None, "capital_unavailable"
    unrealized = Decimal("0")
    for position in positions:
        price = await store.latest_price(position.token_id)
        if price is None or position.avg_entry_price_usd is None:
            return None, "mark_or_entry_unavailable"
        unrealized += (price - Decimal(position.avg_entry_price_usd)) * Decimal(position.quantity)
    realized = Decimal("0")
    if mode == "paper":
        paper = _lifetime_realized_from_paper_trades(await store.filled_paper_trades())
        if paper is None:
            return None, "realized_pnl_unavailable"
        realized = paper
    elif mode == "live":
        live, _source = await _realized_live_lifetime(store)
        if live is None and positions:
            return None, "realized_pnl_unavailable"
        realized = live or Decimal("0")
    source = "ledger"
    if mode == "paper":
        from mtip.db.models.research import PaperAccount

        account = await store.session.scalar(
            select(PaperAccount).where(PaperAccount.profile == "default")
        )
        if account is not None and account.equity_usd is not None:
            # Paper account equity already includes cash, deposits, and realized PnL.
            equity = Decimal(account.equity_usd).quantize(Decimal("0.00000001"))
            source = "paper_account"
        else:
            equity = (capital + realized + unrealized).quantize(Decimal("0.00000001"))
    else:
        equity = (capital + realized + unrealized).quantize(Decimal("0.00000001"))
    snapshot = await store.record_equity_snapshot(
        mode=mode if mode in {"paper", "live"} else "paper",
        equity_usd=equity,
        realized_pnl_usd=realized,
        unrealized_pnl_usd=unrealized,
        source=source,
    )
    peak = Decimal(snapshot.high_water_mark_usd)
    if peak <= 0:
        return Decimal("0"), "equity_high_water_mark"
    drawdown = ((peak - equity) / peak).quantize(Decimal("0.00000001"))
    if drawdown < 0:
        drawdown = Decimal("0")
    del exposure
    return drawdown, "equity_high_water_mark"
