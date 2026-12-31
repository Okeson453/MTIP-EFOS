"""Evaluate open positions from executable sell quotes and persist decisions."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.copytrade import (
    CopyTradingConfig,
    CopyWalletPosition,
    FollowerCopyPosition,
    TrackedCopyWallet,
)
from mtip.db.models.intel import (
    AdversarialAssessment,
    MomentumForecast,
    TokenLifecycleAssessment,
    WhaleEvent,
)
from mtip.db.models.market import Token, TokenPerformance
from mtip.db.models.mcie import TokenIntelligenceReport
from mtip.db.models.momentum import MomentumContinuationAssessment
from mtip.db.models.predict import PredictiveSignal
from mtip.db.models.profit import (
    CapitalReleaseEvent,
    ExecutableSellQuote,
    PositionProfitState,
    ProfitCaptureConfig,
    ProfitDecisionEvent,
)
from mtip.db.models.risk import CapitalAllocation
from mtip.db.models.trading import Position
from mtip.momentum.engines import apply_continuation_overlay, monotonic_trail, propose_trail
from mtip.profit.engines import (
    adaptive_trail_pct,
    capital_release,
    copy_divergence,
    decide_profit_action,
    executable_exit_quote,
    net_pnl,
    remaining_after_partial,
    transition_state,
)
from mtip.providers.market import JupiterClient
from mtip.rme.capital import observed_volatility

SOL_MINT = "So11111111111111111111111111111111111111112"
LAMPORTS = Decimal("1000000000")


class ProfitEngine:
    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        jupiter: JupiterClient | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.jupiter = jupiter

    async def run_cycle(self) -> dict[str, Any]:
        config = await self._config()
        quoted = await self._refresh_quotes(config)
        decisions = await self._evaluate_positions(config)
        releases = await self._recycle_confirmed_exits()
        await self.session.flush()
        return {
            "quotes": quoted,
            "decisions": decisions,
            "releases": releases,
            "live_execution": False,
        }

    async def _config(self) -> ProfitCaptureConfig:
        row = await self.session.scalar(
            select(ProfitCaptureConfig).where(ProfitCaptureConfig.profile == "default")
        )
        if row is None:
            row = ProfitCaptureConfig(profile="default")
            self.session.add(row)
            await self.session.flush()
        return row

    async def _refresh_quotes(self, config: ProfitCaptureConfig) -> int:
        positions = (
            await self.session.scalars(
                select(Position).where(Position.status.in_(("open", "closing")))
            )
        ).all()
        written = 0
        now = utcnow()
        sol_usd = await self._sol_usd()
        for position in positions:
            token = await self.session.get(Token, position.token_id)
            proceeds = None
            source = "unavailable"
            evidence: dict[str, Any] = {"fabricated": False}
            if token is not None and self.jupiter is not None and sol_usd is not None:
                raw_amount = self._raw_amount(token, Decimal(position.quantity))
                if raw_amount is not None and raw_amount > 0:
                    quote = await self.jupiter.quote(
                        input_mint=token.address,
                        output_mint=SOL_MINT,
                        amount=raw_amount,
                        slippage_bps=self.settings.max_slippage_bps,
                    )
                    out_amount = None
                    if isinstance(quote, dict):
                        out_amount = quote.get("outAmount") or quote.get("out_amount")
                    if out_amount not in {None, ""}:
                        proceeds = (Decimal(str(out_amount)) / LAMPORTS) * sol_usd
                        source = "jupiter_sell_quote"
                        evidence["out_amount_lamports"] = str(out_amount)
                        evidence["sol_usd"] = str(sol_usd)
            self.session.add(
                ExecutableSellQuote(
                    token_id=position.token_id,
                    quantity=Decimal(position.quantity),
                    proceeds_usd=proceeds,
                    source=source,
                    stale=proceeds is None,
                    evidence=evidence,
                    observed_at=now,
                )
            )
            written += 1
        _ = config
        return written

    async def _sol_usd(self) -> Decimal | None:
        if self.jupiter is None:
            return None
        payload = await self.jupiter.prices([SOL_MINT])
        row = payload.get(SOL_MINT) if isinstance(payload, dict) else None
        if isinstance(row, dict) and row.get("usdPrice") not in {None, ""}:
            return Decimal(str(row["usdPrice"]))
        if isinstance(row, dict) and row.get("price") not in {None, ""}:
            return Decimal(str(row["price"]))
        return None

    def _raw_amount(self, token: Token, quantity: Decimal) -> int | None:
        if token.decimals is None:
            return None
        scaled = quantity * (Decimal(10) ** token.decimals)
        if scaled <= 0:
            return None
        return int(scaled)

    async def _evaluate_positions(self, config: ProfitCaptureConfig) -> int:
        positions = (
            await self.session.scalars(
                select(Position).where(Position.status.in_(("open", "closing")))
            )
        ).all()
        written = 0
        now = utcnow()
        copy_mode = await self.session.scalar(
            select(CopyTradingConfig).where(CopyTradingConfig.profile == "default")
        )
        for position in positions:
            quote_row = await self.session.scalar(
                select(ExecutableSellQuote)
                .where(ExecutableSellQuote.token_id == position.token_id)
                .order_by(ExecutableSellQuote.observed_at.desc())
                .limit(1)
            )
            mark = await self.session.scalar(
                select(TokenPerformance)
                .where(
                    TokenPerformance.token_id == position.token_id,
                    TokenPerformance.price_usd.is_not(None),
                )
                .order_by(TokenPerformance.observed_at.desc())
                .limit(1)
            )
            age = None
            if quote_row is not None:
                age = max(int((now - quote_row.observed_at).total_seconds()), 0)
            quote = executable_exit_quote(
                quantity=Decimal(position.quantity),
                quote_proceeds_usd=Decimal(quote_row.proceeds_usd)
                if quote_row is not None and quote_row.proceeds_usd is not None
                else None,
                quote_age_seconds=age,
                max_age_seconds=config.max_quote_age_seconds,
                mark_price_usd=Decimal(mark.price_usd)
                if mark is not None and mark.price_usd
                else None,
                source=quote_row.source if quote_row is not None else None,
            )
            entry_cost = None
            if position.avg_entry_price_usd is not None:
                entry_cost = Decimal(position.avg_entry_price_usd) * Decimal(position.quantity)
            proceeds = Decimal(quote["proceeds_usd"]) if quote.get("proceeds_usd") else None
            pnl = net_pnl(
                exit_proceeds_usd=proceeds,
                entry_cost_usd=entry_cost,
                entry_fees_usd=Decimal("0"),
                exit_fees_usd=Decimal("0") if proceeds is not None else None,
                priority_fees_usd=Decimal("0"),
                network_costs_usd=Decimal("0"),
                other_costs_usd=Decimal("0"),
                realized=False,
            )
            net_return = None
            if pnl.get("net_pnl_usd") is not None and entry_cost not in {None, Decimal("0")}:
                net_return = Decimal(str(pnl["net_pnl_usd"])) / entry_cost
            bars = await self._prices(position.token_id)
            forecast = await self.session.scalar(
                select(MomentumForecast).where(MomentumForecast.token_id == position.token_id)
            )
            whale = await self.session.scalar(
                select(WhaleEvent)
                .where(
                    WhaleEvent.token_id == position.token_id,
                    WhaleEvent.event_type.in_(("distribution", "distribution_exit")),
                )
                .limit(1)
            )
            accumulation = await self.session.scalar(
                select(WhaleEvent)
                .where(
                    WhaleEvent.token_id == position.token_id,
                    WhaleEvent.event_type == "accumulation",
                )
                .limit(1)
            )
            adversarial = await self.session.scalar(
                select(AdversarialAssessment).where(
                    AdversarialAssessment.token_id == position.token_id
                )
            )
            report = await self.session.scalar(
                select(TokenIntelligenceReport).where(
                    TokenIntelligenceReport.token_id == position.token_id
                )
            )
            lifecycle = await self.session.scalar(
                select(TokenLifecycleAssessment).where(
                    TokenLifecycleAssessment.token_id == position.token_id
                )
            )
            continuation = await self.session.scalar(
                select(MomentumContinuationAssessment).where(
                    MomentumContinuationAssessment.token_id == position.token_id
                )
            )
            continuation_evidence = continuation.evidence if continuation is not None else {}
            structure_state = continuation_evidence.get("structure") or {}
            frames = continuation_evidence.get("timeframes") or {}
            liquidity_state = continuation_evidence.get("liquidity") or {}
            momentum_direction = forecast.direction if forecast is not None else None
            if continuation is not None and continuation.direction:
                momentum_direction = continuation.direction
            trail = adaptive_trail_pct(
                volatility=observed_volatility(bars),
                liquidity_usd=Decimal(mark.liquidity_usd)
                if mark is not None and mark.liquidity_usd is not None
                else None,
                momentum_direction=momentum_direction,
            )
            if continuation is not None:
                proposed = propose_trail(
                    volatility=observed_volatility(bars),
                    classification=continuation.classification,
                    liquidity_status=str(liquidity_state.get("status") or "unverified"),
                    unrealized_return=net_return,
                )
                trail = monotonic_trail(trail, proposed)
            state_row = await self._state(position)
            trail = monotonic_trail(
                Decimal(state_row.trail_pct) if state_row.trail_pct is not None else None,
                trail,
            )
            trail_triggered = False
            if (
                proceeds is not None
                and state_row.high_water_proceeds_usd is not None
                and trail is not None
            ):
                trigger = Decimal(state_row.high_water_proceeds_usd) * (Decimal("1") - trail)
                trail_triggered = proceeds <= trigger
            if proceeds is not None and (
                state_row.high_water_proceeds_usd is None
                or proceeds > Decimal(state_row.high_water_proceeds_usd)
            ):
                state_row.high_water_proceeds_usd = proceeds
            state_row.trail_pct = trail
            hold_seconds = max(int((now - position.opened_at).total_seconds()), 0)
            already_partial = state_row.state == "PARTIALLY_CLOSED"
            volume_acceleration = None
            if frames.get("volume_acceleration") is not None:
                volume_acceleration = Decimal(str(frames["volume_acceleration"]))
            liquidity_change = None
            if liquidity_state.get("liquidity_change") is not None:
                liquidity_change = Decimal(str(liquidity_state["liquidity_change"]))
            decision = decide_profit_action(
                net_return=net_return,
                quote_executable=bool(quote["executable"]),
                momentum_direction=momentum_direction,
                higher_high=structure_state.get("higher_high"),
                higher_low=structure_state.get("higher_low"),
                volume_acceleration=volume_acceleration,
                liquidity_change=liquidity_change,
                whale_distribution=whale is not None,
                whale_accumulation=accumulation is not None,
                adversarial_high_risk=bool(adversarial.high_risk) if adversarial else None,
                security_failed=report is not None and report.verdict == "reject",
                emergency=False,
                hard_risk_limit=False,
                thesis_invalid=lifecycle is not None
                and lifecycle.stage in {"abandoned_or_inactive", "declining", "decline"},
                trail_triggered=trail_triggered,
                already_partial=already_partial,
                hold_seconds=hold_seconds,
                max_duration_seconds=config.strategy_max_duration_seconds,
                partial_fraction=Decimal(config.partial_fraction),
            )
            continuation_fresh = False
            freshness = continuation_evidence.get("freshness") or {}
            bars_freshness = freshness.get("bars") or {}
            if continuation is not None and bars_freshness.get("fresh") is True:
                continuation_fresh = True
            overlay = apply_continuation_overlay(
                profit_action=str(decision["action"]),
                profit_reason=str(decision["reason"]),
                continuation_action=(
                    continuation.action if continuation is not None and continuation_fresh else None
                ),
                continuation_classification=(
                    continuation.classification
                    if continuation is not None and continuation_fresh
                    else None
                ),
                quote_executable=bool(quote["executable"]),
                security_failed=report is not None and report.verdict == "reject",
            )
            if overlay["overlaid"]:
                decision = {
                    **decision,
                    "action": overlay["action"],
                    "reason": overlay["reason"],
                    "momentum_overlay": True,
                }
            phase6 = await self.session.scalar(
                select(PredictiveSignal)
                .where(PredictiveSignal.token_id == position.token_id)
                .order_by(PredictiveSignal.observed_at.desc())
                .limit(1)
            )
            if (
                phase6 is not None
                and phase6.influence_live is False
                and decision["action"] not in {"FULL_EXIT", "EMERGENCY_REVIEW"}
            ):
                mapped = {
                    "HOLD": "HOLD",
                    "HOLD_WITH_INCREASED_MONITORING": "HOLD",
                    "PARTIAL_EXIT_RECOMMENDED": "PARTIAL_EXIT",
                    "TIGHTEN_TRAILING_PROTECTION": "TIGHTEN_TRAILING_PROTECTION",
                    "FULL_EXIT_RECOMMENDED": "FULL_EXIT",
                    "EMERGENCY_REVIEW": "EMERGENCY_REVIEW",
                }.get(phase6.recommendation)
                if mapped in {"FULL_EXIT", "EMERGENCY_REVIEW", "PARTIAL_EXIT"} and bool(
                    quote["executable"]
                ):
                    decision = {
                        **decision,
                        "action": mapped,
                        "reason": f"phase6_{phase6.recommendation.lower()}",
                        "phase6_recommendation": phase6.recommendation,
                        "requires_risk_authorization": True,
                    }
                elif mapped == "TIGHTEN_TRAILING_PROTECTION" and decision["action"] == "HOLD":
                    decision = {
                        **decision,
                        "action": mapped,
                        "reason": "phase6_tighten_trailing_protection",
                        "phase6_recommendation": phase6.recommendation,
                    }
            target = self._target_state(
                state_row.state, str(decision["action"]), bool(quote["executable"])
            )
            moved = transition_state(state_row.state, target)
            if moved["allowed"]:
                state_row.state = str(moved["state"])
            follower = await self.session.scalar(
                select(FollowerCopyPosition).where(
                    FollowerCopyPosition.token_id == position.token_id,
                    FollowerCopyPosition.status == "open",
                )
            )
            divergence = None
            if follower is not None:
                reliability = None
                source_exited = False
                if follower.source_wallet_id is not None:
                    tracked = await self.session.scalar(
                        select(TrackedCopyWallet).where(
                            TrackedCopyWallet.wallet_id == follower.source_wallet_id
                        )
                    )
                    reliability = tracked.reliability_score if tracked is not None else None
                    source = await self.session.scalar(
                        select(CopyWalletPosition).where(
                            CopyWalletPosition.wallet_id == follower.source_wallet_id,
                            CopyWalletPosition.token_id == position.token_id,
                        )
                    )
                    source_exited = source is not None and source.status == "closed"
                divergence = copy_divergence(
                    mode=copy_mode.mode if copy_mode is not None else "intelligent",
                    source_exited=source_exited,
                    mt_action=str(decision["action"]),
                    reliability=reliability,
                )
                if continuation is not None and isinstance(continuation.evidence, dict):
                    divergence = {
                        **divergence,
                        "momentum": continuation.evidence.get("copy_divergence"),
                    }
            state_row.remaining_quantity = Decimal(position.quantity)
            state_row.remaining_cost_usd = entry_cost
            state_row.evidence = {
                "quote": quote,
                "pnl": pnl,
                "decision": decision,
                "copy_divergence": divergence,
                "lifecycle": lifecycle.stage if lifecycle is not None else None,
                "hold_seconds": hold_seconds,
                "mark_price_used_for_pnl": False,
            }
            state_row.observed_at = now
            self.session.add(
                ProfitDecisionEvent(
                    position_id=position.id,
                    action=str(decision["action"]),
                    state=state_row.state,
                    confidence=Decimal(str(decision["confidence"])),
                    evidence=state_row.evidence,
                    observed_at=now,
                )
            )
            written += 1
        return written

    async def _state(self, position: Position) -> PositionProfitState:
        row = await self.session.scalar(
            select(PositionProfitState).where(PositionProfitState.position_id == position.id)
        )
        if row is None:
            row = PositionProfitState(
                position_id=position.id,
                state="OPEN",
                remaining_quantity=Decimal(position.quantity),
                observed_at=utcnow(),
            )
            self.session.add(row)
            await self.session.flush()
        return row

    def _target_state(self, current: str, action: str, executable: bool) -> str:
        if not executable:
            return "RECOVERY_REQUIRED" if current != "RECOVERY_REQUIRED" else current
        if action == "PARTIAL_EXIT":
            return "PARTIAL_EXIT_PENDING"
        if action == "FULL_EXIT":
            return "EXIT_PENDING"
        if action == "TIGHTEN_TRAILING_PROTECTION":
            return "PROFIT_PROTECTION"
        if action == "HOLD" and current in {"OPEN", "PROFIT_EVALUATION", "PARTIALLY_CLOSED"}:
            return "PROFIT_EVALUATION" if current == "OPEN" else current
        return (
            current
            if current in {"OPEN", "PROFIT_EVALUATION", "PROFIT_PROTECTION", "PARTIALLY_CLOSED"}
            else "OPEN"
        )

    async def _prices(self, token_id: Any) -> list[Decimal]:
        rows = (
            await self.session.scalars(
                select(TokenPerformance)
                .where(
                    TokenPerformance.token_id == token_id,
                    TokenPerformance.price_usd.is_not(None),
                )
                .order_by(TokenPerformance.observed_at.asc())
                .limit(24)
            )
        ).all()
        return [Decimal(row.price_usd) for row in rows if row.price_usd is not None]

    async def _recycle_confirmed_exits(self) -> int:
        closed = (
            await self.session.scalars(
                select(Position).where(Position.status == "closed").limit(50)
            )
        ).all()
        written = 0
        for position in closed:
            key = f"release:{position.id}:full"
            existing = await self.session.scalar(
                select(CapitalReleaseEvent).where(CapitalReleaseEvent.idempotency_key == key)
            )
            allocation = await self.session.scalar(
                select(CapitalAllocation).where(CapitalAllocation.position_id == position.id)
            )
            recovered = (
                Decimal(allocation.recovered_usd)
                if allocation is not None and allocation.recovered_usd is not None
                else None
            )
            result = capital_release(
                confirmed_exit=True,
                already_released=existing is not None,
                recovered_usd=recovered,
                partial=False,
            )
            if existing is not None:
                continue
            self.session.add(
                CapitalReleaseEvent(
                    idempotency_key=key,
                    position_id=position.id,
                    released_usd=Decimal(str(result["released_usd"]))
                    if result.get("released_usd")
                    else None,
                    partial=False,
                    confirmed=result.get("reason") is None,
                    evidence=result,
                    observed_at=utcnow(),
                )
            )
            written += 1
        return written

    async def snapshot(self) -> dict[str, Any]:
        config = await self._config()
        states = (await self.session.scalars(select(PositionProfitState).limit(100))).all()
        decisions = (
            await self.session.scalars(
                select(ProfitDecisionEvent)
                .order_by(ProfitDecisionEvent.observed_at.desc())
                .limit(50)
            )
        ).all()
        quotes = (
            await self.session.scalars(
                select(ExecutableSellQuote)
                .order_by(ExecutableSellQuote.observed_at.desc())
                .limit(50)
            )
        ).all()
        releases = (
            await self.session.scalars(
                select(CapitalReleaseEvent)
                .order_by(CapitalReleaseEvent.observed_at.desc())
                .limit(50)
            )
        ).all()
        return {
            "config": {
                "partial_fraction": str(config.partial_fraction),
                "max_quote_age_seconds": config.max_quote_age_seconds,
                "strategy_max_duration_seconds": config.strategy_max_duration_seconds,
            },
            "positions": [
                {
                    "position_id": str(row.position_id),
                    "state": row.state,
                    "remaining_quantity": (
                        str(row.remaining_quantity) if row.remaining_quantity is not None else None
                    ),
                    "remaining_cost_usd": (
                        str(row.remaining_cost_usd) if row.remaining_cost_usd is not None else None
                    ),
                    "trail_pct": str(row.trail_pct) if row.trail_pct is not None else None,
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in states
            ],
            "decisions": [
                {
                    "position_id": str(row.position_id),
                    "action": row.action,
                    "state": row.state,
                    "confidence": str(row.confidence) if row.confidence is not None else None,
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in decisions
            ],
            "quotes": [
                {
                    "token_id": str(row.token_id),
                    "proceeds_usd": str(row.proceeds_usd) if row.proceeds_usd is not None else None,
                    "source": row.source,
                    "stale": row.stale,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in quotes
            ],
            "releases": [
                {
                    "position_id": str(row.position_id),
                    "released_usd": str(row.released_usd) if row.released_usd is not None else None,
                    "confirmed": row.confirmed,
                    "partial": row.partial,
                }
                for row in releases
            ],
            "live_execution": False,
            "note": (
                "Net PnL uses executable sell quotes. Displayed marks are not treated as "
                "realizable proceeds. Paper decisions are not live fills."
            ),
        }

    def partial_preview(
        self, *, quantity: Decimal, fraction: Decimal, entry_cost_usd: Decimal
    ) -> dict[str, Any]:
        sold = (quantity * fraction).quantize(Decimal("0.000000000000000001"))
        return remaining_after_partial(
            quantity=quantity, sold_quantity=sold, entry_cost_usd=entry_cost_usd
        )
