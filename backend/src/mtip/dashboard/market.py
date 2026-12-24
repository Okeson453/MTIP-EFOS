"""Token and pair drill-down payloads from ingested and MCIE records."""

from __future__ import annotations

from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from mtip.db.models.chains import Chain
from mtip.db.models.market import LiquidityPool, Token, TokenLaunch, TokenPerformance, TradingPair
from mtip.db.models.mcie import TokenIntelligenceReport
from mtip.db.models.wallets import Wallet


async def _latest_metrics(session: AsyncSession, token_id: Any) -> dict[str, str | None]:
    async def _latest(column: Any) -> str | None:
        value = await session.scalar(
            select(column)
            .where(TokenPerformance.token_id == token_id, column.is_not(None))
            .order_by(TokenPerformance.observed_at.desc())
            .limit(1)
        )
        return str(value) if value is not None else None

    return {
        "price_usd": await _latest(TokenPerformance.price_usd),
        "liquidity_usd": await _latest(TokenPerformance.liquidity_usd),
        "volume_60m_usd": await _latest(TokenPerformance.volume_60m_usd),
        "market_cap_usd": await _latest(TokenPerformance.market_cap_usd),
    }


def _security_payload(
    report: TokenIntelligenceReport | None, token: Token, chain_slug: str
) -> dict[str, Any] | None:
    if report is None:
        return None
    return {
        "id": str(report.id),
        "token_id": str(token.id),
        "chain": chain_slug,
        "address": token.address,
        "symbol": token.symbol,
        "name": token.name,
        "verdict": report.verdict,
        "risk_classification": report.risk_classification,
        "assessed_at": report.assessed_at.isoformat(),
        "holder_distribution": report.holder_distribution,
        "security_assessment": report.security_assessment,
        "screening": report.screening,
        "discovery": report.discovery,
        "opportunity_score": (
            str(report.opportunity_score) if report.opportunity_score is not None else None
        ),
        "opportunity_status": report.opportunity_status,
        "opportunity_detail": report.opportunity_detail,
    }


async def token_detail(session: AsyncSession, address: str) -> dict[str, Any] | None:
    row = (
        await session.execute(
            select(Token, Chain.slug)
            .join(Chain, Chain.id == Token.chain_id)
            .where(Token.address == address)
            .order_by(Chain.is_production_priority.desc(), Token.updated_at.desc())
            .limit(1)
        )
    ).first()
    if row is None:
        return None
    token, slug = row
    report = await session.scalar(
        select(TokenIntelligenceReport).where(TokenIntelligenceReport.token_id == token.id)
    )
    launch_row = (
        await session.execute(
            select(TokenLaunch, Wallet)
            .outerjoin(Wallet, Wallet.id == TokenLaunch.deployer_wallet_id)
            .where(TokenLaunch.token_id == token.id)
        )
    ).first()
    base = aliased(Token)
    quote = aliased(Token)
    pair_rows = (
        await session.execute(
            select(TradingPair, base, quote)
            .join(base, base.id == TradingPair.base_token_id)
            .join(quote, quote.id == TradingPair.quote_token_id)
            .where(
                or_(
                    TradingPair.base_token_id == token.id,
                    TradingPair.quote_token_id == token.id,
                )
            )
            .order_by(TradingPair.updated_at.desc())
            .limit(50)
        )
    ).all()
    metrics = await _latest_metrics(session, token.id)
    launch = None
    if launch_row is not None:
        launch_model, wallet = launch_row
        launch = {
            "launchpad": launch_model.launchpad,
            "deployer": wallet.address if wallet else None,
            "launched_at": (
                launch_model.launched_at.isoformat() if launch_model.launched_at else None
            ),
            "bundled_launch": launch_model.bundled_launch,
        }
    security = _security_payload(report, token, slug)
    return {
        "id": str(token.id),
        "chain": slug,
        "address": token.address,
        "symbol": token.symbol,
        "name": token.name,
        "decimals": token.decimals,
        "mint_authority_revoked": token.mint_authority_revoked,
        "freeze_authority_revoked": token.freeze_authority_revoked,
        "price_usd": metrics["price_usd"],
        "liquidity_usd": metrics["liquidity_usd"],
        "volume_60m_usd": metrics["volume_60m_usd"],
        "market_cap_usd": metrics["market_cap_usd"],
        "price_state": "sampled" if metrics["price_usd"] is not None else "unavailable",
        "security": security,
        "verdict": security["verdict"] if security else "unverified",
        "launch": launch,
        "pairs": [
            {
                "id": str(pair.id),
                "pair_address": pair.pair_address,
                "venue": pair.venue,
                "base_address": base_token.address,
                "quote_address": quote_token.address,
                "base_symbol": base_token.symbol,
                "quote_symbol": quote_token.symbol,
            }
            for pair, base_token, quote_token in pair_rows
        ],
        "note": ("Missing prices stay unavailable. Unverified security checks never become PASS."),
    }


async def pair_detail(session: AsyncSession, pair_address: str) -> dict[str, Any] | None:
    base = aliased(Token)
    quote = aliased(Token)
    row = (
        await session.execute(
            select(TradingPair, Chain.slug, base, quote)
            .join(Chain, Chain.id == TradingPair.chain_id)
            .join(base, base.id == TradingPair.base_token_id)
            .join(quote, quote.id == TradingPair.quote_token_id)
            .where(TradingPair.pair_address == pair_address)
            .order_by(Chain.is_production_priority.desc())
            .limit(1)
        )
    ).first()
    if row is None:
        return None
    pair, slug, base_token, quote_token = row
    pool = await session.scalar(
        select(LiquidityPool).where(LiquidityPool.trading_pair_id == pair.id).limit(1)
    )
    report = await session.scalar(
        select(TokenIntelligenceReport).where(TokenIntelligenceReport.token_id == base_token.id)
    )
    metrics = await _latest_metrics(session, base_token.id)
    return {
        "id": str(pair.id),
        "chain": slug,
        "pair_address": pair.pair_address,
        "venue": pair.venue,
        "first_seen_at": pair.first_seen_at.isoformat() if pair.first_seen_at else None,
        "base": {
            "address": base_token.address,
            "symbol": base_token.symbol,
            "name": base_token.name,
            "price_usd": metrics["price_usd"],
            "liquidity_usd": metrics["liquidity_usd"],
            "volume_60m_usd": metrics["volume_60m_usd"],
            "verdict": report.verdict if report else "unverified",
        },
        "quote": {
            "address": quote_token.address,
            "symbol": quote_token.symbol,
            "name": quote_token.name,
        },
        "pool": None
        if pool is None
        else {
            "pool_address": pool.pool_address,
            "dex": pool.dex,
            "lp_locked": pool.lp_locked,
            "lp_burned": pool.lp_burned,
        },
        "note": (
            "Pair detail uses ingested records only. Missing prices and unverified "
            "security stay unavailable or unverified."
        ),
    }
