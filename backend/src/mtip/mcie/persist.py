"""Persist MCIE reports, screening config, holders, and discovery signals."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.chains import Chain
from mtip.db.models.market import Token
from mtip.db.models.mcie import DiscoverySignal, McieScreeningConfig, TokenIntelligenceReport
from mtip.db.models.wallets import TokenHolder, Wallet
from mtip.mcie.screening import ScreeningThresholds


class McieStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def chain(self, slug: str) -> Chain:
        row = await self.session.scalar(select(Chain).where(Chain.slug == slug))
        if row is None:
            raise RuntimeError(f"chain {slug} is not seeded")
        return row

    async def load_thresholds(self, settings: Settings) -> ScreeningThresholds:
        row = await self.session.scalar(
            select(McieScreeningConfig).where(McieScreeningConfig.profile == "default")
        )
        if row is None:
            row = McieScreeningConfig(
                profile="default",
                top10_holder_max_pct=settings.screen_top10_holder_max_pct,
                min_volume_60m_usd=settings.screen_min_volume_60m_usd,
                require_mint_revoked=True,
                require_freeze_revoked=True,
                require_lp_lock_or_burn=True,
                require_developer_check=True,
                require_bundled_evaluation=True,
            )
            self.session.add(row)
            await self.session.flush()
        return ScreeningThresholds(
            top10_holder_max_pct=row.top10_holder_max_pct,
            min_volume_60m_usd=row.min_volume_60m_usd,
            require_mint_revoked=row.require_mint_revoked,
            require_freeze_revoked=row.require_freeze_revoked,
            require_lp_lock_or_burn=row.require_lp_lock_or_burn,
            require_developer_check=row.require_developer_check,
            require_bundled_evaluation=row.require_bundled_evaluation,
        )

    async def save_thresholds(self, values: dict[str, Any]) -> McieScreeningConfig:
        row = await self.session.scalar(
            select(McieScreeningConfig).where(McieScreeningConfig.profile == "default")
        )
        if row is None:
            row = McieScreeningConfig(profile="default", **values)
            self.session.add(row)
        else:
            for key, value in values.items():
                setattr(row, key, value)
        await self.session.flush()
        return row

    async def upsert_report(
        self,
        token: Token,
        *,
        verdict: str,
        market_cap_usd: Decimal | None,
        fdv_usd: Decimal | None,
        liquidity_usd: Decimal | None,
        volume_60m_usd: Decimal | None,
        holder_distribution: dict[str, Any],
        security_assessment: dict[str, Any],
        developer_reputation: dict[str, Any],
        screening: dict[str, Any],
        discovery: dict[str, Any],
        wallet_activity: dict[str, Any],
        risk_classification: str,
    ) -> TokenIntelligenceReport:
        row = await self.session.scalar(
            select(TokenIntelligenceReport).where(TokenIntelligenceReport.token_id == token.id)
        )
        now = utcnow()
        if row is None:
            row = TokenIntelligenceReport(
                token_id=token.id,
                chain_id=token.chain_id,
                assessed_at=now,
                verdict=verdict,
                market_cap_usd=market_cap_usd,
                fdv_usd=fdv_usd,
                liquidity_usd=liquidity_usd,
                volume_60m_usd=volume_60m_usd,
                holder_distribution=holder_distribution,
                security_assessment=security_assessment,
                developer_reputation=developer_reputation,
                screening=screening,
                discovery=discovery,
                wallet_activity=wallet_activity,
                risk_classification=risk_classification,
            )
            self.session.add(row)
        else:
            row.assessed_at = now
            row.verdict = verdict
            row.market_cap_usd = market_cap_usd
            row.fdv_usd = fdv_usd
            row.liquidity_usd = liquidity_usd
            row.volume_60m_usd = volume_60m_usd
            row.holder_distribution = holder_distribution
            row.security_assessment = security_assessment
            row.developer_reputation = developer_reputation
            row.screening = screening
            row.discovery = discovery
            row.wallet_activity = wallet_activity
            row.risk_classification = risk_classification
        await self.session.flush()
        return row

    async def record_signal(
        self,
        *,
        chain_id: uuid.UUID,
        token_id: uuid.UUID | None,
        signal_type: str,
        idempotency_key: str,
        source: str,
        detail: dict[str, Any],
        observed_at: datetime | None = None,
        severity: int = 1,
    ) -> DiscoverySignal | None:
        existing = await self.session.scalar(
            select(DiscoverySignal).where(DiscoverySignal.idempotency_key == idempotency_key)
        )
        if existing is not None:
            return None
        row = DiscoverySignal(
            chain_id=chain_id,
            token_id=token_id,
            signal_type=signal_type,
            idempotency_key=idempotency_key[:128],
            observed_at=observed_at or utcnow(),
            source=source[:64],
            detail=detail,
            severity=severity,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def upsert_holder(
        self,
        token: Token,
        wallet: Wallet,
        *,
        balance: Decimal,
        share: Decimal | None,
        is_infrastructure: bool,
    ) -> TokenHolder:
        row = await self.session.scalar(
            select(TokenHolder).where(
                TokenHolder.token_id == token.id, TokenHolder.wallet_id == wallet.id
            )
        )
        now = utcnow()
        if row is None:
            row = TokenHolder(
                token_id=token.id,
                wallet_id=wallet.id,
                balance=balance,
                share=share,
                as_of=now,
                is_infrastructure=is_infrastructure,
            )
            self.session.add(row)
        else:
            row.balance = balance
            row.share = share
            row.as_of = now
            row.is_infrastructure = is_infrastructure
        await self.session.flush()
        return row
