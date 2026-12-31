"""One TAE cycle: compute fail-closed books and persist snapshots."""

from __future__ import annotations

import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from mtip.cache.redis import RedisClient
from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.trading import Order, Position, TransactionReceipt
from mtip.hre.types import DEFAULT_RESEARCH_CAPITAL_USD
from mtip.ingestion.publisher import IngestionPublisher
from mtip.logging import get_logger
from mtip.mae.types import AGENTS
from mtip.rme.exposure import _NATIVE_ALIASES, _STABLES
from mtip.tae.metrics import (
    ClosedLot,
    available,
    costs_from_lots,
    match_fifo,
    performance_from_lots,
    period_starts,
    unavailable,
    window_pnl,
)
from mtip.tae.persist import TaeStore
from mtip.tae.types import BOOKS, RESULT_LABELS, TAE_NOTE

logger = get_logger(__name__)
HEARTBEAT_KEY = "mtip:tae:heartbeat"
_CASH_SYMBOLS = set(_STABLES) | set(_NATIVE_ALIASES)


class TaeEngine:
    def __init__(
        self,
        settings: Settings,
        session: AsyncSession,
        publisher: IngestionPublisher,
        redis: RedisClient,
    ) -> None:
        self.settings = settings
        self.session = session
        self.publisher = publisher
        self.redis = redis
        self.store = TaeStore(session)
        self._incomplete_books: set[str] = set()

    async def run_cycle(self) -> dict[str, Any]:
        as_of = utcnow()
        books = {book: await self.compute_book(book) for book in BOOKS}
        attribution = {
            "strategy": await self.strategy_attribution(),
            "wallet": await self.wallet_attribution(),
            "chain": await self.chain_attribution(),
            "agent": await self.agent_attribution(),
        }
        for book, payload in books.items():
            await self.store.save_snapshot(book=book, as_of=as_of, payload=payload)
            await self.store.upsert_rollup(
                book=book,
                as_of=as_of,
                sample_state=str(payload["performance"]["sample_state"]),
                payload=payload,
            )
        for dimension, rows in attribution.items():
            for row in rows:
                await self.store.upsert_attribution(
                    book=str(row["book"]),
                    dimension=dimension,
                    key=str(row["key"]),
                    as_of=as_of,
                    sample_state=str(row["sample_state"]),
                    payload=row,
                )
        await self.session.commit()
        await self.redis.set(
            HEARTBEAT_KEY, "ok", ttl_seconds=self.settings.tae_heartbeat_ttl_seconds
        )
        summary = {
            "phase": 11,
            "as_of": as_of.isoformat(),
            "books": {book: payload["capital_state"] for book, payload in books.items()},
            "live_pnl_available": books["live"]["pnl"]["realized"]["available"],
            "note": TAE_NOTE,
        }
        await self.publisher.publish(
            "tae.snapshot.updated",
            summary,
            idempotency_key=f"tae.snapshot.updated:{as_of.strftime('%Y%m%d%H%M')}",
            correlation_id=uuid.uuid4(),
        )
        logger.info("tae_cycle_complete", **summary)
        return {"books": books, "attribution": attribution, "summary": summary}

    async def compute_book(self, book: str) -> dict[str, Any]:
        if book == "live":
            return await self._live_book()
        if book == "paper":
            return await self._paper_book()
        if book == "shadow":
            return await self._shadow_book()
        return await self._simulated_book()

    async def strategy_attribution(self) -> list[dict[str, Any]]:
        strategies = await self.store.strategies()
        rows: list[dict[str, Any]] = []
        for book in ("live", "paper"):
            lots = await self._lots_for(book)
            for strategy in strategies:
                selected = [lot for lot in lots if lot.strategy_id == strategy.id]
                rows.append(self._strategy_row(book, strategy.name, strategy.family, selected))
            families = sorted({strategy.family for strategy in strategies})
            family_ids = {
                family: {strategy.id for strategy in strategies if strategy.family == family}
                for family in families
            }
            for family in families:
                selected = [lot for lot in lots if lot.strategy_id in family_ids[family]]
                rows.append(self._strategy_row(book, f"family:{family}", family, selected))
        paper_rows = [
            row
            for row in rows
            if row["book"] == "paper"
            and not str(row["key"]).startswith("family:")
            and row["realized_pnl"]["available"]
            and row["sample_state"] == "sampled"
        ]
        if len(paper_rows) >= 2:
            ranked = sorted(
                paper_rows,
                key=lambda item: Decimal(str(item["realized_pnl"]["value"])),
            )
            worst = ranked[0]["key"]
            for row in rows:
                if row["book"] == "paper" and row["key"] == worst:
                    row["underperforming"] = True
        return rows

    async def wallet_attribution(self) -> list[dict[str, Any]]:
        trades = await self.store.shadow_trades()
        wallet_ids = [row.wallet_id for row in trades if row.wallet_id is not None]
        wallets = await self.store.wallets_by_id(wallet_ids)
        lots = await self._shadow_lots()
        if not wallet_ids:
            return [
                {
                    "book": "shadow",
                    "key": "htis_qualified_cohort",
                    "result_label": "shadow",
                    "live_realized_pnl": False,
                    "realized_pnl": unavailable(
                        "insufficient_sample",
                        reason="no qualified wallets for shadow following",
                    ),
                    "sample_state": "insufficient_sample",
                    "note": TAE_NOTE,
                }
            ]
        rows = [
            {
                "book": "shadow",
                "key": "htis_qualified_cohort",
                "result_label": "shadow",
                "live_realized_pnl": False,
                "realized_pnl": window_pnl(lots, since=None),
                "performance": performance_from_lots(lots, capital=None, book="shadow"),
                "sample_state": performance_from_lots(lots, capital=None, book="shadow")[
                    "sample_state"
                ],
                "note": TAE_NOTE,
            }
        ]
        for wallet_id in sorted({item for item in wallet_ids if item is not None}, key=str):
            selected = [lot for lot in lots if lot.wallet_id == wallet_id]
            wallet = wallets.get(wallet_id)
            perf = performance_from_lots(selected, capital=None, book="shadow")
            rows.append(
                {
                    "book": "shadow",
                    "key": wallet.address if wallet is not None else str(wallet_id),
                    "wallet_id": str(wallet_id),
                    "result_label": "shadow",
                    "live_realized_pnl": False,
                    "realized_pnl": window_pnl(selected, since=None),
                    "performance": perf,
                    "sample_state": perf["sample_state"],
                    "note": TAE_NOTE,
                }
            )
        return rows

    async def chain_attribution(self) -> list[dict[str, Any]]:
        chains = await self.store.chains()
        rows: list[dict[str, Any]] = []
        for book in BOOKS:
            lots = await self._lots_for(book)
            for chain in chains:
                selected = [lot for lot in lots if lot.chain_id == chain.id]
                perf = performance_from_lots(selected, capital=None, book=book)
                rows.append(
                    {
                        "book": book,
                        "key": chain.slug,
                        "family": chain.family,
                        "production_priority": chain.is_production_priority,
                        "result_label": RESULT_LABELS[book],
                        "live_realized_pnl": False,
                        "realized_pnl": window_pnl(selected, since=None),
                        "closed_trades": len(selected),
                        "sample_state": perf["sample_state"],
                        "note": TAE_NOTE,
                    }
                )
        return rows

    async def agent_attribution(self) -> list[dict[str, Any]]:
        execution_stats = await self.store.agent_execution_stats()
        decision_counts = await self.store.agent_decision_counts()
        linked_counts = await self.store.agent_linked_proposal_counts()
        proposal_counts = await self.store.proposal_status_counts()
        executed = int(proposal_counts.get("executed") or 0)
        rejected = int(proposal_counts.get("rejected") or 0)
        rows = []
        for agent in AGENTS:
            stats = execution_stats.get(agent) or {}
            executions = int(stats.get("executions") or 0)
            fallback = int(stats.get("fallback") or 0)
            grok = int(stats.get("grok") or 0)
            cost_rows = int(stats.get("cost_rows") or 0)
            analyzed = int(stats.get("analyzed") or 0)
            accuracy = unavailable(
                "insufficient_sample",
                reason="agent accuracy needs decisions linked to downstream outcomes",
            )
            if agent == "executor" and (executed or rejected):
                denom = executed + rejected
                accuracy = available(
                    (Decimal(executed) / Decimal(denom)).quantize(Decimal("0.000001"))
                )
            cost_efficiency = unavailable(
                "unavailable",
                reason="Grok cost telemetry is unavailable",
            )
            if cost_rows and analyzed > 0:
                cost_efficiency = available(
                    (Decimal(stats.get("cost_sum") or 0) / Decimal(analyzed)).quantize(
                        Decimal("0.00000001")
                    )
                )
            rows.append(
                {
                    "book": "live",
                    "key": agent,
                    "result_label": "live",
                    "live_realized_pnl": False,
                    "decisions": int(decision_counts.get(agent) or 0),
                    "executions": executions,
                    "linked_proposals": int(linked_counts.get(agent) or 0),
                    "fallback_executions": fallback,
                    "grok_executions": grok,
                    "accuracy": accuracy,
                    "cost_efficiency_usd_per_token": cost_efficiency,
                    "sample_state": ("sampled" if accuracy["available"] else "insufficient_sample"),
                    "note": TAE_NOTE,
                }
            )
        return rows

    async def _live_book(self) -> dict[str, Any]:
        total, available_cash, capital_state, capital_reason = await self._live_ledger()
        positions = [
            row for row in await self.store.positions("live") if row.status in {"open", "closing"}
        ]
        invested, invested_state, unrealized, unrealized_state, marked = await self._mark_positions(
            positions
        )
        if capital_state != "available" and not positions:
            invested, invested_state = None, capital_state
            unrealized, unrealized_state = None, capital_state
        lots = await self._live_lots()
        return self._assemble_book(
            book="live",
            total=total,
            available_cash=available_cash,
            capital_state=capital_state,
            capital_reason=capital_reason,
            drawdown_capital=total,
            invested=invested,
            invested_state=invested_state,
            unrealized=unrealized,
            unrealized_state=unrealized_state,
            marked_value=marked,
            lots=lots,
            empty_reason=(
                "Live capital or confirmed live fills are absent. "
                "Live PnL stays unavailable and is never inferred from paper, shadow, "
                "or simulated books."
            ),
        )

    async def _paper_book(self) -> dict[str, Any]:
        account = await self.store.paper_account()
        cash: Decimal | None = None
        capital_state = "unconfigured"
        capital_reason: str | None = "paper capital is unconfigured"
        configured = False
        if (
            account is not None
            and account.cash_usd is not None
            and account.capital_source == "owner_configured_paper_capital"
        ):
            cash = Decimal(account.cash_usd)
            configured = True
        elif self.settings.paper_capital_usd is not None:
            cash = (
                Decimal(account.cash_usd)
                if account is not None and account.cash_usd is not None
                else Decimal(self.settings.paper_capital_usd)
            )
            configured = True
        if configured:
            capital_state = "available"
            capital_reason = None
        positions = [
            row for row in await self.store.positions("paper") if row.status in {"open", "closing"}
        ]
        invested, invested_state, unrealized, unrealized_state, marked = await self._mark_positions(
            positions
        )
        if capital_state != "available" and not positions:
            invested, invested_state = None, capital_state
            unrealized, unrealized_state = None, capital_state
        total = None
        if cash is not None and marked is not None:
            total = cash + marked
        elif account is not None and account.equity_usd is not None and configured:
            total = Decimal(account.equity_usd)
        lots = await self._paper_lots()
        drawdown_capital = (
            Decimal(self.settings.paper_capital_usd)
            if self.settings.paper_capital_usd is not None
            else total
        )
        return self._assemble_book(
            book="paper",
            total=total,
            available_cash=cash,
            capital_state=capital_state,
            capital_reason=capital_reason,
            drawdown_capital=drawdown_capital,
            invested=invested,
            invested_state=invested_state,
            unrealized=unrealized,
            unrealized_state=unrealized_state,
            marked_value=marked,
            lots=lots,
            empty_reason=(
                "Paper analytics stay labeled paper. Unconfigured paper capital keeps "
                "paper portfolio value unavailable. Paper PnL is never live profit."
            ),
        )

    async def _shadow_book(self) -> dict[str, Any]:
        portfolio = await self.store.shadow_portfolio()
        qualified = portfolio.qualified_wallets if portfolio is not None else 0
        cash: Decimal | None = None
        total: Decimal | None = None
        capital_state = "insufficient_sample"
        capital_reason: str | None = "shadow capital stays unavailable until a wallet qualifies"
        if portfolio is not None and qualified > 0 and portfolio.cash_usd is not None:
            cash = Decimal(portfolio.cash_usd)
            capital_state = "available"
            capital_reason = None
            if portfolio.equity_usd is not None:
                total = Decimal(portfolio.equity_usd)
        lots = await self._shadow_lots()
        return self._assemble_book(
            book="shadow",
            total=total,
            available_cash=cash,
            capital_state=capital_state,
            capital_reason=capital_reason,
            drawdown_capital=DEFAULT_RESEARCH_CAPITAL_USD if qualified > 0 else None,
            invested=None,
            invested_state="unavailable",
            unrealized=None,
            unrealized_state="unavailable",
            marked_value=None,
            lots=lots,
            empty_reason=(
                "Shadow analytics stay labeled shadow. No qualified wallets means "
                "shadow PnL is insufficient_sample, never live profit."
            ),
        )

    async def _simulated_book(self) -> dict[str, Any]:
        backtests = await self.store.backtests()
        pnls: list[Decimal] = []
        for row in backtests:
            metrics = row.metrics or {}
            raw = metrics.get("simulated_pnl_usd")
            if raw is None:
                continue
            try:
                pnls.append(Decimal(str(raw)))
            except (InvalidOperation, ValueError):
                continue
        realized = (
            available(sum(pnls, Decimal("0")))
            if pnls
            else unavailable(
                "insufficient_sample",
                reason="no simulated backtest produced a verified simulated PnL",
            )
        )
        empty_perf = performance_from_lots([], capital=None, book="simulated")
        return {
            "book": "simulated",
            "result_label": "simulated",
            "live_realized_pnl": False,
            "capital_state": "unavailable",
            "total_portfolio_value": unavailable(
                "unavailable", reason="simulated research capital is not live portfolio value"
            ),
            "available_capital": unavailable(
                "unavailable",
                reason="simulated research capital is not live available capital",
            ),
            "invested_capital": unavailable(
                "unavailable", reason="simulated books have no live invested capital"
            ),
            "pnl": {
                "realized": realized,
                "unrealized": unavailable(
                    "unavailable", reason="simulated books do not mark live unrealized PnL"
                ),
                "daily": unavailable(
                    "insufficient_sample", reason="simulated PnL is not windowed as live"
                ),
                "weekly": unavailable(
                    "insufficient_sample", reason="simulated PnL is not windowed as live"
                ),
                "monthly": unavailable(
                    "insufficient_sample", reason="simulated PnL is not windowed as live"
                ),
                "lifetime": realized,
            },
            "performance": empty_perf,
            "costs": costs_from_lots([], []),
            "closed_trades": 0,
            "backtests": len(backtests),
            "empty_reason": (
                "Simulated analytics come only from persisted backtests. "
                "Simulated PnL is never live realized profit."
            ),
            "note": TAE_NOTE,
        }

    def _assemble_book(
        self,
        *,
        book: str,
        total: Decimal | None,
        available_cash: Decimal | None,
        capital_state: str,
        capital_reason: str | None,
        drawdown_capital: Decimal | None,
        invested: Decimal | None,
        invested_state: str,
        unrealized: Decimal | None,
        unrealized_state: str,
        marked_value: Decimal | None,
        lots: list[ClosedLot],
        empty_reason: str,
    ) -> dict[str, Any]:
        del marked_value
        now = utcnow()
        starts = period_starts(now)
        if book in self._incomplete_books:
            realized = unavailable(
                "unavailable",
                reason="FIFO matching skipped incomplete fills; realized PnL stays unavailable",
            )
            performance = performance_from_lots([], capital=drawdown_capital, book=book)
        else:
            realized = window_pnl(lots, since=None)
            performance = performance_from_lots(lots, capital=drawdown_capital, book=book)
        return {
            "book": book,
            "result_label": RESULT_LABELS[book],
            "live_realized_pnl": book == "live" and realized["available"],
            "capital_state": capital_state,
            "total_portfolio_value": (
                available(total)
                if total is not None
                else unavailable(capital_state, reason=capital_reason or empty_reason)
            ),
            "available_capital": (
                available(available_cash)
                if available_cash is not None
                else unavailable(capital_state, reason=capital_reason or empty_reason)
            ),
            "invested_capital": (
                available(invested)
                if invested is not None
                else unavailable(invested_state, reason=empty_reason)
            ),
            "pnl": {
                "realized": realized,
                "unrealized": (
                    available(unrealized)
                    if unrealized is not None
                    else unavailable(unrealized_state, reason=empty_reason)
                ),
                "daily": window_pnl(lots, since=starts["daily"]),
                "weekly": window_pnl(lots, since=starts["weekly"]),
                "monthly": window_pnl(lots, since=starts["monthly"]),
                "lifetime": realized,
            },
            "performance": performance,
            "costs": costs_from_lots(lots, []),
            "closed_trades": len(lots),
            "empty_reason": empty_reason if not realized["available"] else None,
            "note": TAE_NOTE,
        }

    def _strategy_row(
        self,
        book: str,
        key: str,
        family: str,
        lots: list[ClosedLot],
    ) -> dict[str, Any]:
        perf = performance_from_lots(lots, capital=None, book=book)
        return {
            "book": book,
            "key": key,
            "family": family,
            "result_label": RESULT_LABELS[book],
            "live_realized_pnl": False,
            "realized_pnl": window_pnl(lots, since=None),
            "performance": perf,
            "sample_state": perf["sample_state"],
            "underperforming": False,
            "note": TAE_NOTE,
        }

    async def _lots_for(self, book: str) -> list[ClosedLot]:
        if book == "live":
            return await self._live_lots()
        if book == "paper":
            return await self._paper_lots()
        if book == "shadow":
            return await self._shadow_lots()
        return []

    async def _paper_lots(self) -> list[ClosedLot]:
        trades = [row for row in await self.store.paper_trades() if row.status == "filled"]
        tokens = await self.store.tokens_by_id([row.token_id for row in trades])
        fills = [
            {
                "id": row.id,
                "token_id": row.token_id,
                "side": row.side,
                "quantity": row.quantity,
                "price_usd": row.simulated_fill_price_usd,
                "fees_usd": row.fees_usd,
                "executed_at": row.executed_at,
                "strategy_id": row.strategy_id,
                "chain_id": tokens[row.token_id].chain_id if row.token_id in tokens else None,
                "expected_slippage_bps": None,
                "realized_slippage_bps": row.slippage_bps,
            }
            for row in trades
        ]
        lots, skipped = match_fifo(fills)
        if skipped:
            self._incomplete_books.add("paper")
            return []
        self._incomplete_books.discard("paper")
        return lots

    async def _shadow_lots(self) -> list[ClosedLot]:
        trades = [row for row in await self.store.shadow_trades() if row.status == "filled"]
        tokens = await self.store.tokens_by_id([row.token_id for row in trades])
        fills = [
            {
                "token_id": row.token_id,
                "side": row.side,
                "quantity": row.quantity,
                "price_usd": row.simulated_fill_price_usd,
                "fees_usd": row.fees_usd,
                "executed_at": row.observed_at,
                "wallet_id": row.wallet_id,
                "chain_id": tokens[row.token_id].chain_id if row.token_id in tokens else None,
                "expected_slippage_bps": None,
                "realized_slippage_bps": row.slippage_bps,
            }
            for row in trades
        ]
        lots, skipped = match_fifo(fills)
        if skipped:
            self._incomplete_books.add("shadow")
            return []
        self._incomplete_books.discard("shadow")
        return lots

    async def _live_lots(self) -> list[ClosedLot]:
        orders = [
            row
            for row in await self.store.live_orders()
            if row.status == "filled" and row.result_label == "live"
        ]
        receipts = {
            row.order_id: row
            for row in await self.store.receipts_for_orders([row.id for row in orders])
            if row.order_id is not None
        }
        tokens = await self.store.tokens_by_id([row.token_id for row in orders])
        proposals = {row.id: row for row in await self.store.proposals()}
        fills = []
        for order in orders:
            receipt = receipts.get(order.id)
            proposal = proposals.get(order.proposal_id) if order.proposal_id else None
            fills.append(
                {
                    "token_id": order.token_id,
                    "side": order.side,
                    "quantity": order.filled_qty,
                    "price_usd": _verified_fill_price(order, receipt),
                    "fees_usd": _verified_fill_fee(order, receipt),
                    "executed_at": order.confirmed_at or order.submitted_at or order.created_at,
                    "strategy_id": proposal.strategy_id if proposal is not None else None,
                    "wallet_id": order.wallet_id,
                    "chain_id": tokens[order.token_id].chain_id
                    if order.token_id in tokens
                    else None,
                    "expected_slippage_bps": (
                        Decimal(order.slippage_bps) if order.slippage_bps is not None else None
                    ),
                    "realized_slippage_bps": _verified_realized_slippage(order, receipt),
                }
            )
        lots, skipped = match_fifo(fills)
        if skipped:
            self._incomplete_books.add("live")
            return []
        self._incomplete_books.discard("live")
        return lots

    async def _live_ledger(
        self,
    ) -> tuple[Decimal | None, Decimal | None, str, str | None]:
        balances = await self.store.latest_balances("live")
        if not balances:
            return None, None, "unconfigured", "no live ledger balances are recorded"
        total = Decimal("0")
        cash = Decimal("0")
        found = False
        for row in balances:
            amount = Decimal(row.balance)
            if amount == 0:
                continue
            symbol = row.asset_symbol.upper()
            price: Decimal | None
            if symbol in _STABLES:
                price = Decimal("1")
            else:
                price = None
                if row.token_id is not None:
                    price = await self.store.latest_price(row.token_id)
                if price is None and row.chain_id is not None:
                    aliases = _NATIVE_ALIASES.get(symbol, (symbol,))
                    price = await self.store.latest_price_for_symbol(row.chain_id, aliases)
            if price is None:
                return None, None, "unavailable", "live balance is missing an observed USD price"
            value = amount * price
            total += value
            if symbol in _CASH_SYMBOLS:
                cash += value
            found = True
        if not found:
            return None, None, "unavailable", "live ledger balances are empty"
        return total, cash, "available", None

    async def _mark_positions(
        self, positions: list[Position]
    ) -> tuple[Decimal | None, str, Decimal | None, str, Decimal | None]:
        if not positions:
            return Decimal("0"), "available", Decimal("0"), "available", Decimal("0")
        invested = Decimal("0")
        unrealized = Decimal("0")
        marked = Decimal("0")
        for position in positions:
            price = await self.store.latest_price(position.token_id)
            if price is None or position.avg_entry_price_usd is None:
                return None, "unavailable", None, "unavailable", None
            qty = Decimal(position.quantity)
            entry = Decimal(position.avg_entry_price_usd)
            invested += qty * entry
            marked += qty * price
            unrealized += (price - entry) * qty
        return invested, "available", unrealized, "available", marked


