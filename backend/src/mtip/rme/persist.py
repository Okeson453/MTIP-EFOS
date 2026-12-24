"""Persist RME mode, limits, assessments, stops, and authorizations."""

from __future__ import annotations

import secrets
import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.audit import Notification
from mtip.db.models.chains import Chain
from mtip.db.models.infra import ProcessedEvent, SigningKeyRef
from mtip.db.models.market import Token, TokenLaunch, TokenPerformance
from mtip.db.models.mcie import TokenIntelligenceReport
from mtip.db.models.research import PaperTrade
from mtip.db.models.risk import (
    OperationalModeState,
    RiskAssessment,
    RiskAuthorization,
    RiskConfig,
    SigningAttempt,
    StopLossEvent,
    TrailingStopEvent,
)
from mtip.db.models.trading import Order, PortfolioBalance, Position, TradeProposal, TradingStrategy
from mtip.db.models.wallets import WalletClusterMember
from mtip.db.models.wie import WalletTokenLink
from mtip.rme.limits import limits_from_row, limits_from_settings
from mtip.rme.types import AUTHORIZATION_TTL_SECONDS, RiskLimits


class RmeStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def ensure_defaults(self, settings: Settings) -> tuple[OperationalModeState, RiskConfig]:
        mode = await self.session.scalar(
            select(OperationalModeState).where(OperationalModeState.profile == "default")
        )
        if mode is None:
            mode = OperationalModeState(
                profile="default",
                mode="paper",
                emergency_policy="hold",
                reason="default_safe_mode",
            )
            self.session.add(mode)
        config = await self.session.scalar(
            select(RiskConfig).where(RiskConfig.profile == "default")
        )
        if config is None:
            defaults = limits_from_settings(settings)
            config = RiskConfig(
                profile="default",
                max_position_pct=defaults.max_position_pct,
                initial_stop_loss_pct=defaults.initial_stop_loss_pct,
                trailing_activation_pct=defaults.trailing_activation_pct,
                trailing_stop_pct=defaults.trailing_stop_pct,
                max_daily_loss_pct=defaults.max_daily_loss_pct,
                max_drawdown_pct=defaults.max_drawdown_pct,
                max_slippage_bps=defaults.max_slippage_bps,
                max_concurrent_positions=defaults.max_concurrent_positions,
                min_liquidity_usd=defaults.min_liquidity_usd,
                max_chain_exposure_pct=defaults.max_chain_exposure_pct,
                max_cluster_exposure_pct=defaults.max_cluster_exposure_pct,
                max_strategy_exposure_pct=defaults.max_strategy_exposure_pct,
                paper_capital_usd=defaults.paper_capital_usd,
                live_capital_usd=defaults.live_capital_usd,
                emergency_policy=defaults.emergency_policy,
                order_failure_timeout_seconds=defaults.order_failure_timeout_seconds,
            )
            self.session.add(config)
        await self.session.flush()
        return mode, config

    async def load_mode(self) -> OperationalModeState | None:
        return await self.session.scalar(
            select(OperationalModeState).where(OperationalModeState.profile == "default")
        )

    async def load_limits(self, settings: Settings) -> RiskLimits:
        row = await self.session.scalar(select(RiskConfig).where(RiskConfig.profile == "default"))
        if row is None:
            return limits_from_settings(settings)
        return limits_from_row(row)

    async def pending_proposals(self, limit: int = 50) -> list[TradeProposal]:
        rows = (
            await self.session.scalars(
                select(TradeProposal)
                .where(TradeProposal.status == "pending_risk")
                .order_by(TradeProposal.created_at.asc())
                .limit(limit)
            )
        ).all()
        return list(rows)

    async def latest_report(self, token_id: uuid.UUID) -> TokenIntelligenceReport | None:
        return await self.session.scalar(
            select(TokenIntelligenceReport).where(TokenIntelligenceReport.token_id == token_id)
        )

    async def load_token(self, token_id: uuid.UUID) -> Token | None:
        return await self.session.get(Token, token_id)

    async def load_chain(self, chain_id: uuid.UUID) -> Chain | None:
        return await self.session.get(Chain, chain_id)

    async def latest_price(self, token_id: uuid.UUID) -> Decimal | None:
        row = await self.session.scalar(
            select(TokenPerformance)
            .where(
                TokenPerformance.token_id == token_id,
                TokenPerformance.price_usd.is_not(None),
            )
            .order_by(TokenPerformance.observed_at.desc())
            .limit(1)
        )
        if row is None or row.price_usd is None:
            return None
        return Decimal(row.price_usd)

    async def latest_price_for_symbol(
        self, chain_id: uuid.UUID, symbols: tuple[str, ...]
    ) -> Decimal | None:
        wanted = [symbol.upper() for symbol in symbols]
        tokens = (
            await self.session.scalars(
                select(Token).where(
                    Token.chain_id == chain_id,
                    Token.symbol.is_not(None),
                    func.upper(Token.symbol).in_(wanted),
                )
            )
        ).all()
        for token in tokens:
            price = await self.latest_price(token.id)
            if price is not None:
                return price
        return None

    async def open_positions(self, mode: str | None = None) -> list[Position]:
        stmt = select(Position).where(Position.status.in_(("open", "closing")))
        if mode in {"paper", "live"}:
            stmt = stmt.where(Position.mode == mode)
        rows = (await self.session.scalars(stmt)).all()
        return list(rows)

    async def pending_orders(self) -> list[Order]:
        rows = (
            await self.session.scalars(
                select(Order).where(Order.status.in_(("pending", "submitted", "partial")))
            )
        ).all()
        return list(rows)

    async def failed_orders(self) -> list[Order]:
        rows = (await self.session.scalars(select(Order).where(Order.status == "failed"))).all()
        return list(rows)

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

    async def paper_trades_today(self) -> list[PaperTrade]:
        start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        rows = (
            await self.session.scalars(
                select(PaperTrade).where(
                    PaperTrade.executed_at >= start,
                    PaperTrade.status == "filled",
                )
            )
        ).all()
        return list(rows)

    async def filled_paper_trades(self) -> list[PaperTrade]:
        rows = (
            await self.session.scalars(
                select(PaperTrade)
                .where(PaperTrade.status == "filled")
                .order_by(PaperTrade.executed_at.asc(), PaperTrade.id.asc())
            )
        ).all()
        return list(rows)

    async def closed_positions_today(self) -> list[Position]:
        start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        rows = (
            await self.session.scalars(
                select(Position).where(
                    Position.status == "closed",
                    Position.closed_at.is_not(None),
                    Position.closed_at >= start,
                )
            )
        ).all()
        return list(rows)

    async def strategy(self, strategy_id: uuid.UUID | None) -> TradingStrategy | None:
        if strategy_id is None:
            return None
        return await self.session.get(TradingStrategy, strategy_id)

    async def deployer_wallet_id(self, token_id: uuid.UUID) -> uuid.UUID | None:
        launch = await self.session.scalar(
            select(TokenLaunch).where(TokenLaunch.token_id == token_id)
        )
        if launch is not None and launch.deployer_wallet_id is not None:
            return launch.deployer_wallet_id
        link = await self.session.scalar(
            select(WalletTokenLink).where(
                WalletTokenLink.token_id == token_id,
                WalletTokenLink.role == "deployer",
            )
        )
        return link.wallet_id if link is not None else None

    async def cluster_ids_for_wallet(self, wallet_id: uuid.UUID) -> set[uuid.UUID]:
        rows = (
            await self.session.scalars(
                select(WalletClusterMember.cluster_id).where(
                    WalletClusterMember.wallet_id == wallet_id
                )
            )
        ).all()
        return set(rows)

    async def record_assessment(
        self,
        *,
        proposal_id: uuid.UUID | None,
        token_id: uuid.UUID | None,
        position_id: uuid.UUID | None,
        order_id: uuid.UUID | None,
        phase: str,
        decision: str,
        reasons: dict[str, Any],
        limits_snapshot: dict[str, Any],
        sized_usd: Decimal | None,
    ) -> RiskAssessment:
        row = RiskAssessment(
            proposal_id=proposal_id,
            token_id=token_id,
            position_id=position_id,
            order_id=order_id,
            phase=phase,
            decision=decision,
            reasons=reasons,
            limits_snapshot=limits_snapshot,
            sized_usd=sized_usd,
            assessed_at=utcnow(),
            deterministic=True,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def issue_authorization(
        self,
        *,
        proposal_id: uuid.UUID,
        assessment_id: uuid.UUID,
        idempotency_key: str,
    ) -> RiskAuthorization:
        existing = await self.session.scalar(
            select(RiskAuthorization).where(RiskAuthorization.idempotency_key == idempotency_key)
        )
        if existing is not None:
            return existing
        row = RiskAuthorization(
            proposal_id=proposal_id,
            assessment_id=assessment_id,
            token=secrets.token_urlsafe(32),
            idempotency_key=idempotency_key[:128],
            status="issued",
            expires_at=utcnow() + timedelta(seconds=AUTHORIZATION_TTL_SECONDS),
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def load_authorization(self, token: str) -> RiskAuthorization | None:
        return await self.session.scalar(
            select(RiskAuthorization).where(RiskAuthorization.token == token)
        )

    async def record_stop(
        self,
        *,
        position_id: uuid.UUID,
        trigger_price_usd: Decimal | None,
        status: str,
        details: dict[str, Any],
    ) -> StopLossEvent:
        row = StopLossEvent(
            triggered_at=utcnow(),
            position_id=position_id,
            trigger_price_usd=trigger_price_usd,
            status=status,
            details=details,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def record_trailing(
        self,
        *,
        position_id: uuid.UUID,
        event_type: str,
        trail_pct: Decimal | None,
        high_water_mark_usd: Decimal | None,
        details: dict[str, Any],
    ) -> TrailingStopEvent:
        row = TrailingStopEvent(
            occurred_at=utcnow(),
            position_id=position_id,
            event_type=event_type,
            trail_pct=trail_pct,
            high_water_mark_usd=high_water_mark_usd,
            details=details,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def latest_trailing(self, position_id: uuid.UUID) -> TrailingStopEvent | None:
        return await self.session.scalar(
            select(TrailingStopEvent)
            .where(TrailingStopEvent.position_id == position_id)
            .order_by(TrailingStopEvent.occurred_at.desc())
            .limit(1)
        )

    async def latest_stop(self, position_id: uuid.UUID) -> StopLossEvent | None:
        return await self.session.scalar(
            select(StopLossEvent)
            .where(StopLossEvent.position_id == position_id)
            .order_by(StopLossEvent.triggered_at.desc())
            .limit(1)
        )

    async def notify(
        self,
        *,
        title: str,
        body: str,
        severity: str,
        correlation_id: uuid.UUID | None,
    ) -> Notification:
        row = Notification(
            channel="dashboard",
            severity=severity,
            title=title,
            body=body,
            status="pending",
            correlation_id=correlation_id,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def active_trading_keys(self) -> list[SigningKeyRef]:
        rows = (
            await self.session.scalars(
                select(SigningKeyRef).where(
                    SigningKeyRef.purpose == "trading",
                    SigningKeyRef.status == "active",
                )
            )
        ).all()
        return list(rows)

    async def signing_attempt(self, idempotency_key: str) -> SigningAttempt | None:
        return await self.session.scalar(
            select(SigningAttempt).where(SigningAttempt.idempotency_key == idempotency_key)
        )

    async def record_signing_attempt(
        self,
        *,
        authorization_id: uuid.UUID | None,
        chain_slug: str,
        key_id: str,
        payload_hash: str,
        idempotency_key: str,
        nonce: str,
        status: str,
        signature: str | None,
        reason: str | None,
    ) -> SigningAttempt:
        existing = await self.signing_attempt(idempotency_key)
        if existing is not None:
            return existing
        row = SigningAttempt(
            authorization_id=authorization_id,
            chain_slug=chain_slug,
            key_id=key_id,
            payload_hash=payload_hash,
            idempotency_key=idempotency_key[:128],
            nonce=nonce[:128],
            status=status,
            signature=signature,
            reason=reason,
            broadcast=False,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def mark_processed(self, *, idempotency_key: str, event_id: uuid.UUID) -> bool:
        existing = await self.session.get(ProcessedEvent, idempotency_key)
        if existing is not None:
            return False
        self.session.add(
            ProcessedEvent(
                idempotency_key=idempotency_key[:128],
                event_id=event_id,
                consumer="rme",
            )
        )
        await self.session.flush()
        return True

    async def counts(self) -> dict[str, int]:
        assessments = await self.session.scalar(select(func.count()).select_from(RiskAssessment))
        stops = await self.session.scalar(select(func.count()).select_from(StopLossEvent))
        trailing = await self.session.scalar(select(func.count()).select_from(TrailingStopEvent))
        authorizations = await self.session.scalar(
            select(func.count()).select_from(RiskAuthorization)
        )
        attempts = await self.session.scalar(select(func.count()).select_from(SigningAttempt))
        return {
            "assessments": int(assessments or 0),
            "stop_loss_events": int(stops or 0),
            "trailing_stop_events": int(trailing or 0),
            "authorizations": int(authorizations or 0),
            "signing_attempts": int(attempts or 0),
        }
