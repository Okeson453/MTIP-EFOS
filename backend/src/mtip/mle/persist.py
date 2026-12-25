"""Persist MLE orders, receipts, attempts, readiness, and nonces."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.core.time import utcnow
from mtip.db.models.chains import Chain
from mtip.db.models.execution import (
    ChainNonce,
    ChainNonceReservation,
    ExecutionAttempt,
    ExecutionChainStatus,
)
from mtip.db.models.market import Token
from mtip.db.models.risk import RiskAuthorization, StopLossEvent, TrailingStopEvent
from mtip.db.models.trading import (
    Order,
    PortfolioBalance,
    Position,
    TradeProposal,
    TransactionReceipt,
)
from mtip.mle.nonce import next_nonce, release_unsubmitted


class MleStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def chain_by_slug(self, slug: str) -> Chain | None:
        return await self.session.scalar(select(Chain).where(Chain.slug == slug))

    async def load_token(self, token_id: uuid.UUID) -> Token | None:
        return await self.session.get(Token, token_id)

    async def load_chain(self, chain_id: uuid.UUID) -> Chain | None:
        return await self.session.get(Chain, chain_id)

    async def approved_proposals(self, limit: int = 20) -> list[TradeProposal]:
        rows = (
            await self.session.scalars(
                select(TradeProposal)
                .where(TradeProposal.status == "approved")
                .order_by(TradeProposal.created_at.asc())
                .limit(limit)
            )
        ).all()
        return list(rows)

    async def authorization_for(self, proposal_id: uuid.UUID) -> RiskAuthorization | None:
        return await self.session.scalar(
            select(RiskAuthorization)
            .where(RiskAuthorization.proposal_id == proposal_id)
            .order_by(RiskAuthorization.created_at.desc())
            .limit(1)
        )

    async def order_by_idempotency(self, key: str) -> Order | None:
        return await self.session.scalar(select(Order).where(Order.idempotency_key == key))

    async def attempt_by_idempotency(self, key: str) -> ExecutionAttempt | None:
        return await self.session.scalar(
            select(ExecutionAttempt).where(ExecutionAttempt.idempotency_key == key)
        )

    async def record_attempt(
        self,
        *,
        idempotency_key: str,
        stage: str,
        status: str,
        result_label: str,
        reason: str | None,
        order_id: uuid.UUID | None = None,
        proposal_id: uuid.UUID | None = None,
        chain_id: uuid.UUID | None = None,
        broadcast: bool = False,
        detail: dict[str, Any] | None = None,
    ) -> ExecutionAttempt:
        existing = await self.attempt_by_idempotency(idempotency_key)
        if existing is not None:
            return existing
        row = ExecutionAttempt(
            order_id=order_id,
            proposal_id=proposal_id,
            chain_id=chain_id,
            stage=stage,
            status=status,
            reason=reason,
            result_label=result_label,
            broadcast=broadcast,
            idempotency_key=idempotency_key[:128],
            detail=detail or {},
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def upsert_chain_status(self, payload: dict[str, Any]) -> ExecutionChainStatus:
        row = await self.session.scalar(
            select(ExecutionChainStatus).where(ExecutionChainStatus.chain_slug == payload["chain"])
        )
        if row is None:
            row = ExecutionChainStatus(
                chain_slug=str(payload["chain"]),
                family=str(payload["family"]),
            )
            self.session.add(row)
        row.family = str(payload["family"])
        row.rpc_ok = bool(payload.get("rpc_ok"))
        row.quote_ready = bool(payload.get("quote_ready"))
        row.simulation_ready = bool(payload.get("simulation_ready"))
        row.signing_ready = bool(payload.get("signing_ready"))
        row.broadcast_allowed = bool(payload.get("broadcast_allowed"))
        row.execution_supported = bool(payload.get("execution_supported"))
        row.reason = payload.get("reason")
        row.detail = {key: value for key, value in payload.items() if key != "preview_quote"}
        preview = payload.get("preview_quote")
        if isinstance(preview, dict):
            row.detail["preview_quote"] = {
                key: preview.get(key)
                for key in (
                    "available",
                    "venue",
                    "in_amount",
                    "out_amount",
                    "price_impact_pct",
                    "reason",
                    "result_label",
                )
            }
        row.checked_at = utcnow()
        await self.session.flush()
        return row

    async def chain_statuses(self) -> list[ExecutionChainStatus]:
        rows = (
            await self.session.scalars(
                select(ExecutionChainStatus).order_by(ExecutionChainStatus.chain_slug.asc())
            )
        ).all()
        return list(rows)

    async def create_order(
        self,
        *,
        proposal: TradeProposal,
        chain_id: uuid.UUID,
        idempotency_key: str,
        requested_qty: Decimal,
        venue: str | None,
        slippage_bps: int | None,
        route: dict[str, Any],
    ) -> tuple[Order, bool]:
        existing = await self.order_by_idempotency(idempotency_key)
        if existing is not None:
            return existing, True
        order = Order(
            proposal_id=proposal.id,
            chain_id=chain_id,
            token_id=proposal.token_id,
            idempotency_key=idempotency_key[:128],
            side=proposal.side,
            status="pending",
            mode="live",
            requested_qty=requested_qty,
            filled_qty=Decimal("0"),
            venue=venue,
            slippage_bps=slippage_bps,
            result_label="live",
            route=route,
        )
        self.session.add(order)
        await self.session.flush()
        return order, False

    async def submitted_orders(self) -> list[Order]:
        rows = (
            await self.session.scalars(
                select(Order).where(
                    Order.status.in_(("submitted", "partial")),
                    Order.mode == "live",
                )
            )
        ).all()
        return list(rows)

    async def upsert_receipt(
        self,
        *,
        order: Order,
        tx_hash: str,
        status: str,
        slot_or_block: int | None,
        fee_native: Decimal | None,
        raw: dict[str, Any] | None,
    ) -> TransactionReceipt:
        row = await self.session.scalar(
            select(TransactionReceipt).where(
                TransactionReceipt.chain_id == order.chain_id,
                TransactionReceipt.tx_hash == tx_hash,
            )
        )
        if row is None:
            row = TransactionReceipt(
                order_id=order.id,
                chain_id=order.chain_id,
                tx_hash=tx_hash,
                confirmation_status=status,
                result_label="live",
            )
            self.session.add(row)
        row.confirmation_status = status
        row.slot_or_block = slot_or_block
        row.fee_native = fee_native
        row.raw = raw
        if status == "confirmed":
            row.confirmed_at = utcnow()
        await self.session.flush()
        return row

    async def open_positions(self, mode: str | None = None) -> list[Position]:
        stmt = select(Position).where(Position.status.in_(("open", "closing")))
        if mode in {"paper", "live"}:
            stmt = stmt.where(Position.mode == mode)
        rows = (await self.session.scalars(stmt.order_by(Position.opened_at.desc()))).all()
        return list(rows)

    async def latest_stop(self, position_id: uuid.UUID) -> StopLossEvent | None:
        return await self.session.scalar(
            select(StopLossEvent)
            .where(StopLossEvent.position_id == position_id)
            .order_by(StopLossEvent.triggered_at.desc())
            .limit(1)
        )

    async def latest_trailing(self, position_id: uuid.UUID) -> TrailingStopEvent | None:
        return await self.session.scalar(
            select(TrailingStopEvent)
            .where(TrailingStopEvent.position_id == position_id)
            .order_by(TrailingStopEvent.occurred_at.desc())
            .limit(1)
        )

    async def reserve_nonce(
        self,
        *,
        chain_id: uuid.UUID,
        address: str,
        observed_pending: int,
        proposal_key: str | None = None,
    ) -> int:
        existing = None
        if proposal_key:
            existing = await self.session.scalar(
                select(ChainNonceReservation)
                .where(ChainNonceReservation.proposal_key == proposal_key)
                .with_for_update()
            )
            if existing is not None and existing.status in {"reserved", "submitted", "confirmed"}:
                return int(existing.nonce)
        row = await self.session.scalar(
            select(ChainNonce)
            .where(
                ChainNonce.chain_id == chain_id,
                ChainNonce.address == address,
            )
            .with_for_update()
        )
        if row is None:
            await self.session.execute(
                pg_insert(ChainNonce)
                .values(
                    id=uuid.uuid4(),
                    chain_id=chain_id,
                    address=address,
                    next_nonce=observed_pending,
                    observed_nonce=observed_pending,
                )
                .on_conflict_do_nothing(constraint="uq_chain_nonces_chain_address")
            )
            await self.session.flush()
            row = await self.session.scalar(
                select(ChainNonce)
                .where(
                    ChainNonce.chain_id == chain_id,
                    ChainNonce.address == address,
                )
                .with_for_update()
            )
            if row is None:
                raise RuntimeError("nonce ledger row missing after insert")
        reserved = next_nonce(
            stored_next=int(row.next_nonce) if row.last_reserved_nonce is not None else None,
            observed_pending=observed_pending,
        )
        row.observed_nonce = observed_pending
        row.last_reserved_nonce = reserved
        row.next_nonce = reserved + 1
        if proposal_key:
            if existing is None:
                self.session.add(
                    ChainNonceReservation(
                        chain_id=chain_id,
                        address=address,
                        nonce=reserved,
                        proposal_key=proposal_key[:128],
                        status="reserved",
                    )
                )
            else:
                existing.chain_id = chain_id
                existing.address = address
                existing.nonce = reserved
                existing.status = "reserved"
                existing.tx_hash = None
        await self.session.flush()
        return reserved

    async def release_nonce(
        self,
        *,
        chain_id: uuid.UUID,
        address: str,
        reserved: int,
        proposal_key: str | None = None,
    ) -> None:
        row = await self.session.scalar(
            select(ChainNonce)
            .where(
                ChainNonce.chain_id == chain_id,
                ChainNonce.address == address,
            )
            .with_for_update()
        )
        if row is None:
            return
        row.next_nonce = release_unsubmitted(
            reserved=reserved,
            next_nonce=int(row.next_nonce),
            submitted=False,
        )
        if proposal_key:
            reservation = await self.session.scalar(
                select(ChainNonceReservation).where(
                    ChainNonceReservation.proposal_key == proposal_key
                )
            )
            if reservation is not None and reservation.status == "reserved":
                reservation.status = "released"
        await self.session.flush()

    async def mark_nonce_submitted(self, *, proposal_key: str, tx_hash: str | None) -> None:
        reservation = await self.session.scalar(
            select(ChainNonceReservation).where(ChainNonceReservation.proposal_key == proposal_key)
        )
        if reservation is None:
            return
        reservation.status = "submitted"
        reservation.tx_hash = tx_hash
        await self.session.flush()

    async def reconcile_nonces(
        self, *, chain_id: uuid.UUID, address: str, observed_pending: int
    ) -> dict[str, int]:
        row = await self.session.scalar(
            select(ChainNonce)
            .where(ChainNonce.chain_id == chain_id, ChainNonce.address == address)
            .with_for_update()
        )
        recovered = 0
        if row is not None and observed_pending > int(row.next_nonce):
            row.next_nonce = observed_pending
            row.observed_nonce = observed_pending
        reservations = (
            await self.session.scalars(
                select(ChainNonceReservation).where(
                    ChainNonceReservation.chain_id == chain_id,
                    ChainNonceReservation.address == address,
                    ChainNonceReservation.status.in_(("reserved", "submitted")),
                )
            )
        ).all()
        for reservation in reservations:
            if reservation.status == "submitted" and reservation.nonce < observed_pending:
                reservation.status = "confirmed"
                recovered += 1
            elif reservation.status == "reserved" and reservation.nonce < observed_pending:
                reservation.status = "dropped"
                recovered += 1
        await self.session.flush()
        return {"observed_pending": observed_pending, "recovered": recovered}

    async def open_live_position(self, *, token_id: uuid.UUID) -> Position | None:
        return await self.session.scalar(
            select(Position).where(
                Position.token_id == token_id,
                Position.mode == "live",
                Position.status.in_(("open", "closing")),
            )
        )

    async def apply_confirmed_fill(self, order: Order) -> Position | None:
        quantity = _fill_quantity(order)
        if quantity is None or quantity <= 0:
            return None
        position = await self.open_live_position(token_id=order.token_id)
        if order.side == "buy":
            entry = _entry_price(order, quantity)
            if position is None:
                position = Position(
                    token_id=order.token_id,
                    mode="live",
                    status="open",
                    quantity=quantity,
                    avg_entry_price_usd=entry,
                    opened_at=utcnow(),
                )
                self.session.add(position)
            else:
                total = Decimal(position.quantity) + quantity
                if position.avg_entry_price_usd is not None and entry is not None and total > 0:
                    position.avg_entry_price_usd = (
                        (Decimal(position.avg_entry_price_usd) * Decimal(position.quantity))
                        + (entry * quantity)
                    ) / total
                elif entry is not None:
                    position.avg_entry_price_usd = entry
                position.quantity = total
            await self.session.flush()
            return position
        if position is None:
            return None
        remaining = Decimal(position.quantity) - quantity
        if remaining <= 0:
            position.quantity = Decimal("0")
            position.status = "closed"
            position.closed_at = utcnow()
        else:
            position.quantity = remaining
            position.status = "open"
        await self.session.flush()
        return position

    async def record_chain_balance(
        self,
        *,
        chain_id: uuid.UUID,
        asset_symbol: str,
        balance: Decimal,
    ) -> PortfolioBalance:
        row = PortfolioBalance(
            as_of=utcnow(),
            mode="live",
            chain_id=chain_id,
            asset_symbol=asset_symbol,
            balance=balance,
            source="chain",
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def counts(self) -> dict[str, int]:
        return {
            "orders": int(await self.session.scalar(select(func.count()).select_from(Order)) or 0),
            "live_orders": int(
                await self.session.scalar(
                    select(func.count()).select_from(Order).where(Order.mode == "live")
                )
                or 0
            ),
            "positions": int(
                await self.session.scalar(select(func.count()).select_from(Position)) or 0
            ),
            "live_positions": int(
                await self.session.scalar(
                    select(func.count()).select_from(Position).where(Position.mode == "live")
                )
                or 0
            ),
            "receipts": int(
                await self.session.scalar(select(func.count()).select_from(TransactionReceipt)) or 0
            ),
            "attempts": int(
                await self.session.scalar(select(func.count()).select_from(ExecutionAttempt)) or 0
            ),
        }

    async def latest_balances(self, mode: str) -> list[PortfolioBalance]:
        latest = await self.session.scalar(
            select(func.max(PortfolioBalance.as_of)).where(PortfolioBalance.mode == mode)
        )
        if latest is None:
            return []
        rows = (
            await self.session.scalars(
                select(PortfolioBalance).where(
                    PortfolioBalance.mode == mode,
                    PortfolioBalance.as_of == latest,
                )
            )
        ).all()
        return list(rows)


def _fill_quantity(order: Order) -> Decimal | None:
    route = order.route if isinstance(order.route, dict) else {}
    raw = route.get("filled_token_qty")
    if raw is None:
        raw = order.filled_qty if order.filled_qty and order.filled_qty > 0 else None
    if raw is None:
        return None
    try:
        quantity = Decimal(str(raw))
    except Exception:  # noqa: BLE001
        return None
    return quantity if quantity > 0 else None


def _entry_price(order: Order, quantity: Decimal) -> Decimal | None:
    route = order.route if isinstance(order.route, dict) else {}
    size = route.get("size_usd")
    if size is None or quantity <= 0:
        return None
    try:
        usd = Decimal(str(size))
    except Exception:  # noqa: BLE001
        return None
    if usd <= 0:
        return None
    return usd / quantity
