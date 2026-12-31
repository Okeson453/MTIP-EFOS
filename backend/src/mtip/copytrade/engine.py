"""One copy-trading cycle. Proposals stay pending until independent RME authorization."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.config import Settings
from mtip.copytrade.engines import (
    DEFAULT_MODE,
    classify_source_event,
    classify_wallet_maturity,
    consensus_copy,
    copy_exit_decision,
    detect_position_change,
    entry_price_deviation,
    follower_attribution,
    follower_size,
    intelligent_entry_quality,
    qualify_wallet,
    signal_freshness,
    validate_copy_entry,
)
from mtip.core.time import utcnow
from mtip.db.models.chains import Chain
from mtip.db.models.copytrade import (
    CopyAttribution,
    CopyOrder,
    CopySignal,
    CopyTradingConfig,
    CopyWalletEvent,
    CopyWalletPosition,
    FollowerCopyPosition,
    TrackedCopyWallet,
)
from mtip.db.models.intel import AdversarialAssessment, MomentumForecast
from mtip.db.models.market import Token, TokenPerformance
from mtip.db.models.mcie import TokenIntelligenceReport
from mtip.db.models.momentum import MomentumContinuationAssessment
from mtip.db.models.pumpfun import PumpfunTrade
from mtip.db.models.research import PaperTrade
from mtip.db.models.risk import RiskReservation
from mtip.db.models.trading import Position, TradeProposal
from mtip.db.models.wallets import (
    Wallet,
    WalletCluster,
    WalletClusterMember,
    WalletPerformance,
    WalletRelationship,
)
from mtip.hre.fills import simulate_fill
from mtip.hre.series import priced_bars
from mtip.logging import get_logger
from mtip.momentum.engines import copy_momentum_divergence

logger = get_logger(__name__)


class CopyTradeEngine:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    async def run_cycle(self) -> dict[str, Any]:
        from sqlalchemy import select as sql_select

        from mtip.db.models.risk import OperationalModeState
        from mtip.rme.emergency_scope import copy_trading_suspended

        mode = await self.session.scalar(
            sql_select(OperationalModeState).where(OperationalModeState.profile == "default")
        )
        if copy_trading_suspended(mode):
            return {
                "discovered": 0,
                "qualified": 0,
                "events": 0,
                "signals": 0,
                "proposals": 0,
                "reconciled": 0,
                "exits": 0,
                "live_execution": False,
                "mode": "emergency_suspension",
                "reason": "copy_trading_suspended",
            }
        config = await self._config()
        discovered = await self._discover()
        qualified = await self._qualify()
        monitored = await self._monitor()
        signals = await self._signals(config)
        proposed = await self._propose(config)
        reconciled = await self.reconcile_authorized()
        exits = await self._exits(config)
        await self.session.flush()
        return {
            "discovered": discovered,
            "qualified": qualified,
            "events": monitored,
            "signals": signals,
            "proposals": proposed,
            "reconciled": reconciled,
            "exits": exits,
            "live_execution": False,
            "mode": config.mode,
        }

    async def _config(self) -> CopyTradingConfig:
        row = await self.session.scalar(
            select(CopyTradingConfig).where(CopyTradingConfig.profile == "default")
        )
        if row is None:
            row = CopyTradingConfig(profile="default", enabled=False, mode=DEFAULT_MODE)
            self.session.add(row)
            await self.session.flush()
        return row

    async def _solana_chain(self) -> Chain | None:
        return await self.session.scalar(select(Chain).where(Chain.slug == "solana"))

    async def _discover(self) -> int:
        chain = await self._solana_chain()
        if chain is None:
            return 0
        trades = (
            await self.session.scalars(
                select(PumpfunTrade)
                .where(PumpfunTrade.wallet.is_not(None), PumpfunTrade.status == "confirmed")
                .order_by(PumpfunTrade.block_time.desc())
                .limit(200)
            )
        ).all()
        written = 0
        for trade in trades:
            if not trade.wallet:
                continue
            wallet = await self.session.scalar(
                select(Wallet).where(Wallet.chain_id == chain.id, Wallet.address == trade.wallet)
            )
            if wallet is None:
                wallet = Wallet(
                    chain_id=chain.id,
                    address=trade.wallet,
                    source="pumpfun_trade",
                    first_seen_at=trade.block_time,
                    last_seen_at=trade.block_time,
                )
                self.session.add(wallet)
                await self.session.flush()
                written += 1
            else:
                wallet.last_seen_at = trade.block_time or wallet.last_seen_at
        return written

    async def _qualify(self) -> int:
        wallets = (await self.session.scalars(select(Wallet).limit(200))).all()
        written = 0
        now = utcnow()
        for wallet in wallets:
            perf_90 = await self._perf(wallet.id, "90d")
            perf_7 = await self._perf(wallet.id, "7d")
            priced = int(perf_90.trade_count or 0) if perf_90 is not None else 0
            maturity = classify_wallet_maturity(
                complete=bool(wallet.data_complete)
                and bool(perf_90.data_complete if perf_90 else False),
                priced_trades=priced,
                window_days=90 if perf_90 is not None else None,
            )
            labels = [str(item) for item in (wallet.classifications or [])]
            fees = None
            net = perf_90.realized_pnl_usd if perf_90 is not None else None
            if perf_90 is not None:
                fees_raw = (perf_90.activity or {}).get("fees_usd")
                if fees_raw not in {None, ""}:
                    fees = Decimal(str(fees_raw))
                    if net is not None:
                        net = net - fees
            verdict = qualify_wallet(
                maturity=str(maturity["maturity"]),
                complete=bool(wallet.data_complete)
                and bool(perf_90.data_complete if perf_90 else False),
                realized_pnl_usd=perf_90.realized_pnl_usd if perf_90 is not None else None,
                net_realized_pnl_usd=net,
                win_rate=perf_90.win_rate if perf_90 is not None else None,
                profit_factor=perf_90.profit_factor if perf_90 is not None else None,
                max_drawdown=perf_90.max_drawdown if perf_90 is not None else None,
                trade_count=priced,
                consistency=perf_90.consistency_score if perf_90 is not None else None,
                includes_unrealized_only=bool(perf_90.includes_unrealized_only)
                if perf_90 is not None
                else False,
                manipulation="suspected_coordinated" in labels or "high_risk" in labels,
                insider="insider_associated" in labels,
                follower_delay_penalty=Decimal("0.02"),
            )
            existing = await self.session.scalar(
                select(TrackedCopyWallet).where(TrackedCopyWallet.wallet_id == wallet.id)
            )
            row = existing or TrackedCopyWallet(wallet_id=wallet.id)
            row.maturity = str(maturity["maturity"])
            row.qualification_status = str(verdict["qualification_status"])
            row.reliability_score = (
                Decimal(str(verdict["reliability_score"]))
                if verdict.get("reliability_score")
                else None
            )
            row.confidence = (
                Decimal(str(verdict["confidence"])) if verdict.get("confidence") else None
            )
            row.evidence = {
                "maturity": maturity,
                "qualification": verdict,
                "windows": {
                    "7d": str(perf_7.win_rate) if perf_7 is not None and perf_7.win_rate else None,
                    "90d": str(perf_90.win_rate)
                    if perf_90 is not None and perf_90.win_rate
                    else None,
                },
                "realized_pnl_usd": (
                    str(perf_90.realized_pnl_usd)
                    if perf_90 is not None and perf_90.realized_pnl_usd is not None
                    else None
                ),
                "unrealized_pnl_usd": (
                    str(perf_90.unrealized_pnl_usd)
                    if perf_90 is not None and perf_90.unrealized_pnl_usd is not None
                    else None
                ),
                "fees_usd": str(fees) if fees is not None else None,
                "fabricated": False,
            }
            row.evaluated_at = now
            if existing is None:
                self.session.add(row)
            written += 1
        return written

    async def _perf(self, wallet_id: uuid.UUID, window: str) -> WalletPerformance | None:
        return await self.session.scalar(
            select(WalletPerformance)
            .where(WalletPerformance.wallet_id == wallet_id, WalletPerformance.window == window)
            .order_by(WalletPerformance.as_of.desc())
            .limit(1)
        )

    async def _monitor(self) -> int:
        tracked = (
            await self.session.scalars(
                select(TrackedCopyWallet).where(
                    TrackedCopyWallet.qualification_status.in_(("qualified", "emerging_watch"))
                )
            )
        ).all()
        written = 0
        for tracked_row in tracked:
            wallet = await self.session.get(Wallet, tracked_row.wallet_id)
            if wallet is None:
                continue
            trades = (
                await self.session.scalars(
                    select(PumpfunTrade)
                    .where(PumpfunTrade.wallet == wallet.address)
                    .order_by(PumpfunTrade.block_time.asc())
                    .limit(50)
                )
            ).all()
            for trade in trades:
                key = f"{trade.signature}:{trade.mint}:{trade.wallet}:{trade.side}"
                existing = await self.session.scalar(
                    select(CopyWalletEvent).where(CopyWalletEvent.idempotency_key == key)
                )
                if existing is not None:
                    continue
                classified = classify_source_event(
                    side=trade.side,
                    quote_amount=Decimal(trade.sol_amount_lamports)
                    if trade.sol_amount_lamports is not None
                    else None,
                    token_delta=Decimal(trade.token_amount)
                    if trade.token_amount is not None
                    else None,
                    status=trade.status,
                )
                token = await self.session.scalar(select(Token).where(Token.address == trade.mint))
                event = CopyWalletEvent(
                    idempotency_key=key[:191],
                    wallet_id=wallet.id,
                    token_id=token.id if token is not None else None,
                    signature=trade.signature,
                    event_type=str(classified["event_type"]),
                    genuine_purchase=bool(classified["genuine_purchase"]),
                    source_price_usd=None,
                    evidence={
                        "source": "pumpfun_trade",
                        "classified": classified,
                        "fabricated": False,
                    },
                    observed_at=trade.block_time or utcnow(),
                )
                self.session.add(event)
                if token is not None and trade.token_amount is not None:
                    await self._update_source_position(
                        wallet.id, token.id, trade.side, Decimal(trade.token_amount)
                    )
                written += 1
        return written

    async def _update_source_position(
        self, wallet_id: uuid.UUID, token_id: uuid.UUID, side: str, quantity: Decimal
    ) -> None:
        row = await self.session.scalar(
            select(CopyWalletPosition).where(
                CopyWalletPosition.wallet_id == wallet_id,
                CopyWalletPosition.token_id == token_id,
            )
        )
        previous = Decimal(row.quantity) if row is not None else Decimal("0")
        current = previous + quantity if side == "buy" else max(previous - quantity, Decimal("0"))
        change = detect_position_change(previous_qty=previous, current_qty=current)
        if row is None:
            row = CopyWalletPosition(
                wallet_id=wallet_id,
                token_id=token_id,
                quantity=current,
                status="open" if current > 0 else "closed",
                observed_at=utcnow(),
            )
            self.session.add(row)
        else:
            row.quantity = current
            row.status = "open" if current > 0 else "closed"
            row.observed_at = utcnow()
        _ = change

    async def _signals(self, config: CopyTradingConfig) -> int:
        events = (
            await self.session.scalars(
                select(CopyWalletEvent)
                .where(CopyWalletEvent.genuine_purchase.is_(True))
                .order_by(CopyWalletEvent.observed_at.desc())
                .limit(80)
            )
        ).all()
        written = 0
        for event in events:
            if event.token_id is None:
                continue
            key = f"signal:{config.mode}:{event.idempotency_key}"
            existing = await self.session.scalar(
                select(CopySignal).where(CopySignal.idempotency_key == key)
            )
            if existing is not None:
                continue
            tracked = await self.session.scalar(
                select(TrackedCopyWallet).where(TrackedCopyWallet.wallet_id == event.wallet_id)
            )
            evidence: dict[str, Any] = {
                "qualification_status": tracked.qualification_status if tracked else None,
                "mode": config.mode,
            }
            status = "observed"
            reasons: list[str] = []
            if config.mode == "consensus":
                consensus = await self._consensus_for(event.token_id)
                evidence["consensus"] = consensus
                if not consensus["eligible"]:
                    status = "rejected"
                    reasons.append("false_or_insufficient_consensus")
            self.session.add(
                CopySignal(
                    idempotency_key=key[:191],
                    mode=config.mode,
                    token_id=event.token_id,
                    source_wallet_id=event.wallet_id,
                    source_event_id=event.id,
                    status=status,
                    reasons=reasons,
                    evidence=evidence,
                    observed_at=event.observed_at,
                )
            )
            written += 1
        return written

    async def _consensus_for(self, token_id: uuid.UUID) -> dict[str, Any]:
        events = (
            await self.session.scalars(
                select(CopyWalletEvent).where(
                    CopyWalletEvent.token_id == token_id,
                    CopyWalletEvent.genuine_purchase.is_(True),
                )
            )
        ).all()
        buyers = []
        for event in events:
            tracked = await self.session.scalar(
                select(TrackedCopyWallet).where(TrackedCopyWallet.wallet_id == event.wallet_id)
            )
            wallet = await self.session.get(Wallet, event.wallet_id)
            if tracked is None or tracked.qualification_status != "qualified" or wallet is None:
                continue
            buyers.append(
                {
                    "wallet_id": wallet.id,
                    "address": wallet.address,
                    "realized_pnl_usd": (tracked.evidence or {}).get("realized_pnl_usd"),
                }
            )
        relationships = [
            {
                "source_wallet_id": row.source_wallet_id,
                "target_wallet_id": row.target_wallet_id,
                "relationship_type": row.relationship_type,
                "strength": row.strength,
            }
            for row in (await self.session.scalars(select(WalletRelationship))).all()
        ]
        clusters = (await self.session.scalars(select(WalletCluster))).all()
        members = (await self.session.scalars(select(WalletClusterMember))).all()
        cluster_members: dict[uuid.UUID, set[uuid.UUID]] = {row.id: set() for row in clusters}
        for member in members:
            cluster_members.setdefault(member.cluster_id, set()).add(member.wallet_id)
        cluster_meta = {
            row.id: {"cluster_type": row.cluster_type, "confidence": row.confidence}
            for row in clusters
        }
        return consensus_copy(
            token_id=token_id,
            qualified_buyers=buyers,
            relationships=relationships,
            cluster_members=cluster_members,
            cluster_meta=cluster_meta,
            timing_spread_seconds=None,
        )

    async def _propose(self, config: CopyTradingConfig) -> int:
        if not config.enabled:
            return 0
        signals = (
            await self.session.scalars(
                select(CopySignal).where(CopySignal.status == "observed").limit(40)
            )
        ).all()
        written = 0
        now = utcnow()
        reserved = (
            await self.session.scalars(
                select(RiskReservation).where(RiskReservation.status == "active")
            )
        ).all()
        reserved_usd = sum((Decimal(row.notional_usd) for row in reserved), Decimal("0"))
        open_positions = len(
            (await self.session.scalars(select(Position).where(Position.status == "open"))).all()
        )
        for signal in signals:
            existing = await self.session.scalar(
                select(CopyOrder).where(CopyOrder.signal_id == signal.id)
            )
            if existing is not None:
                continue
            token = await self.session.get(Token, signal.token_id)
            report = await self.session.scalar(
                select(TokenIntelligenceReport).where(
                    TokenIntelligenceReport.token_id == signal.token_id
                )
            )
            tracked = None
            if signal.source_wallet_id is not None:
                tracked = await self.session.scalar(
                    select(TrackedCopyWallet).where(
                        TrackedCopyWallet.wallet_id == signal.source_wallet_id
                    )
                )
            freshness = signal_freshness(
                observed_at=signal.observed_at,
                now=now,
                max_age_seconds=config.max_signal_age_seconds,
            )
            perf = await self.session.scalar(
                select(TokenPerformance)
                .where(
                    TokenPerformance.token_id == signal.token_id,
                    TokenPerformance.price_usd.is_not(None),
                )
                .order_by(TokenPerformance.observed_at.desc())
                .limit(1)
            )
            current_price = Decimal(perf.price_usd) if perf is not None and perf.price_usd else None
            source_event = (
                await self.session.get(CopyWalletEvent, signal.source_event_id)
                if signal.source_event_id
                else None
            )
            deviation = entry_price_deviation(
                source_price=source_event.source_price_usd if source_event else current_price,
                follower_price=current_price,
                max_deviation=Decimal(config.max_entry_deviation),
            )
            adversarial = await self.session.scalar(
                select(AdversarialAssessment).where(
                    AdversarialAssessment.token_id == signal.token_id
                )
            )
            holders = None
            if report is not None:
                raw = (report.holder_distribution or {}).get("top10_pct_ex_infra")
                if raw not in {None, ""}:
                    holders = Decimal(str(raw))
            validation = validate_copy_entry(
                mint=token.address if token is not None else None,
                chain="solana",
                mcie_verdict=report.verdict if report is not None else None,
                qualification_status=tracked.qualification_status if tracked else None,
                signal_fresh=bool(freshness["fresh"]),
                buy_quote=current_price,
                sell_quote=current_price,
                liquidity_usd=Decimal(report.liquidity_usd)
                if report is not None and report.liquidity_usd is not None
                else None,
                slippage_bps=50 if current_price is not None else None,
                max_slippage_bps=self.settings.max_slippage_bps,
                price_deviation_allowed=bool(deviation["allowed"]),
                holder_concentration=holders,
                max_holder_concentration=self.settings.screen_top10_holder_max_pct,
                adversarial_high_risk=bool(adversarial.high_risk) if adversarial else None,
                available_capital=self.settings.paper_capital_usd,
                risk_authorized=False,
            )
            reasons = list(validation["reasons"])
            if config.mode == "intelligent":
                forecast = await self.session.scalar(
                    select(MomentumForecast).where(MomentumForecast.token_id == signal.token_id)
                )
                quality = intelligent_entry_quality(
                    momentum_direction=forecast.direction if forecast is not None else None,
                    opportunity_score=report.opportunity_score if report is not None else None,
                    reliability=tracked.reliability_score if tracked is not None else None,
                    adversarial_high_risk=bool(adversarial.high_risk) if adversarial else None,
                )
                if not quality["passed"]:
                    reasons.extend(quality["reasons"])
            sized = follower_size(
                mode=config.sizing_mode,
                capital_usd=self.settings.paper_capital_usd,
                reliability=tracked.reliability_score if tracked is not None else None,
                opportunity_score=report.opportunity_score if report is not None else None,
                liquidity_usd=Decimal(report.liquidity_usd)
                if report is not None and report.liquidity_usd is not None
                else None,
                reserved_usd=reserved_usd,
                requested_usd=config.fixed_allocation_usd,
                max_allocation_pct=Decimal(config.max_allocation_pct),
                open_positions=open_positions,
                max_positions=self.settings.max_concurrent_positions,
            )
            if sized.get("size_usd") is None:
                reasons.append(str(sized.get("reason") or "size_unverified"))
            # Risk authorization is mandatory and is not granted here.
            reasons = [item for item in reasons if item != "risk_authorization_required"]
            order = CopyOrder(
                signal_id=signal.id,
                size_usd=Decimal(str(sized["size_usd"])) if sized.get("size_usd") else None,
                status="rejected" if reasons else "pending_risk",
                result_label="paper",
                reasons=reasons,
                evidence={
                    "freshness": freshness,
                    "deviation": deviation,
                    "validation": validation,
                    "sizing": sized,
                    "risk_authorized": False,
                    "live_execution": False,
                },
            )
            if not reasons and token is not None and order.size_usd is not None:
                proposal = TradeProposal(
                    correlation_id=uuid.uuid4(),
                    token_id=token.id,
                    side="buy",
                    size_usd=order.size_usd,
                    analyst_score=tracked.reliability_score if tracked is not None else None,
                    status="pending_risk",
                    mode="paper",
                )
                self.session.add(proposal)
                await self.session.flush()
                order.proposal_id = proposal.id
                signal.status = "proposed"
            else:
                signal.status = "rejected"
                signal.reasons = reasons
            self.session.add(order)
            written += 1
        return written

    async def reconcile_authorized(self) -> int:
        orders = (
            await self.session.scalars(
                select(CopyOrder).where(CopyOrder.status.in_(("pending_risk", "approved")))
            )
        ).all()
        updated = 0
        for order in orders:
            if order.proposal_id is None:
                continue
            proposal = await self.session.get(TradeProposal, order.proposal_id)
            if proposal is None:
                continue
            if proposal.status == "rejected":
                order.status = "rejected"
                order.reasons = list(order.reasons or []) + ["rme_rejected"]
                updated += 1
            elif proposal.status == "approved" and proposal.mode == "paper":
                filled = await self._paper_fill(order, proposal)
                updated += int(filled)
            elif proposal.status == "approved" and proposal.mode == "live":
                order.status = "blocked_live"
                order.reasons = list(order.reasons or []) + ["live_copy_execution_blocked"]
                updated += 1
        return updated

    async def _paper_fill(self, order: CopyOrder, proposal: TradeProposal) -> bool:
        if order.size_usd is None:
            order.status = "failed"
            order.reasons = list(order.reasons or []) + ["size_unverified"]
            return True
        bars_rows = (
            await self.session.scalars(
                select(TokenPerformance)
                .where(TokenPerformance.token_id == proposal.token_id)
                .order_by(TokenPerformance.observed_at.asc())
            )
        ).all()
        bars = priced_bars(
            [
                {
                    "observed_at": row.observed_at,
                    "price_usd": row.price_usd,
                    "liquidity_usd": row.liquidity_usd,
                    "volume_60m_usd": row.volume_60m_usd,
                }
                for row in bars_rows
            ]
        )
        fill = simulate_fill(
            bars,
            signal_at=proposal.created_at,
            side="buy",
            size_usd=Decimal(order.size_usd),
            max_slippage_bps=self.settings.max_slippage_bps,
        )
        filled = fill.get("status") == "filled"
        trade = PaperTrade(
            token_id=proposal.token_id,
            side="buy",
            mode="paper",
            status="filled" if filled else "failed",
            quantity=Decimal(str(fill.get("quantity") or order.size_usd)),
            simulated_fill_price_usd=fill.get("fill_price_usd"),
            fees_usd=fill.get("fees_usd"),
            slippage_bps=fill.get("slippage_bps"),
            delay_ms=fill.get("delay_ms"),
            failure_reason=None if filled else str(fill.get("failure_reason") or "fill_failed"),
            executed_at=utcnow(),
            market_data_source="copy_paper_observed_fill",
            result_label="paper",
        )
        self.session.add(trade)
        await self.session.flush()
        order.paper_trade_id = trade.id
        if not filled:
            order.status = "failed"
            order.reasons = list(order.reasons or []) + [
                str(fill.get("failure_reason") or "fill_failed")
            ]
            proposal.status = "rejected"
            return True
        order.status = "filled"
        proposal.status = "executed"
        signal = await self.session.get(CopySignal, order.signal_id)
        self.session.add(
            FollowerCopyPosition(
                copy_order_id=order.id,
                token_id=proposal.token_id,
                source_wallet_id=signal.source_wallet_id if signal is not None else None,
                quantity=trade.quantity,
                entry_price_usd=trade.simulated_fill_price_usd,
                status="open",
                result_label="paper",
                opened_at=utcnow(),
            )
        )
        source_event = None
        if signal is not None and signal.source_event_id is not None:
            source_event = await self.session.get(CopyWalletEvent, signal.source_event_id)
        attribution = follower_attribution(
            source_entry=source_event.source_price_usd if source_event is not None else None,
            source_exit=None,
            follower_entry=Decimal(trade.simulated_fill_price_usd)
            if trade.simulated_fill_price_usd is not None
            else None,
            follower_exit=None,
            fees_usd=trade.fees_usd,
            failed_cost_usd=None,
            entry_delay_seconds=int((trade.delay_ms or 0) / 1000),
            exit_delay_seconds=None,
        )
        self.session.add(
            CopyAttribution(
                copy_order_id=order.id,
                source_wallet_id=signal.source_wallet_id if signal is not None else None,
                source_signature=source_event.signature if source_event is not None else None,
                source_entry_price_usd=source_event.source_price_usd
                if source_event is not None
                else None,
                follower_entry_price_usd=trade.simulated_fill_price_usd,
                follower_net_pnl_usd=None,
                evidence={**attribution, "result_label": "paper", "live_realized_pnl": False},
                observed_at=utcnow(),
            )
        )
        return True

    async def _exits(self, config: CopyTradingConfig) -> int:
        positions = (
            await self.session.scalars(
                select(FollowerCopyPosition).where(FollowerCopyPosition.status == "open")
            )
        ).all()
        updated = 0
        for position in positions:
            source_exited = False
            source_partial = False
            if position.source_wallet_id is not None:
                source = await self.session.scalar(
                    select(CopyWalletPosition).where(
                        CopyWalletPosition.wallet_id == position.source_wallet_id,
                        CopyWalletPosition.token_id == position.token_id,
                    )
                )
                if source is not None and source.status == "closed":
                    source_exited = True
                elif source is not None and Decimal(source.quantity) > 0:
                    source_partial = False
            forecast = await self.session.scalar(
                select(MomentumForecast).where(MomentumForecast.token_id == position.token_id)
            )
            continuation = await self.session.scalar(
                select(MomentumContinuationAssessment).where(
                    MomentumContinuationAssessment.token_id == position.token_id
                )
            )
            mt_momentum = forecast.direction if forecast is not None else None
            liquidity_change = None
            emergency = False
            if continuation is not None:
                if continuation.direction:
                    mt_momentum = continuation.direction
                evidence = continuation.evidence or {}
                liquidity = evidence.get("liquidity") or {}
                if liquidity.get("liquidity_change") is not None:
                    liquidity_change = Decimal(str(liquidity["liquidity_change"]))
                emergency = continuation.classification == "CRITICAL_MARKET_FAILURE"
            decision = copy_exit_decision(
                mode=config.mode,
                source_exited=source_exited,
                source_partial=source_partial,
                mt_momentum=mt_momentum,
                liquidity_change=liquidity_change,
                emergency=emergency,
                trailing_triggered=False,
            )
            if continuation is not None:
                decision = {
                    **decision,
                    "momentum_classification": continuation.classification,
                    "momentum_action": continuation.action,
                    "divergence": copy_momentum_divergence(
                        source_exited=source_exited,
                        mt_action=str(continuation.action),
                        source_momentum=None,
                        mt_momentum=continuation.classification,
                    ),
                    "source_decision_assumed_optimal": False,
                }
            if decision["action"] == "hold" and decision.get("continue_monitoring"):
                position.hold_reason = str(decision.get("reason"))
                updated += 1
            elif decision["action"] in {"full_exit", "partial_exit", "emergency_exit"}:
                position.hold_reason = str(decision.get("reason"))
                # Exit remains a recommendation until RME/HRE close the paper book.
                updated += 1
        return updated

    async def snapshot(self) -> dict[str, Any]:
        config = await self._config()
        wallets = (await self.session.scalars(select(TrackedCopyWallet).limit(100))).all()
        signals = (
            await self.session.scalars(
                select(CopySignal).order_by(CopySignal.observed_at.desc()).limit(50)
            )
        ).all()
        orders = (
            await self.session.scalars(
                select(CopyOrder).order_by(CopyOrder.created_at.desc()).limit(50)
            )
        ).all()
        positions = (
            await self.session.scalars(
                select(FollowerCopyPosition)
                .order_by(FollowerCopyPosition.opened_at.desc())
                .limit(50)
            )
        ).all()
        attributions = (await self.session.scalars(select(CopyAttribution).limit(50))).all()
        wallet_rows = []
        for row in wallets:
            wallet = await self.session.get(Wallet, row.wallet_id)
            wallet_rows.append(
                {
                    "wallet_id": str(row.wallet_id),
                    "address": wallet.address if wallet is not None else None,
                    "maturity": row.maturity,
                    "qualification_status": row.qualification_status,
                    "reliability_score": (
                        str(row.reliability_score) if row.reliability_score is not None else None
                    ),
                    "confidence": str(row.confidence) if row.confidence is not None else None,
                    "evidence": row.evidence,
                    "evaluated_at": row.evaluated_at.isoformat() if row.evaluated_at else None,
                }
            )
        return {
            "config": {
                "enabled": config.enabled,
                "mode": config.mode,
                "sizing_mode": config.sizing_mode,
                "max_signal_age_seconds": config.max_signal_age_seconds,
                "max_entry_deviation": str(config.max_entry_deviation),
                "max_allocation_pct": str(config.max_allocation_pct),
            },
            "wallets": wallet_rows,
            "signals": [
                {
                    "id": str(row.id),
                    "mode": row.mode,
                    "token_id": str(row.token_id),
                    "status": row.status,
                    "reasons": row.reasons,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in signals
            ],
            "orders": [
                {
                    "id": str(row.id),
                    "status": row.status,
                    "size_usd": str(row.size_usd) if row.size_usd is not None else None,
                    "result_label": row.result_label,
                    "reasons": row.reasons,
                    "proposal_id": str(row.proposal_id) if row.proposal_id else None,
                }
                for row in orders
            ],
            "positions": [
                {
                    "id": str(row.id),
                    "token_id": str(row.token_id),
                    "status": row.status,
                    "entry_price_usd": (
                        str(row.entry_price_usd) if row.entry_price_usd is not None else None
                    ),
                    "hold_reason": row.hold_reason,
                    "result_label": row.result_label,
                }
                for row in positions
            ],
            "attributions": [
                {
                    "copy_order_id": str(row.copy_order_id),
                    "follower_entry_price_usd": (
                        str(row.follower_entry_price_usd)
                        if row.follower_entry_price_usd is not None
                        else None
                    ),
                    "follower_net_pnl_usd": (
                        str(row.follower_net_pnl_usd)
                        if row.follower_net_pnl_usd is not None
                        else None
                    ),
                    "evidence": row.evidence,
                }
                for row in attributions
            ],
            "live_execution": False,
            "note": (
                "Copy proposals require independent RME authorization. "
                "Paper fills are simulated from observed bars and are never live realized PnL."
            ),
        }
