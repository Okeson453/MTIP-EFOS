"""Persist Phase 9 accounting from existing paper, TAE, and reservation books."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.capital.engines import (
    MODEL_VERSION,
    accounting_books,
    classify_cashflow,
    compound_realized,
    daily_return,
    limit_deviation,
    mae_payloads,
    objective_progress,
    period_starts,
    reservation_fits,
    utc_day_start,
)
from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.capital import (
    CompoundingConfig,
    CompoundingEvent,
    DailyPerformanceRecord,
    Phase9CapitalReservation,
    PortfolioAccountingSnapshot,
    PortfolioCashflow,
    RiskLimitDeviation,
)
from mtip.db.models.research import PaperAccount, PaperTrade
from mtip.db.models.risk import PortfolioEquitySnapshot, RiskReservation
from mtip.db.models.trading import Position
from mtip.hre.paper import realized_paper_pnl_from_trades, reconstruct_paper_cash_from_trades
from mtip.rme.limits import limits_from_settings
from mtip.rme.persist import RmeStore
from mtip.rme.reservations import lock_risk_book, reconcile_reservations
from mtip.tae.metrics import ClosedLot, match_fifo, performance_from_lots


class CapitalEngine:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    async def run_cycle(self) -> dict[str, Any]:
        now = utcnow()
        await lock_risk_book(self.session)
        await reconcile_reservations(self.session)
        await self._expire_phase9_reservations(now)
        config = await self._config()
        snapshot = await self._persist_accounting(config, now)
        performance = await self._persist_daily(snapshot, config, now)
        compounding = await self._persist_compounding(snapshot, config, now)
        await self._record_limit_deviations(now)
        await self.session.flush()
        return {
            "accounting": snapshot.get("available") is True,
            "daily_return": performance.get("daily_net_return_pct"),
            "compounded": compounding.get("compounded") is True,
            "authorizes_trade": False,
            "model_version": MODEL_VERSION,
        }

    async def snapshot(self) -> dict[str, Any]:
        accounting = await self.session.scalar(
            select(PortfolioAccountingSnapshot)
            .order_by(PortfolioAccountingSnapshot.observed_at.desc())
            .limit(1)
        )
        daily = await self.session.scalar(
            select(DailyPerformanceRecord)
            .order_by(DailyPerformanceRecord.observed_at.desc())
            .limit(1)
        )
        compounding = (
            await self.session.scalars(
                select(CompoundingEvent).order_by(CompoundingEvent.observed_at.desc()).limit(10)
            )
        ).all()
        cashflows = (
            await self.session.scalars(
                select(PortfolioCashflow).order_by(PortfolioCashflow.observed_at.desc()).limit(20)
            )
        ).all()
        reservations = (
            await self.session.scalars(
                select(Phase9CapitalReservation)
                .where(Phase9CapitalReservation.status == "active")
                .order_by(Phase9CapitalReservation.observed_at.desc())
            )
        ).all()
        deviations = (
            await self.session.scalars(
                select(RiskLimitDeviation).order_by(RiskLimitDeviation.observed_at.desc()).limit(20)
            )
        ).all()
        config = await self._config()
        payload = dict(accounting.payload) if accounting is not None else {}
        daily_payload = daily.payload if daily is not None else {}
        if payload:
            live_reserved = await self._active_reserved_usd()
            payload["reserved_capital_usd"] = str(live_reserved)
            cash = payload.get("cash_usd")
            reserve = payload.get("protected_reserve_usd")
            if cash is not None and reserve is not None:
                available = Decimal(str(cash)) - live_reserved - Decimal(str(reserve))
                payload["available_trading_capital_usd"] = str(
                    available if available > 0 else Decimal("0")
                )
        return {
            "model_version": MODEL_VERSION,
            "authorizes_trade": False,
            "live_trading_enabled": False,
            "config": {
                "enabled": config.enabled,
                "reinvestment_fraction": str(config.reinvestment_fraction),
                "daily_objective_pct": str(config.daily_objective_pct),
                "protected_reserve_usd": str(config.protected_reserve_usd),
                "objective_is_aspiration": True,
            },
            "accounting": payload,
            "daily": daily_payload,
            "compounding_events": [
                {
                    "realized_net_pnl_usd": (
                        str(row.realized_net_pnl_usd)
                        if row.realized_net_pnl_usd is not None
                        else None
                    ),
                    "reinvested_usd": (
                        str(row.reinvested_usd) if row.reinvested_usd is not None else None
                    ),
                    "compounded_capital_usd": (
                        str(row.compounded_capital_usd)
                        if row.compounded_capital_usd is not None
                        else None
                    ),
                    "used_unrealized": row.used_unrealized,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in compounding
            ],
            "cashflows": [
                {
                    "kind": row.kind,
                    "amount_usd": str(row.amount_usd),
                    "trading_profit": row.trading_profit,
                    "book": row.book,
                    "chain": row.chain,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in cashflows
            ],
            "reservations": [
                {
                    "idempotency_key": row.idempotency_key,
                    "amount_usd": str(row.amount_usd),
                    "status": row.status,
                    "strategy_id": row.strategy_id,
                    "token": row.token,
                }
                for row in reservations
            ],
            "deviations": [
                {
                    "limit": row.limit_name,
                    "observed": row.observed,
                    "configured": row.configured,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in deviations
            ],
            "mae": mae_payloads(payload, daily_payload),
            "empty_reason": None
            if accounting is not None
            else "No Phase 9 accounting snapshot has been persisted yet.",
        }

    async def record_cashflow(
        self,
        *,
        idempotency_key: str,
        kind: str,
        amount_usd: Decimal,
        book: str = "paper",
        chain: str | None = None,
        wallet_address: str | None = None,
    ) -> dict[str, Any]:
        classified = classify_cashflow(kind)
        if not classified.get("affects_capital"):
            return {"accepted": False, "reason": classified.get("reason")}
        existing = await self.session.scalar(
            select(PortfolioCashflow).where(PortfolioCashflow.idempotency_key == idempotency_key)
        )
        if existing is not None:
            return {"accepted": True, "duplicate": True, "trading_profit": existing.trading_profit}
        signed = amount_usd
        if classified["kind"] in {"withdrawal"} and amount_usd > 0:
            signed = -amount_usd
        row = PortfolioCashflow(
            idempotency_key=idempotency_key,
            book=book,
            chain=chain,
            wallet_address=wallet_address,
            kind=str(classified["kind"]),
            amount_usd=signed,
            trading_profit=False,
            evidence=classified,
            observed_at=utcnow(),
        )
        self.session.add(row)
        await self.session.flush()
        return {"accepted": True, "duplicate": False, "trading_profit": False}

    async def reserve(
        self,
        *,
        idempotency_key: str,
        amount_usd: Decimal,
        strategy_id: str | None = None,
        token: str | None = None,
    ) -> dict[str, Any]:
        await lock_risk_book(self.session)
        existing = await self.session.scalar(
            select(Phase9CapitalReservation)
            .where(Phase9CapitalReservation.idempotency_key == idempotency_key)
            .with_for_update()
        )
        if existing is not None and existing.status == "active":
            return {
                "allowed": True,
                "duplicate": True,
                "reservation_id": str(existing.id),
                "amount_usd": str(existing.amount_usd),
            }
        latest = await self.session.scalar(
            select(PortfolioAccountingSnapshot)
            .order_by(PortfolioAccountingSnapshot.observed_at.desc())
            .limit(1)
        )
        available = None
        if latest is not None and latest.compounded_capital_usd is not None:
            available = Decimal(latest.compounded_capital_usd)
        reserved = await self._active_reserved_usd()
        reserve = (await self._config()).protected_reserve_usd
        fit = reservation_fits(
            available_usd=available,
            reserved_usd=reserved,
            requested_usd=amount_usd,
            protected_reserve_usd=Decimal(reserve),
        )
        if not fit["allowed"]:
            return {**fit, "duplicate": False}
        now = utcnow()
        row = existing or Phase9CapitalReservation(
            idempotency_key=idempotency_key,
            amount_usd=amount_usd,
            expires_at=now + timedelta(minutes=5),
            observed_at=now,
        )
        row.amount_usd = amount_usd
        row.strategy_id = strategy_id
        row.token = token
        row.status = "active"
        row.expires_at = now + timedelta(minutes=5)
        row.observed_at = now
        row.evidence = {"atomic": True, "authorizes_trade": False}
        if existing is None:
            self.session.add(row)
        await self.session.flush()
        return {
            "allowed": True,
            "duplicate": False,
            "reservation_id": str(row.id),
            "amount_usd": str(row.amount_usd),
            "authorizes_trade": False,
        }

    async def release(self, idempotency_key: str, reason: str) -> dict[str, Any]:
        await lock_risk_book(self.session)
        row = await self.session.scalar(
            select(Phase9CapitalReservation)
            .where(Phase9CapitalReservation.idempotency_key == idempotency_key)
            .with_for_update()
        )
        if row is None:
            return {"released": False, "reason": "reservation_missing"}
        row.status = "released"
        row.evidence = {**(row.evidence or {}), "release_reason": reason}
        await self.session.flush()
        return {"released": True, "idempotency_key": idempotency_key}

    async def update_config(
        self,
        *,
        enabled: bool | None = None,
        reinvestment_fraction: Decimal | None = None,
        daily_objective_pct: Decimal | None = None,
        protected_reserve_usd: Decimal | None = None,
    ) -> dict[str, Any]:
        config = await self._config()
        if enabled is not None:
            config.enabled = enabled
        if reinvestment_fraction is not None:
            config.reinvestment_fraction = reinvestment_fraction
        if daily_objective_pct is not None:
            config.daily_objective_pct = daily_objective_pct
        if protected_reserve_usd is not None:
            config.protected_reserve_usd = protected_reserve_usd
        await self.session.flush()
        return {
            "enabled": config.enabled,
            "reinvestment_fraction": str(config.reinvestment_fraction),
            "daily_objective_pct": str(config.daily_objective_pct),
            "protected_reserve_usd": str(config.protected_reserve_usd),
            "objective_is_aspiration": True,
            "authorizes_trade": False,
        }

    async def _config(self) -> CompoundingConfig:
        row = await self.session.scalar(
            select(CompoundingConfig).where(CompoundingConfig.profile == "default")
        )
        if row is None:
            limits = limits_from_settings(self.settings)
            row = CompoundingConfig(
                profile="default",
                protected_reserve_usd=limits.gas_reserve_usd or Decimal("25"),
            )
            self.session.add(row)
            await self.session.flush()
        return row

    async def _persist_accounting(self, config: CompoundingConfig, now: Any) -> dict[str, Any]:
        limits = await RmeStore(self.session).load_limits(self.settings)
        starting = limits.paper_capital_usd
        account = await self.session.scalar(
            select(PaperAccount).where(PaperAccount.profile == "default")
        )
        trades = list(
            (
                await self.session.scalars(
                    select(PaperTrade).order_by(PaperTrade.executed_at.asc(), PaperTrade.id.asc())
                )
            ).all()
        )
        filled = [trade for trade in trades if trade.status == "filled"]
        cash = (
            reconstruct_paper_cash_from_trades(starting, filled) if starting is not None else None
        )
        realized = realized_paper_pnl_from_trades(filled)
        fees = self._fee_total(filled)
        failed_cost = self._failed_cost(trades)
        cashflows = list((await self.session.scalars(select(PortfolioCashflow))).all())
        cashflow_net = sum(
            (Decimal(row.amount_usd) for row in cashflows if not row.trading_profit),
            Decimal("0"),
        )
        if cash is not None:
            cash = cash + cashflow_net
        positions = list(
            (
                await self.session.scalars(
                    select(Position).where(Position.mode == "paper", Position.status == "open")
                )
            ).all()
        )
        deployed = Decimal("0")
        for position in positions:
            if position.avg_entry_price_usd is None:
                continue
            deployed += Decimal(position.quantity) * Decimal(position.avg_entry_price_usd)
        unrealized: Decimal | None = None
        if account is not None and account.equity_usd is not None and account.cash_usd is not None:
            # Mark-to-market is the paper book's equity minus its own cash.
            # Deposits change reconstructed cash and must not become unrealized PnL.
            unrealized = (Decimal(account.equity_usd) - Decimal(account.cash_usd)).quantize(
                Decimal("0.00000001")
            )
        reserved = await self._active_reserved_usd()
        equity = None
        if cash is not None and unrealized is not None:
            equity = cash + unrealized
        elif cash is not None:
            equity = cash + deployed
        books = accounting_books(
            starting_capital_usd=starting,
            cash_usd=cash,
            equity_usd=equity,
            realized_pnl_usd=realized,
            unrealized_pnl_usd=unrealized,
            fees_usd=fees,
            reserved_usd=reserved,
            deployed_usd=deployed,
            protected_reserve_usd=Decimal(config.protected_reserve_usd),
            cashflow_net_usd=cashflow_net,
            failed_cost_usd=failed_cost,
        )
        sod = await self._starting_of_day_equity(now, equity)
        if (
            starting is not None
            and sod is not None
            and equity is not None
            and sod < starting
            and equity >= starting
        ):
            # A stored baseline from a smaller capital basis is not a trading return.
            sod = None
        compounded = compound_realized(
            starting_capital_usd=starting,
            realized_net_pnl_usd=realized,
            cashflow_net_usd=cashflow_net,
            unrealized_pnl_usd=unrealized,
            reinvestment_fraction=Decimal(config.reinvestment_fraction),
            compounding_enabled=config.enabled,
            unresolved_positions=0,
            unresolved_reservations=1 if reserved > 0 else 0,
            protected_reserve_usd=Decimal(config.protected_reserve_usd),
        )
        books["starting_of_day_equity_usd"] = str(sod) if sod is not None else None
        books["compounded_capital_usd"] = compounded.get("compounded_capital_usd")
        books["reconciliation"] = self._reconcile(account, cash, equity)
        books["attribution"] = await self._attribution(filled)
        self.session.add(
            PortfolioAccountingSnapshot(
                book="paper",
                starting_capital_usd=starting,
                starting_of_day_equity_usd=sod,
                current_equity_usd=equity,
                compounded_capital_usd=(
                    Decimal(str(compounded["compounded_capital_usd"]))
                    if compounded.get("compounded_capital_usd") is not None
                    else None
                ),
                realized_net_pnl_usd=realized,
                unrealized_pnl_usd=unrealized,
                reserved_capital_usd=reserved,
                deployed_capital_usd=deployed,
                payload=books,
                observed_at=now,
            )
        )
        return books

    async def _persist_daily(
        self,
        books: dict[str, Any],
        config: CompoundingConfig,
        now: Any,
    ) -> dict[str, Any]:
        sod = (
            Decimal(str(books["starting_of_day_equity_usd"]))
            if books.get("starting_of_day_equity_usd")
            else None
        )
        equity = (
            Decimal(str(books["current_equity_usd"])) if books.get("current_equity_usd") else None
        )
        realized = (
            Decimal(str(books["realized_net_pnl_usd"]))
            if books.get("realized_net_pnl_usd")
            else None
        )
        unrealized = (
            Decimal(str(books["unrealized_pnl_usd"])) if books.get("unrealized_pnl_usd") else None
        )
        performance = daily_return(
            starting_of_day_equity_usd=sod,
            current_equity_usd=equity,
            realized_pnl_usd=realized,
            unrealized_pnl_usd=unrealized,
        )
        realized_pct = (
            Decimal(str(performance["daily_realized_return_pct"]))
            if performance.get("daily_realized_return_pct")
            else None
        )
        unrealized_pct = None
        if unrealized is not None and sod is not None and sod > 0:
            unrealized_pct = (unrealized / sod).quantize(Decimal("0.00000001"))
        performance["objective"] = objective_progress(
            realized_return_pct=realized_pct,
            unrealized_return_pct=unrealized_pct,
            objective_pct=Decimal(config.daily_objective_pct),
        )
        lots = await self._closed_lots()
        performance["trade_metrics"] = performance_from_lots(lots, capital=sod, book="paper")
        starts = period_starts(now)
        performance["weekly_realized_pnl_usd"] = self._window_pnl(lots, starts["weekly"])
        performance["monthly_realized_pnl_usd"] = self._window_pnl(lots, starts["monthly"])
        period = utc_day_start(now)
        existing = await self.session.scalar(
            select(DailyPerformanceRecord).where(
                DailyPerformanceRecord.book == "paper",
                DailyPerformanceRecord.period_start == period,
            )
        )
        row = existing or DailyPerformanceRecord(book="paper", period_start=period, observed_at=now)
        row.starting_of_day_equity_usd = sod
        row.daily_net_return_pct = (
            Decimal(str(performance["daily_net_return_pct"]))
            if performance.get("daily_net_return_pct")
            else None
        )
        row.realized_pnl_usd = realized
        row.unrealized_pnl_usd = unrealized
        row.payload = performance
        row.observed_at = now
        if existing is None:
            self.session.add(row)
        return performance

    async def _persist_compounding(
        self,
        books: dict[str, Any],
        config: CompoundingConfig,
        now: Any,
    ) -> dict[str, Any]:
        realized = (
            Decimal(str(books["realized_net_pnl_usd"]))
            if books.get("realized_net_pnl_usd")
            else None
        )
        result = compound_realized(
            starting_capital_usd=(
                Decimal(str(books["starting_capital_usd"]))
                if books.get("starting_capital_usd")
                else None
            ),
            realized_net_pnl_usd=realized,
            cashflow_net_usd=Decimal(str(books.get("cashflow_net_usd") or "0")),
            unrealized_pnl_usd=(
                Decimal(str(books["unrealized_pnl_usd"]))
                if books.get("unrealized_pnl_usd")
                else None
            ),
            reinvestment_fraction=Decimal(config.reinvestment_fraction),
            compounding_enabled=config.enabled,
            unresolved_positions=0,
            unresolved_reservations=(
                1 if Decimal(str(books.get("reserved_capital_usd") or "0")) > 0 else 0
            ),
            protected_reserve_usd=Decimal(config.protected_reserve_usd),
        )
        key = f"paper:{utc_day_start(now).date()}:{result.get('compounded_capital_usd')}"
        existing = await self.session.scalar(
            select(CompoundingEvent).where(CompoundingEvent.idempotency_key == key)
        )
        if existing is None:
            self.session.add(
                CompoundingEvent(
                    idempotency_key=key[:191],
                    book="paper",
                    realized_net_pnl_usd=realized,
                    reinvested_usd=(
                        Decimal(str(result["reinvested_realized_usd"]))
                        if result.get("reinvested_realized_usd")
                        else None
                    ),
                    compounded_capital_usd=(
                        Decimal(str(result["compounded_capital_usd"]))
                        if result.get("compounded_capital_usd")
                        else None
                    ),
                    used_unrealized=False,
                    evidence=result,
                    observed_at=now,
                )
            )
        return result

    async def _record_limit_deviations(self, now: Any) -> None:
        limits = await RmeStore(self.session).load_limits(self.settings)
        latest = await self.session.scalar(
            select(PortfolioAccountingSnapshot)
            .order_by(PortfolioAccountingSnapshot.observed_at.desc())
            .limit(1)
        )
        if (
            latest is None
            or latest.current_equity_usd is None
            or latest.starting_capital_usd is None
        ):
            return
        drawdown = None
        peak = max(Decimal(latest.starting_capital_usd), Decimal(latest.current_equity_usd))
        if peak > 0:
            drawdown = (peak - Decimal(latest.current_equity_usd)) / peak
        deviation = limit_deviation(
            name="max_drawdown_pct",
            observed=drawdown,
            limit=limits.max_drawdown_pct,
        )
        if deviation is None:
            return
        self.session.add(
            RiskLimitDeviation(
                limit_name=str(deviation["limit"]),
                observed=str(deviation["observed"]),
                configured=str(deviation["configured"]),
                evidence=deviation,
                observed_at=now,
            )
        )

    async def _starting_of_day_equity(
        self, now: Any, current_equity: Decimal | None
    ) -> Decimal | None:
        start = utc_day_start(now)
        previous = await self.session.scalar(
            select(DailyPerformanceRecord)
            .where(DailyPerformanceRecord.period_start == start)
            .limit(1)
        )
        if previous is not None and previous.starting_of_day_equity_usd is not None:
            return Decimal(previous.starting_of_day_equity_usd)
        row = await self.session.scalar(
            select(PortfolioEquitySnapshot)
            .where(
                PortfolioEquitySnapshot.mode == "paper",
                PortfolioEquitySnapshot.source == "phase9",
                PortfolioEquitySnapshot.as_of >= start,
            )
            .order_by(PortfolioEquitySnapshot.as_of.asc())
            .limit(1)
        )
        if row is not None:
            return Decimal(row.equity_usd)
        return current_equity

    async def _active_reserved_usd(self) -> Decimal:
        risk_rows = (
            await self.session.scalars(
                select(RiskReservation).where(RiskReservation.status == "active")
            )
        ).all()
        phase_rows = (
            await self.session.scalars(
                select(Phase9CapitalReservation).where(Phase9CapitalReservation.status == "active")
            )
        ).all()
        total = sum((Decimal(row.notional_usd) for row in risk_rows), Decimal("0"))
        total += sum((Decimal(row.amount_usd) for row in phase_rows), Decimal("0"))
        return total

    async def _expire_phase9_reservations(self, now: Any) -> None:
        rows = (
            await self.session.scalars(
                select(Phase9CapitalReservation)
                .where(Phase9CapitalReservation.status == "active")
                .with_for_update()
            )
        ).all()
        for row in rows:
            if row.expires_at <= now:
                row.status = "expired"

    def _fee_total(self, trades: list[PaperTrade]) -> Decimal | None:
        if not trades:
            return Decimal("0")
        total = Decimal("0")
        for trade in trades:
            if trade.fees_usd is None:
                return None
            total += Decimal(trade.fees_usd)
        return total

    def _failed_cost(self, trades: list[PaperTrade]) -> Decimal | None:
        failed = [trade for trade in trades if trade.status == "failed"]
        if not failed:
            return Decimal("0")
        total = Decimal("0")
        for trade in failed:
            if trade.fees_usd is None:
                return None
            total += Decimal(trade.fees_usd)
        return total

    def _reconcile(
        self,
        account: PaperAccount | None,
        cash: Decimal | None,
        equity: Decimal | None,
    ) -> dict[str, Any]:
        if account is None or cash is None or equity is None:
            return {"reconciled": False, "reason": "paper_account_or_cash_unavailable"}
        reconstructed_cash = cash
        cash_match = (
            account.cash_usd is not None and Decimal(account.cash_usd) == reconstructed_cash
        )
        equity_match = account.equity_usd is not None and Decimal(account.equity_usd) == equity
        reason = None
        if account.cash_usd is None or account.equity_usd is None:
            reason = "paper_account_cash_or_equity_unwritten"
        elif not cash_match:
            reason = "paper_cash_mismatch"
        elif not equity_match:
            reason = "paper_equity_mismatch"
        return {
            "reconciled": bool(cash_match and equity_match),
            "reason": reason,
            "paper_cash_usd": str(account.cash_usd) if account.cash_usd is not None else None,
            "reconstructed_cash_usd": str(reconstructed_cash),
            "paper_equity_usd": str(account.equity_usd) if account.equity_usd is not None else None,
            "reconstructed_equity_usd": str(equity),
            "live_balances": "unavailable",
        }

    async def _closed_lots(self) -> list[ClosedLot]:
        trades = list(
            (
                await self.session.scalars(
                    select(PaperTrade)
                    .where(PaperTrade.status == "filled")
                    .order_by(PaperTrade.executed_at.asc())
                )
            ).all()
        )
        fills = []
        for trade in trades:
            if trade.simulated_fill_price_usd is None or trade.fees_usd is None:
                return []
            fills.append(
                {
                    "id": str(trade.id),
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
            return []
        return lots

    def _window_pnl(self, lots: list[ClosedLot], since: Any) -> str | None:
        selected = [lot.pnl_usd for lot in lots if lot.closed_at >= since]
        if not selected:
            return None
        return str(sum(selected, Decimal("0")))

    async def _attribution(self, trades: list[PaperTrade]) -> dict[str, Any]:
        by_strategy: dict[str, Decimal] = {}
        lots = await self._closed_lots()
        for lot in lots:
            key = str(lot.strategy_id) if lot.strategy_id is not None else "unattributed"
            by_strategy[key] = by_strategy.get(key, Decimal("0")) + lot.pnl_usd
        return {
            "strategy": {key: str(value) for key, value in by_strategy.items()},
            "chain": {},
            "copied_wallet": {},
            "trade_count": len(trades),
        }
