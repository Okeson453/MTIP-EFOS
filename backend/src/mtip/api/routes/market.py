"""Read-only market surfaces backed by ingested records."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from mtip.api.deps import db_session
from mtip.dashboard.market import pair_detail, token_detail
from mtip.db.models.chains import Chain
from mtip.db.models.market import LiquidityPool, Token, TokenLaunch, TokenPerformance, TradingPair
from mtip.db.models.wallets import Wallet

router = APIRouter(prefix="/api/v1", tags=["market"])


@router.get("/tokens")
async def list_tokens(
    session: AsyncSession = Depends(db_session),
    chain: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    stmt = select(Token, Chain.slug).join(Chain, Chain.id == Token.chain_id)
    if chain:
        stmt = stmt.where(Chain.slug == chain)
    priced_ids = (
        select(TokenPerformance.token_id)
        .where(TokenPerformance.price_usd.is_not(None))
        .distinct()
        .subquery()
    )
    stmt = (
        stmt.outerjoin(priced_ids, priced_ids.c.token_id == Token.id)
        .order_by(
            priced_ids.c.token_id.is_not(None).desc(),
            Token.updated_at.desc(),
        )
        .limit(limit)
    )
    rows = (await session.execute(stmt)).all()
    token_ids = [token.id for token, _slug in rows]

    async def _latest_metric(column: Any) -> dict[Any, TokenPerformance]:
        latest: dict[Any, TokenPerformance] = {}
        if not token_ids:
            return latest
        metric_rows = (
            await session.scalars(
                select(TokenPerformance)
                .where(TokenPerformance.token_id.in_(token_ids), column.is_not(None))
                .distinct(TokenPerformance.token_id)
                .order_by(TokenPerformance.token_id, TokenPerformance.observed_at.desc())
            )
        ).all()
        for metric_row in metric_rows:
            latest[metric_row.token_id] = metric_row
        return latest

    prices = await _latest_metric(TokenPerformance.price_usd)
    liquidities = await _latest_metric(TokenPerformance.liquidity_usd)
    volumes = await _latest_metric(TokenPerformance.volume_60m_usd)
    tokens = []
    for token, slug in rows:
        price_row = prices.get(token.id)
        liquidity_row = liquidities.get(token.id)
        volume_row = volumes.get(token.id)
        source_row = price_row or liquidity_row or volume_row
        tokens.append(
            {
                "id": str(token.id),
                "chain": slug,
                "address": token.address,
                "symbol": token.symbol,
                "name": token.name,
                "decimals": token.decimals,
                "token_standard": token.token_standard,
                "mint_authority": token.mint_authority,
                "freeze_authority": token.freeze_authority,
                "mint_authority_revoked": token.mint_authority_revoked,
                "freeze_authority_revoked": token.freeze_authority_revoked,
                "first_seen_at": token.first_seen_at.isoformat() if token.first_seen_at else None,
                "price_usd": str(price_row.price_usd) if price_row is not None else None,
                "liquidity_usd": (
                    str(liquidity_row.liquidity_usd) if liquidity_row is not None else None
                ),
                "volume_60m_usd": (
                    str(volume_row.volume_60m_usd) if volume_row is not None else None
                ),
                "performance_source": source_row.source if source_row is not None else None,
                "performance_observed_at": (
                    source_row.observed_at.isoformat() if source_row is not None else None
                ),
            }
        )
    return {
        "tokens": tokens,
        "count": len(tokens),
        "empty_reason": None
        if tokens
        else "No tokens have been ingested yet. The worker writes only live provider data.",
    }


@router.get("/tokens/{address}")
async def get_token(address: str, session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    payload = await token_detail(session, address)
    if payload is None:
        raise HTTPException(status_code=404, detail="token not found")
    return payload


@router.get("/pairs")
async def list_pairs(
    session: AsyncSession = Depends(db_session),
    chain: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    base = aliased(Token)
    quote = aliased(Token)
    stmt = (
        select(TradingPair, Chain.slug, base, quote)
        .join(Chain, Chain.id == TradingPair.chain_id)
        .join(base, base.id == TradingPair.base_token_id)
        .join(quote, quote.id == TradingPair.quote_token_id)
        .order_by(TradingPair.updated_at.desc())
        .limit(limit)
    )
    if chain:
        stmt = stmt.where(Chain.slug == chain)
    rows = (await session.execute(stmt)).all()
    pairs = [
        {
            "id": str(pair.id),
            "chain": slug,
            "pair_address": pair.pair_address,
            "venue": pair.venue,
            "base_symbol": base_token.symbol,
            "base_address": base_token.address,
            "quote_symbol": quote_token.symbol,
            "quote_address": quote_token.address,
            "first_seen_at": pair.first_seen_at.isoformat() if pair.first_seen_at else None,
        }
        for pair, slug, base_token, quote_token in rows
    ]
    return {
        "pairs": pairs,
        "count": len(pairs),
        "empty_reason": None if pairs else "No trading pairs have been ingested yet.",
    }


@router.get("/pairs/{pair_address}")
async def get_pair(
    pair_address: str, session: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    payload = await pair_detail(session, pair_address)
    if payload is None:
        raise HTTPException(status_code=404, detail="pair not found")
    return payload


@router.get("/pools")
async def list_pools(
    session: AsyncSession = Depends(db_session),
    chain: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    token_a = aliased(Token)
    token_b = aliased(Token)
    stmt = (
        select(LiquidityPool, Chain.slug, token_a, token_b)
        .join(Chain, Chain.id == LiquidityPool.chain_id)
        .join(token_a, token_a.id == LiquidityPool.token_a_id)
        .join(token_b, token_b.id == LiquidityPool.token_b_id)
        .order_by(LiquidityPool.updated_at.desc())
        .limit(limit)
    )
    if chain:
        stmt = stmt.where(Chain.slug == chain)
    rows = (await session.execute(stmt)).all()
    pools = [
        {
            "id": str(pool.id),
            "chain": slug,
            "pool_address": pool.pool_address,
            "dex": pool.dex,
            "pool_type": pool.pool_type,
            "token_a": token_a_row.symbol or token_a_row.address,
            "token_b": token_b_row.symbol or token_b_row.address,
            "lp_locked": pool.lp_locked,
            "lp_burned": pool.lp_burned,
        }
        for pool, slug, token_a_row, token_b_row in rows
    ]
    return {
        "pools": pools,
        "count": len(pools),
        "empty_reason": None if pools else "No liquidity pools have been ingested yet.",
    }


@router.get("/launches")
async def list_launches(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    stmt = (
        select(TokenLaunch, Token, Chain.slug, Wallet)
        .join(Token, Token.id == TokenLaunch.token_id)
        .join(Chain, Chain.id == TokenLaunch.chain_id)
        .outerjoin(Wallet, Wallet.id == TokenLaunch.deployer_wallet_id)
        .order_by(TokenLaunch.created_at.desc())
        .limit(limit)
    )
    rows = (await session.execute(stmt)).all()
    launches = [
        {
            "id": str(launch.id),
            "chain": slug,
            "launchpad": launch.launchpad,
            "token_address": token.address,
            "symbol": token.symbol,
            "name": token.name,
            "deployer": wallet.address if wallet else None,
            "launched_at": launch.launched_at.isoformat() if launch.launched_at else None,
            "mint_authority_revoked": token.mint_authority_revoked,
            "freeze_authority_revoked": token.freeze_authority_revoked,
        }
        for launch, token, slug, wallet in rows
    ]
    return {
        "launches": launches,
        "count": len(launches),
        "empty_reason": None if launches else "No launch events have been ingested yet.",
    }
