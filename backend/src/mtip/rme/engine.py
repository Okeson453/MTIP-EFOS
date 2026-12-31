"""Deterministic RME cycle: assess proposals, monitor risk, enforce modes."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.cache.redis import RedisClient
from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.risk import OperationalModeState
from mtip.db.models.trading import Position, TradeProposal
from mtip.ingestion.publisher import IngestionPublisher
from mtip.logging import get_logger
from mtip.providers.integrity import IntegrityStore
from mtip.rme.checks import (
    evaluate_during_execution,
    evaluate_post_execution,
    evaluate_pre_trade,
    should_trigger_stop,
    stop_price,
    trailing_activated,
    trailing_stop_price,
)
from mtip.rme.exposure import ExposureSnapshot, measure_exposure
from mtip.rme.persist import RmeStore
from mtip.rme.reservations import (
    lock_risk_book,
    reconcile_reservations,
    release_reservation,
    reserve_proposal,
)
from mtip.rme.types import Mode, PreTradeContext, RiskLimits
from mtip.security.audit import record_audit_event

logger = get_logger(__name__)


class RmeEngine:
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
        self.store = RmeStore(session)

    async def run_cycle(self) -> dict[str, Any]:
        correlation_id = uuid.uuid4()
        mode_row, _config = await self.store.ensure_defaults(self.settings)
        locked = await lock_risk_book(self.session)
        if locked is not None:
            mode_row = locked
        await reconcile_reservations(self.session)
        limits = await self.store.load_limits(self.settings)
        integrity = await self._integrity()
        snapshot = await measure_exposure(self.store, mode=mode_row.mode, limits=limits)
        assessed = await self._assess_pending(mode_row, limits, snapshot, integrity, correlation_id)
        monitored = await self._monitor_positions(mode_row, limits, correlation_id)
        orders = await self._monitor_orders(mode_row, limits, integrity, correlation_id)
        if mode_row.mode == "emergency_suspension":
            await self._apply_emergency_policy(mode_row, correlation_id)
        summary = {
            "status": "running",
            "mode": mode_row.mode,
            "assessed": assessed,
            "stops": monitored,
            "orders": orders,
            "integrity_reliable": integrity["market_data_reliable"],
            "correlation_id": str(correlation_id),
        }
        await self.publisher.publish(
            "rme.cycle.completed",
            summary,
            idempotency_key=f"rme.cycle.completed:{utcnow().strftime('%Y%m%d%H%M%S')}",
            correlation_id=correlation_id,
        )
        await self.session.commit()
        return summary

    async def assess_proposal(
        self,
        proposal: TradeProposal,
        *,
        correlation_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        mode_row, _config = await self.store.ensure_defaults(self.settings)
        locked = await lock_risk_book(self.session)
        if locked is not None:
            mode_row = locked
        await reconcile_reservations(self.session)
        limits = await self.store.load_limits(self.settings)
        integrity = await self._integrity()
        snapshot = await measure_exposure(self.store, mode=mode_row.mode, limits=limits)
        return await self._assess_one(
            proposal,
            mode_row=mode_row,
            limits=limits,
            snapshot=snapshot,
            integrity=integrity,
            correlation_id=correlation_id or uuid.uuid4(),
        )

    async def activate_live(self, *, actor: str, reason: str) -> OperationalModeState:
        mode_row, config = await self.store.ensure_defaults(self.settings)
        if mode_row.mode == "emergency_suspension":
            raise ValueError("reset emergency suspension before activating live mode")
        if not self.settings.live_trading_enabled:
            raise ValueError("live trading requires MTIP_LIVE_TRADING_ENABLED=true")
        if not self.settings.signer_enabled:
            raise ValueError("live trading requires the isolated signer to be enabled")
        keys = await self.store.active_trading_keys()
        if not keys:
            raise ValueError("live trading requires an active authorized trading wallet key")
        signer_ready = await self.redis.get("mtip:signer:ready")
        if signer_ready != "ready":
            raise ValueError("isolated signer is not ready; live mode stays blocked")
        if await self.redis.get("mtip:signer:heartbeat") is None:
            raise ValueError("isolated signer heartbeat is stale; live mode stays blocked")
        limits = await self.store.load_limits(self.settings)
        if limits.live_capital_usd is None or limits.live_capital_usd <= 0:
            raise ValueError("live trading requires owner-configured live capital")
        if limits.max_position_pct <= 0 or limits.max_daily_loss_pct <= 0:
            raise ValueError("live trading requires active RME limits")
        integrity = await IntegrityStore(self.redis).load()
        if integrity is None or not integrity.market_data_reliable:
            raise ValueError("live trading requires reliable market-data integrity")
        for name, key in (
            ("ingestion", "mtip:ingestion:heartbeat"),
            ("rme", "mtip:rme:heartbeat"),
            ("mle", "mtip:mle:heartbeat"),
        ):
            if await self.redis.get(key) is None:
                raise ValueError(f"{name} heartbeat is stale; live mode stays blocked")
        mode_row.previous_mode = mode_row.mode
        mode_row.mode = "live"
        mode_row.live_activated_at = utcnow()
        mode_row.live_activated_by = actor
        mode_row.reason = reason
        mode_row.emergency_policy = config.emergency_policy
        await record_audit_event(
            self.session,
            actor=actor,
            action="rme.mode.live_activated",
            resource_type="operational_mode",
            resource_id="default",
            payload={"reason": reason, "wallet_keys": len(keys)},
        )
        await self.publisher.publish(
            "rme.mode.changed",
            {"mode": "live", "actor": actor},
            idempotency_key=f"rme.mode.changed:live:{utcnow().strftime('%Y%m%d%H%M%S')}",
            correlation_id=uuid.uuid4(),
        )
        await self.session.flush()
        return mode_row

    async def activate_paper(self, *, actor: str, reason: str) -> OperationalModeState:
        mode_row, _config = await self.store.ensure_defaults(self.settings)
        if mode_row.mode == "emergency_suspension":
            raise ValueError("reset emergency suspension before returning to paper mode")
        mode_row.previous_mode = mode_row.mode
        mode_row.mode = "paper"
        mode_row.reason = reason
        await record_audit_event(
            self.session,
            actor=actor,
            action="rme.mode.paper_activated",
            resource_type="operational_mode",
            resource_id="default",
            payload={"reason": reason},
        )
        await self.publisher.publish(
            "rme.mode.changed",
            {"mode": "paper", "actor": actor},
            idempotency_key=f"rme.mode.changed:paper:{utcnow().strftime('%Y%m%d%H%M%S')}",
            correlation_id=uuid.uuid4(),
        )
        await self.session.flush()
        return mode_row

    async def trigger_emergency(
        self,
        *,
        actor: str,
        reason: str,
        scope: dict[str, object] | None = None,
    ) -> OperationalModeState:
        mode_row, config = await self.store.ensure_defaults(self.settings)
        locked = await lock_risk_book(self.session)
        if locked is not None:
            mode_row = locked
        correlation_id = uuid.uuid4()
        if mode_row.mode != "emergency_suspension":
            mode_row.previous_mode = mode_row.mode
        mode_row.mode = "emergency_suspension"
        mode_row.emergency_triggered_at = utcnow()
        mode_row.emergency_triggered_by = actor
        mode_row.emergency_policy = config.emergency_policy
        mode_row.reason = reason
        from mtip.rme.emergency_scope import normalize_scope

        mode_row.emergency_scope = normalize_scope(scope if isinstance(scope, dict) else None)
        cancelled = await self._cancel_eligible_orders()
        await self._apply_emergency_policy(mode_row, correlation_id)
        await self.store.notify(
            title="Emergency suspension activated",
            body=(
                "New trade entries are halted. Eligible pending orders were cancelled. "
                f"Open-position policy: {mode_row.emergency_policy}. Reason: {reason}"
            ),
            severity="critical",
            correlation_id=correlation_id,
        )
        await record_audit_event(
            self.session,
            actor=actor,
            action="rme.emergency.activated",
            resource_type="operational_mode",
            resource_id="default",
            correlation_id=correlation_id,
            payload={
                "reason": reason,
                "cancelled_orders": cancelled,
                "policy": mode_row.emergency_policy,
                "scope": mode_row.emergency_scope,
            },
        )
        from mtip.security.alerts import raise_security_alert

        await raise_security_alert(
            self.session,
            event_type="emergency_stop_activated",
            title="Emergency stop activated",
            body=f"Operator {actor} activated emergency suspension. Reason: {reason}",
            severity="critical",
            evidence={
                "actor": actor,
                "reason": reason,
                "scope": mode_row.emergency_scope,
                "policy": mode_row.emergency_policy,
            },
            dedupe_key=f"emergency:{correlation_id}",
        )
        await self.publisher.publish(
            "rme.emergency.activated",
            {
                "reason": reason,
                "cancelled_orders": cancelled,
                "policy": mode_row.emergency_policy,
                "scope": mode_row.emergency_scope,
            },
            idempotency_key=f"rme.emergency.activated:{correlation_id}",
            correlation_id=correlation_id,
        )
        await self.session.flush()
        return mode_row

    async def reset_emergency(self, *, actor: str, reason: str) -> OperationalModeState:
        mode_row, _config = await self.store.ensure_defaults(self.settings)
        if mode_row.mode != "emergency_suspension":
            raise ValueError("emergency suspension is not active")
        restore = mode_row.previous_mode if mode_row.previous_mode in {"paper", "live"} else "paper"
        if restore == "live":
            restore = "paper"
        mode_row.mode = restore
        mode_row.reason = reason
        mode_row.emergency_triggered_at = None
        mode_row.emergency_triggered_by = None
        mode_row.emergency_scope = None
        correlation_id = uuid.uuid4()
        await self.store.notify(
            title="Emergency suspension reset",
            body=(
                f"Operational mode restored to {restore}. "
                "Live mode requires a fresh owner activation."
            ),
            severity="warning",
            correlation_id=correlation_id,
        )
        await record_audit_event(
            self.session,
            actor=actor,
            action="rme.emergency.reset",
            resource_type="operational_mode",
            resource_id="default",
            correlation_id=correlation_id,
            payload={"reason": reason, "restored_mode": restore},
        )
        await self.publisher.publish(
            "rme.emergency.reset",
            {"restored_mode": restore, "actor": actor},
            idempotency_key=f"rme.emergency.reset:{correlation_id}",
            correlation_id=correlation_id,
        )
        await self.session.flush()
        return mode_row

    async def _assess_pending(
        self,
        mode_row: OperationalModeState,
        limits: RiskLimits,
        snapshot: ExposureSnapshot,
        integrity: dict[str, Any],
        correlation_id: uuid.UUID,
    ) -> int:
        assessed = 0
        for proposal in await self.store.pending_proposals():
            snapshot = await measure_exposure(self.store, mode=mode_row.mode, limits=limits)
            await self._assess_one(
                proposal,
                mode_row=mode_row,
                limits=limits,
                snapshot=snapshot,
                integrity=integrity,
                correlation_id=correlation_id,
            )
            assessed += 1
        return assessed

    async def _assess_one(
        self,
        proposal: TradeProposal,
        *,
        mode_row: OperationalModeState,
        limits: RiskLimits,
        snapshot: ExposureSnapshot,
        integrity: dict[str, Any],
        correlation_id: uuid.UUID,
    ) -> dict[str, Any]:
        report = await self.store.latest_report(proposal.token_id)
        strategy = await self.store.strategy(proposal.strategy_id)
        token = await self.store.load_token(proposal.token_id)
        chain_slug = "unknown"
        if token is not None:
            chain = await self.store.load_chain(token.chain_id)
            if chain is not None:
                chain_slug = chain.slug
        cluster_exposure, correlation_status = await self._cluster_exposure(
            proposal.token_id, snapshot
        )
        volatility = await self._observed_volatility(proposal.token_id)
        live_authorized = None
        if strategy is not None:
            tournament = (strategy.performance_history or {}).get("tournament") or {}
            live_authorized = bool(tournament.get("live_authorized"))
            from mtip.rme.capital import strategy_position_cap_pct

            cap_pct = strategy_position_cap_pct(strategy.risk_params, limits.max_position_pct)
            if proposal.size_usd is not None and snapshot.capital_usd is not None:
                strategy_cap = (snapshot.capital_usd * cap_pct).quantize(Decimal("0.00000001"))
                if Decimal(proposal.size_usd) > strategy_cap:
                    proposal.size_usd = strategy_cap
        from mtip.rme.emergency_scope import emergency_blocks_entry

        blocked = emergency_blocks_entry(
            mode_row,
            side=proposal.side,
            chain_slug=chain_slug,
            strategy_id=str(proposal.strategy_id) if proposal.strategy_id else None,
        )
        if blocked:
            assessment = await self.store.record_assessment(
                proposal_id=proposal.id,
                token_id=proposal.token_id,
                position_id=None,
                order_id=None,
                phase="pre",
                decision="suspend",
                reasons={"reasons": [blocked]},
                limits_snapshot=limits.as_dict(),
                sized_usd=None,
            )
            proposal.status = "pending_risk"
            await self.session.flush()
            return {
                "proposal_id": str(proposal.id),
                "assessment_id": str(assessment.id),
                "decision": "suspend",
                "reasons": [blocked],
                "sized_usd": None,
            }
        chain_exposure = Decimal(snapshot.chain_exposure_usd.get(chain_slug, "0"))
        strategy_exposure = await self._strategy_exposure(proposal.strategy_id)
        mode: Mode = "paper"
        if mode_row.mode == "live":
            mode = "live"
        elif mode_row.mode == "emergency_suspension":
            mode = "emergency_suspension"
        context = PreTradeContext(
            mode=mode,
            integrity_reliable=bool(integrity.get("market_data_reliable")),
            integrity_reasons=tuple(integrity.get("reasons") or ()),
            capital_usd=snapshot.capital_usd,
            capital_source=snapshot.capital_source,
            open_position_count=snapshot.open_positions,
            daily_loss_pct=snapshot.daily_loss_pct,
            daily_loss_source=snapshot.daily_loss_source,
            drawdown_pct=snapshot.drawdown_pct,
            drawdown_source=snapshot.drawdown_source,
            liquidity_usd=(
                Decimal(report.liquidity_usd) if report and report.liquidity_usd else None
            ),
            slippage_bps=None,
            mcie_verdict=report.verdict if report is not None else None,
            strategy_enabled=None if strategy is None else bool(strategy.is_enabled),
            chain_exposure_usd=chain_exposure,
            strategy_exposure_usd=strategy_exposure,
            cluster_exposure_usd=cluster_exposure,
            correlation_status=correlation_status,
            requested_size_usd=(
                Decimal(proposal.size_usd) if proposal.size_usd is not None else None
            ),
            current_exposure_usd=snapshot.exposure_usd,
            side=proposal.side,
            token_id=proposal.token_id,
            volatility=volatility,
            strategy_live_authorized=live_authorized,
        )
        result = evaluate_pre_trade(context, limits)
        assessment = await self.store.record_assessment(
            proposal_id=proposal.id,
            token_id=proposal.token_id,
            position_id=None,
            order_id=None,
            phase="pre",
            decision=result.decision,
            reasons=result.as_dict(),
            limits_snapshot=limits.as_dict(),
            sized_usd=result.sized_usd,
        )
        authorization_id = None
        if result.decision == "approve":
            proposal.status = "approved"
            if result.sized_usd is not None:
                proposal.size_usd = result.sized_usd
            authorization = await self.store.issue_authorization(
                proposal_id=proposal.id,
                assessment_id=assessment.id,
                idempotency_key=f"rme.auth:{proposal.id}",
            )
            if proposal.side == "buy":
                notional = result.sized_usd or proposal.size_usd or Decimal("0")
                token = await self.store.load_token(proposal.token_id)
                await reserve_proposal(
                    self.session,
                    proposal=proposal,
                    chain_id=token.chain_id if token is not None else None,
                    notional_usd=Decimal(notional),
                )
            authorization_id = str(authorization.id)
            event_type = "rme.proposal.authorized"
        elif result.decision == "suspend":
            proposal.status = "pending_risk"
            event_type = "rme.proposal.rejected"
        else:
            proposal.status = "rejected"
            await release_reservation(
                self.session, proposal_id=proposal.id, reason="proposal_rejected"
            )
            event_type = "rme.proposal.rejected"
        await self.publisher.publish(
            event_type,
            {
                "proposal_id": str(proposal.id),
                "assessment_id": str(assessment.id),
                "decision": result.decision,
                "sized_usd": str(result.sized_usd) if result.sized_usd is not None else None,
                "authorization_id": authorization_id,
            },
            idempotency_key=f"{event_type}:{proposal.id}:{assessment.id}",
            correlation_id=correlation_id,
        )
        await self.publisher.publish(
            "rme.assessment.recorded",
            {
                "assessment_id": str(assessment.id),
                "proposal_id": str(proposal.id),
                "decision": result.decision,
                "phase": "pre",
            },
            idempotency_key=f"rme.assessment.recorded:{assessment.id}",
            correlation_id=correlation_id,
        )
        await self.session.flush()
        return {
            "proposal_id": str(proposal.id),
            "assessment_id": str(assessment.id),
            "decision": result.decision,
            "reasons": result.reasons,
            "sized_usd": str(result.sized_usd) if result.sized_usd is not None else None,
        }

    async def _monitor_positions(
        self,
        mode_row: OperationalModeState,
        limits: RiskLimits,
        correlation_id: uuid.UUID,
    ) -> int:
        triggered = 0
        for position in await self.store.open_positions():
            price = await self.store.latest_price(position.token_id)
            if price is None or position.avg_entry_price_usd is None:
                continue
            entry = Decimal(position.avg_entry_price_usd)
            stop = stop_price(entry, limits.initial_stop_loss_pct)
            if should_trigger_stop(current_price_usd=price, stop_price_usd=stop):
                existing = await self.store.latest_stop(position.id)
                if existing is None or existing.status == "failed":
                    await self.store.record_stop(
                        position_id=position.id,
                        trigger_price_usd=price,
                        status="triggered",
                        details={
                            "entry_price_usd": str(entry),
                            "stop_price_usd": str(stop),
                            "observed_price_usd": str(price),
                        },
                    )
                    await self.store.record_assessment(
                        proposal_id=None,
                        token_id=position.token_id,
                        position_id=position.id,
                        order_id=None,
                        phase="during",
                        decision="reject",
                        reasons={"reasons": ["stop_loss_triggered"]},
                        limits_snapshot=limits.as_dict(),
                        sized_usd=None,
                    )
                    await self.publisher.publish(
                        "rme.stop.triggered",
                        {"position_id": str(position.id), "price_usd": str(price)},
                        idempotency_key=f"rme.stop.triggered:{position.id}:{price}",
                        correlation_id=correlation_id,
                    )
                    triggered += 1
                    await self._authorize_live_exit(position, mode_row, price, correlation_id)
            trailing_triggered = await self._update_trailing(
                position, price, entry, limits, correlation_id
            )
            latest_stop = await self.store.latest_stop(position.id)
            latest_trail = await self.store.latest_trailing(position.id)
            stop_ready = latest_stop is not None and latest_stop.status == "triggered"
            trail_ready = latest_trail is not None and latest_trail.event_type == "triggered"
            if trailing_triggered or stop_ready or trail_ready:
                await self._authorize_live_exit(position, mode_row, price, correlation_id)
        return triggered

    async def _authorize_live_exit(
        self,
        position: Position,
        mode_row: OperationalModeState,
        price: Decimal,
        correlation_id: uuid.UUID,
    ) -> None:
        if position.mode != "live" or mode_row.mode not in {"live", "emergency_suspension"}:
            return
        existing = await self.session.scalar(
            select(TradeProposal).where(
                TradeProposal.token_id == position.token_id,
                TradeProposal.side == "sell",
                TradeProposal.mode == "live",
                TradeProposal.status.in_(("pending_risk", "approved")),
            )
        )
        if existing is not None:
            return
        size_usd = None
        if position.quantity is not None and price > 0:
            size_usd = Decimal(position.quantity) * price
        proposal = TradeProposal(
            correlation_id=correlation_id,
            token_id=position.token_id,
            strategy_id=position.strategy_id,
            side="sell",
            size_usd=size_usd,
            status="approved",
            mode="live",
        )
        self.session.add(proposal)
        await self.session.flush()
        assessment = await self.store.record_assessment(
            proposal_id=proposal.id,
            token_id=position.token_id,
            position_id=position.id,
            order_id=None,
            phase="during",
            decision="approve",
            reasons={"reasons": ["stop_or_trailing_exit_authorized"]},
            limits_snapshot={},
            sized_usd=size_usd,
        )
        authorization = await self.store.issue_authorization(
            proposal_id=proposal.id,
            assessment_id=assessment.id,
            idempotency_key=f"rme.exit.auth:{proposal.id}",
        )
        position.status = "closing"
        await self.publisher.publish(
            "rme.exit.authorized",
            {
                "position_id": str(position.id),
                "proposal_id": str(proposal.id),
                "authorization_id": str(authorization.id),
            },
            idempotency_key=f"rme.exit.authorized:{position.id}",
            correlation_id=correlation_id,
        )

    async def _update_trailing(
        self,
        position: Position,
        price: Decimal,
        entry: Decimal,
        limits: RiskLimits,
        correlation_id: uuid.UUID,
    ) -> bool:
        latest = await self.store.latest_trailing(position.id)
        activated = latest is not None and latest.event_type in {"activated", "updated"}
        if not activated and trailing_activated(
            entry_price_usd=entry,
            current_price_usd=price,
            activation_pct=limits.trailing_activation_pct,
        ):
            await self.store.record_trailing(
                position_id=position.id,
                event_type="activated",
                trail_pct=limits.trailing_stop_pct,
                high_water_mark_usd=price,
                details={"observed_price_usd": str(price), "entry_price_usd": str(entry)},
            )
            await self.publisher.publish(
                "rme.trailing.updated",
                {"position_id": str(position.id), "event_type": "activated"},
                idempotency_key=f"rme.trailing.activated:{position.id}",
                correlation_id=correlation_id,
            )
            return False
        if not activated or latest is None:
            return False
        high_water = latest.high_water_mark_usd or price
        if price > high_water:
            await self.store.record_trailing(
                position_id=position.id,
                event_type="updated",
                trail_pct=limits.trailing_stop_pct,
                high_water_mark_usd=price,
                details={"observed_price_usd": str(price)},
            )
            high_water = price
        trail = trailing_stop_price(
            high_water_mark_usd=high_water, trail_pct=limits.trailing_stop_pct
        )
        if price <= trail and latest.event_type != "triggered":
            await self.store.record_trailing(
                position_id=position.id,
                event_type="triggered",
                trail_pct=limits.trailing_stop_pct,
                high_water_mark_usd=high_water,
                details={"observed_price_usd": str(price), "trail_price_usd": str(trail)},
            )
            await self.publisher.publish(
                "rme.trailing.updated",
                {"position_id": str(position.id), "event_type": "triggered"},
                idempotency_key=f"rme.trailing.triggered:{position.id}:{price}",
                correlation_id=correlation_id,
            )
            return True
        return False

    async def _monitor_orders(
        self,
        mode_row: OperationalModeState,
        limits: RiskLimits,
        integrity: dict[str, Any],
        correlation_id: uuid.UUID,
    ) -> int:
        checked = 0
        now = utcnow()
        for order in await self.store.pending_orders():
            age = (now - order.created_at).total_seconds() if order.created_at else 0
            status = order.status
            if age > limits.order_failure_timeout_seconds:
                status = "failed"
            result = evaluate_during_execution(
                mode=mode_row.mode,
                order_status=status,
                observed_slippage_bps=None,
                limits=limits,
                integrity_reliable=bool(integrity.get("market_data_reliable")),
                side=order.side,
            )
            if result.decision != "approve":
                await self.store.record_assessment(
                    proposal_id=order.proposal_id,
                    token_id=order.token_id,
                    position_id=None,
                    order_id=order.id,
                    phase="during",
                    decision=result.decision,
                    reasons=result.as_dict(),
                    limits_snapshot=limits.as_dict(),
                    sized_usd=None,
                )
                if (
                    mode_row.mode == "emergency_suspension"
                    and order.side != "sell"
                    and order.status == "pending"
                ):
                    order.status = "cancelled"
                    from mtip.rme.reservations import release_reservation

                    await release_reservation(
                        self.session, proposal_id=order.proposal_id, reason="order_cancelled"
                    )
                elif status == "failed":
                    if order.status in {"pending", "submitted", "partial"}:
                        order.status = "failed"
                    from mtip.rme.reservations import release_reservation

                    await release_reservation(
                        self.session, proposal_id=order.proposal_id, reason="order_failed"
                    )
            checked += 1
        for order in await self.store.failed_orders():
            result = evaluate_post_execution(
                filled=False,
                expected_price_usd=None,
                fill_price_usd=None,
                limits=limits,
            )
            await self.store.record_assessment(
                proposal_id=order.proposal_id,
                token_id=order.token_id,
                position_id=None,
                order_id=order.id,
                phase="post",
                decision=result.decision,
                reasons=result.as_dict(),
                limits_snapshot=limits.as_dict(),
                sized_usd=None,
            )
            from mtip.rme.reservations import release_reservation

            await release_reservation(
                self.session, proposal_id=order.proposal_id, reason="order_failed"
            )
            checked += 1
        if checked:
            await self.publisher.publish(
                "rme.execution.monitored",
                {"checked": checked},
                idempotency_key=f"rme.execution.monitored:{correlation_id}",
                correlation_id=correlation_id,
            )
        return checked

    async def _cancel_eligible_orders(self) -> int:
        cancelled = 0
        for order in await self.store.pending_orders():
            if order.status != "pending" or order.side == "sell":
                continue
            order.status = "cancelled"
            await release_reservation(
                self.session, proposal_id=order.proposal_id, reason="order_cancelled"
            )
            cancelled += 1
        await self.session.flush()
        return cancelled

    async def _apply_emergency_policy(
        self, mode_row: OperationalModeState, correlation_id: uuid.UUID
    ) -> None:
        if mode_row.emergency_policy != "flatten":
            return
        for position in await self.store.open_positions():
            if position.status != "open":
                continue
            position.status = "closing"
            price = await self.store.latest_price(position.token_id)
            await self._authorize_live_exit(
                position,
                mode_row,
                price if price is not None else Decimal("0"),
                correlation_id,
            )
        await self.session.flush()
        await self.publisher.publish(
            "rme.emergency.positions",
            {
                "policy": "flatten",
                "note": (
                    "positions marked closing; live exits require authorization and confirmation"
                ),
            },
            idempotency_key=f"rme.emergency.positions:{correlation_id}",
            correlation_id=correlation_id,
        )

    async def _cluster_exposure(
        self, token_id: uuid.UUID, snapshot: ExposureSnapshot
    ) -> tuple[Decimal, str]:
        deployer = await self.store.deployer_wallet_id(token_id)
        if deployer is None:
            return Decimal("0"), "unverified"
        cluster_ids = await self.store.cluster_ids_for_wallet(deployer)
        exposure = Decimal("0")
        matched = False
        for position in await self.store.open_positions():
            other_deployer = await self.store.deployer_wallet_id(position.token_id)
            if other_deployer is None:
                continue
            related = other_deployer == deployer
            if not related and cluster_ids:
                other_clusters = await self.store.cluster_ids_for_wallet(other_deployer)
                related = bool(cluster_ids & other_clusters)
            if not related:
                continue
            price = await self.store.latest_price(position.token_id)
            if price is None:
                return Decimal("0"), "unverified"
            exposure += Decimal(position.quantity) * price
            matched = True
        if not matched and snapshot.open_positions == 0:
            return Decimal("0"), "verified"
        return exposure, "verified" if matched or snapshot.open_positions == 0 else "unverified"

    async def _observed_volatility(self, token_id: uuid.UUID) -> Decimal | None:
        from mtip.db.models.market import TokenPerformance
        from mtip.rme.capital import observed_volatility

        prices = (
            await self.session.scalars(
                select(TokenPerformance.price_usd)
                .where(
                    TokenPerformance.token_id == token_id,
                    TokenPerformance.price_usd.is_not(None),
                )
                .order_by(TokenPerformance.observed_at.desc())
                .limit(24)
            )
        ).all()
        ordered = [Decimal(price) for price in reversed(prices) if price is not None]
        return observed_volatility(ordered)

    async def _strategy_exposure(self, strategy_id: uuid.UUID | None) -> Decimal:
        if strategy_id is None:
            return Decimal("0")
        total = Decimal("0")
        for position in await self.store.open_positions():
            if position.strategy_id != strategy_id:
                continue
            price = await self.store.latest_price(position.token_id)
            if price is None:
                continue
            total += Decimal(position.quantity) * price
        return total

    async def _integrity(self) -> dict[str, Any]:
        state = await IntegrityStore(self.redis).load()
        if state is None:
            return {
                "market_data_reliable": False,
                "new_trades_eligible": False,
                "reasons": ["integrity status is unavailable"],
            }
        return state.as_dict()