def _verified_fill_price(order: Order, receipt: TransactionReceipt | None) -> Decimal | None:
    for source in (order.route, receipt.raw if receipt is not None else None):
        price = _decimal_from_mapping(source, ("fill_price_usd", "price_usd", "executed_price_usd"))
        if price is not None and price > 0:
            return price
        notional = _decimal_from_mapping(source, ("fill_notional_usd",))
        quantity = Decimal(order.filled_qty) if order.filled_qty is not None else Decimal("0")
        if notional is not None and notional > 0 and quantity > 0:
            return notional / quantity
    return None


def _verified_fill_fee(order: Order, receipt: TransactionReceipt | None) -> Decimal | None:
    for source in (order.route, receipt.raw if receipt is not None else None):
        fee = _decimal_from_mapping(
            source, ("fees_usd", "fee_usd", "transaction_cost_usd", "dex_fee_usd")
        )
        if fee is not None and fee >= 0:
            return fee
    return None


def _verified_realized_slippage(order: Order, receipt: TransactionReceipt | None) -> Decimal | None:
    for source in (order.route, receipt.raw if receipt is not None else None):
        value = _decimal_from_mapping(source, ("realized_slippage_bps", "slippage_bps"))
        if value is not None:
            return value
    return None


def _decimal_from_mapping(source: object, keys: tuple[str, ...]) -> Decimal | None:
    if not isinstance(source, dict):
        return None
    for key in keys:
        raw = source.get(key)
        if raw is None:
            continue
        try:
            return Decimal(str(raw))
        except (InvalidOperation, ValueError):
            continue
    return None
