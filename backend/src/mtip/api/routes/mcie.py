"""MCIE scanner, launches, security reports, and screening thresholds."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import Principal, db_session, require_principal
from mtip.cache.redis import get_redis
from mtip.config import get_settings
from mtip.db.models.chains import Chain
from mtip.db.models.market import Token, TokenLaunch, TokenPerformance
from mtip.db.models.mcie import DiscoverySignal, TokenIntelligenceReport
from mtip.db.models.wallets import Wallet
from mtip.mcie.engine import QUOTE_MINTS
from mtip.mcie.persist import McieStore
from mtip.security.rbac import Permission

router = APIRouter(prefix="/api/v1/mcie", tags=["mcie"])


class ScreeningUpdate(BaseModel):
    top10_holder_max_pct: Decimal = Field(gt=0, le=1)
    min_volume_60m_usd: Decimal = Field(ge=0)
    require_mint_revoked: bool = True
    require_freeze_revoked: bool = True
    require_lp_lock_or_burn: bool = True
    require_developer_check: bool = True
    require_bundled_evaluation: bool = True


def _report_payload(
    report: TokenIntelligenceReport,
    token: Token,
    chain_slug: str,
) -> dict[str, Any]:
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
        "market_cap_usd": str(report.market_cap_usd) if report.market_cap_usd is not None else None,
        "fdv_usd": str(report.fdv_usd) if report.fdv_usd is not None else None,
        "liquidity_usd": str(report.liquidity_usd) if report.liquidity_usd is not None else None,
        "volume_60m_usd": (
            str(report.volume_60m_usd) if report.volume_60m_usd is not None else None
        ),
        "price_usd": None,
        "mint_authority_revoked": token.mint_authority_revoked,
        "freeze_authority_revoked": token.freeze_authority_revoked,
        "holder_distribution": report.holder_distribution,
        "security_assessment": report.security_assessment,
        "developer_reputation": report.developer_reputation,
        "screening": report.screening,
        "discovery": report.discovery,
        "wallet_activity": report.wallet_activity,
        "opportunity_score": (
            str(report.opportunity_score) if report.opportunity_score is not None else None
        ),
        "opportunity_status": report.opportunity_status,
        "opportunity_detail": report.opportunity_detail,
        "opportunity_scored_at": (
            report.opportunity_scored_at.isoformat()
            if report.opportunity_scored_at is not None
            else None
        ),
    }


async def _latest_prices(session: AsyncSession, token_ids: list[Any]) -> dict[Any, Any]:
    latest: dict[Any, Any] = {}
    if not token_ids:
        return latest
    rows = (
        await session.execute(
            select(TokenPerformance.token_id, TokenPerformance.price_usd)
            .where(
                TokenPerformance.token_id.in_(token_ids),
                TokenPerformance.price_usd.is_not(None),
            )
            .distinct(TokenPerformance.token_id)
            .order_by(TokenPerformance.token_id, TokenPerformance.observed_at.desc())
        )
    ).all()
    for token_id, price in rows:
        latest[token_id] = price
    return latest


@router.get("/status")
async def mcie_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    settings = get_settings()
    redis = get_redis()
    heartbeat_ok = await redis.get("mtip:mcie:heartbeat") is not None
    report_count = await session.scalar(select(func.count()).select_from(TokenIntelligenceReport))
    signal_count = await session.scalar(select(func.count()).select_from(DiscoverySignal))
    verdicts = (
        await session.execute(
            select(TokenIntelligenceReport.verdict, func.count()).group_by(
                TokenIntelligenceReport.verdict
            )
        )
    ).all()
    store = McieStore(session)
    thresholds = await store.load_thresholds(settings)
    await session.commit()
    return {
        "phase": 3,
        "enabled": settings.mcie_enabled,
        "heartbeat_ok": heartbeat_ok,
        "reports": int(report_count or 0),
        "signals": int(signal_count or 0),
        "verdicts": {row[0]: int(row[1]) for row in verdicts},
        "thresholds": thresholds.as_dict(),
        "providers": {
            "rugcheck": True,
            "goplus": True,
            "solscan": bool(settings.solscan_api_key),
            "bubblemaps": bool(settings.bubblemaps_api_key or settings.bubblemaps_base_url),
        },
    }


@router.get("/scanner")
async def mcie_scanner(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
    chain: str | None = None,
) -> dict[str, Any]:
    if isinstance(chain, str) and chain:
        from mtip.chains.capabilities import capabilities_for

        flags = capabilities_for(chain)
        if not flags.discovery or not flags.security_screening:
            raise HTTPException(
                status_code=409,
                detail=f"security_screening_unsupported_for_{chain}",
            )
    rows = (
        await session.execute(
            select(TokenIntelligenceReport, Token, Chain.slug)
            .join(Token, Token.id == TokenIntelligenceReport.token_id)
            .join(Chain, Chain.id == TokenIntelligenceReport.chain_id)
            .where(Token.address.notin_(QUOTE_MINTS))
            .order_by(TokenIntelligenceReport.assessed_at.desc())
            .limit(limit)
        )
    ).all()
    prices = await _latest_prices(session, [token.id for _report, token, _slug in rows])
    items = []
    for report, token, slug in rows:
        payload = _report_payload(report, token, slug)
        price = prices.get(token.id)
        payload["price_usd"] = str(price) if price is not None else None
        items.append(payload)
    return {
        "tokens": items,
        "count": len(items),
        "empty_reason": None
        if items
        else (
            "No MCIE assessments yet. The worker writes only verified or "
            "explicitly unverified results."
        ),
    }


@router.get("/launches")
async def mcie_launches(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(TokenLaunch, Token, Chain.slug, Wallet, TokenIntelligenceReport)
            .join(Token, Token.id == TokenLaunch.token_id)
            .join(Chain, Chain.id == TokenLaunch.chain_id)
            .outerjoin(Wallet, Wallet.id == TokenLaunch.deployer_wallet_id)
            .outerjoin(
                TokenIntelligenceReport, TokenIntelligenceReport.token_id == TokenLaunch.token_id
            )
            .order_by(TokenLaunch.created_at.desc())
            .limit(limit)
        )
    ).all()
    launches = []
    for launch, token, slug, wallet, report in rows:
        launches.append(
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
                "verdict": report.verdict if report else None,
                "migration": (report.discovery or {}).get("migration") if report else None,
                "volume_60m_usd": (
                    str(report.volume_60m_usd)
                    if report and report.volume_60m_usd is not None
                    else None
                ),
            }
        )
    return {
        "launches": launches,
        "count": len(launches),
        "empty_reason": None if launches else "No launch events have been ingested yet.",
    }


@router.get("/security")
async def mcie_security(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    return await mcie_scanner(session=session, limit=limit)


@router.get("/security/{mint}")
async def mcie_security_mint(
    mint: str,
    session: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    row = (
        await session.execute(
            select(TokenIntelligenceReport, Token, Chain.slug)
            .join(Token, Token.id == TokenIntelligenceReport.token_id)
            .join(Chain, Chain.id == TokenIntelligenceReport.chain_id)
            .where(Token.address == mint)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="no intelligence report for this mint")
    report, token, slug = row
    payload = _report_payload(report, token, slug)
    price = await session.scalar(
        select(TokenPerformance.price_usd)
        .where(
            TokenPerformance.token_id == token.id,
            TokenPerformance.price_usd.is_not(None),
        )
        .order_by(TokenPerformance.observed_at.desc())
        .limit(1)
    )
    payload["price_usd"] = str(price) if price is not None else None
    return payload


@router.get("/screening")
async def get_screening(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    store = McieStore(session)
    thresholds = await store.load_thresholds(get_settings())
    await session.commit()
    return {"profile": "default", "thresholds": thresholds.as_dict()}


@router.put("/screening")
async def put_screening(
    body: ScreeningUpdate,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    store = McieStore(session)
    row = await store.save_thresholds(body.model_dump())
    await session.commit()
    return {
        "profile": row.profile,
        "thresholds": {
            "top10_holder_max_pct": str(row.top10_holder_max_pct),
            "min_volume_60m_usd": str(row.min_volume_60m_usd),
            "require_mint_revoked": row.require_mint_revoked,
            "require_freeze_revoked": row.require_freeze_revoked,
            "require_lp_lock_or_burn": row.require_lp_lock_or_burn,
            "require_developer_check": row.require_developer_check,
            "require_bundled_evaluation": row.require_bundled_evaluation,
        },
    }


@router.get("/signals")
async def mcie_signals(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    rows = (
        await session.scalars(
            select(DiscoverySignal).order_by(DiscoverySignal.observed_at.desc()).limit(limit)
        )
    ).all()
    return {
        "signals": [
            {
                "id": str(row.id),
                "signal_type": row.signal_type,
                "source": row.source,
                "observed_at": row.observed_at.isoformat(),
                "detail": row.detail,
                "severity": row.severity,
            }
            for row in rows
        ]
    }
