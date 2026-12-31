"""HTIS wallet onboarding, reconstruction, rankings, and performance profiles."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import Principal, db_session, require_principal
from mtip.cache.redis import get_redis
from mtip.config import get_settings
from mtip.db.models.chains import Chain
from mtip.db.models.htis import HtisReconstructionJob, WalletWatchlist, WalletWatchlistMember
from mtip.db.models.wallets import Trader, Wallet, WalletPerformance
from mtip.htis.addresses import normalize_solana_address
from mtip.htis.persist import HtisStore
from mtip.htis.types import CLASSIFICATIONS
from mtip.security.rbac import Permission

router = APIRouter(prefix="/api/v1/htis", tags=["htis"])


class WalletRegister(BaseModel):
    address: str = Field(min_length=32, max_length=44)
    label: str | None = Field(default=None, max_length=128)
    tags: list[str] = Field(default_factory=list)
    monitored: bool = True
    chain: str = Field(default="solana", max_length=32)


class WalletImport(BaseModel):
    addresses: list[str] = Field(min_length=1, max_length=200)
    tags: list[str] = Field(default_factory=list)
    monitored: bool = True


class TagUpdate(BaseModel):
    tags: list[str] = Field(default_factory=list, max_length=32)


class MonitorUpdate(BaseModel):
    monitored: bool = True


class WatchlistCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=512)


class WatchlistMemberAdd(BaseModel):
    address: str = Field(min_length=32, max_length=44)


def _perf_payload(row: WalletPerformance | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "window": row.window,
        "as_of": row.as_of.isoformat(),
        "win_rate": str(row.win_rate) if row.win_rate is not None else None,
        "average_roi": str(row.average_roi) if row.average_roi is not None else None,
        "median_roi": str(row.median_roi) if row.median_roi is not None else None,
        "realized_pnl_usd": str(row.realized_pnl_usd) if row.realized_pnl_usd is not None else None,
        "unrealized_pnl_usd": (
            str(row.unrealized_pnl_usd) if row.unrealized_pnl_usd is not None else None
        ),
        "average_winning_trade_usd": (
            str(row.average_winning_trade_usd)
            if row.average_winning_trade_usd is not None
            else None
        ),
        "average_losing_trade_usd": (
            str(row.average_losing_trade_usd) if row.average_losing_trade_usd is not None else None
        ),
        "profit_factor": str(row.profit_factor) if row.profit_factor is not None else None,
        "max_drawdown": str(row.max_drawdown) if row.max_drawdown is not None else None,
        "sharpe_ratio": str(row.sharpe_ratio) if row.sharpe_ratio is not None else None,
        "sortino_ratio": str(row.sortino_ratio) if row.sortino_ratio is not None else None,
        "median_hold_seconds": (
            str(row.median_hold_seconds) if row.median_hold_seconds is not None else None
        ),
        "early_entry_accuracy": (
            str(row.early_entry_accuracy) if row.early_entry_accuracy is not None else None
        ),
        "exit_efficiency": str(row.exit_efficiency) if row.exit_efficiency is not None else None,
        "consistency_score": (
            str(row.consistency_score) if row.consistency_score is not None else None
        ),
        "trade_count": row.trade_count,
        "includes_unrealized_only": row.includes_unrealized_only,
        "profitable": row.profitable and not row.includes_unrealized_only and row.data_complete,
        "data_complete": row.data_complete,
        "classifications": row.classifications,
        "completeness": row.completeness,
        "activity": row.activity,
    }


def _wallet_payload(
    wallet: Wallet, chain_slug: str, performance: WalletPerformance | None
) -> dict[str, Any]:
    return {
        "id": str(wallet.id),
        "chain": chain_slug,
        "address": wallet.address,
        "label": wallet.label,
        "source": wallet.source,
        "tags": wallet.tags or [],
        "is_monitored": wallet.is_monitored,
        "reconstruction_status": wallet.reconstruction_status,
        "last_reconstructed_at": (
            wallet.last_reconstructed_at.isoformat() if wallet.last_reconstructed_at else None
        ),
        "data_complete": wallet.data_complete,
        "classifications": wallet.classifications or [],
        "classification": wallet.classification,
        "performance": _perf_payload(performance),
        "reputation_score": str(wallet.reputation_score)
        if wallet.reputation_score is not None
        else None,
        "fingerprint": wallet.fingerprint or {},
        "identity_attribution": False,
    }


async def _latest_map(
    session: AsyncSession, wallet_ids: list[UUID], window: str
) -> dict[UUID, WalletPerformance]:
    latest: dict[UUID, WalletPerformance] = {}
    if not wallet_ids:
        return latest
    rows = (
        await session.scalars(
            select(WalletPerformance)
            .where(
                WalletPerformance.wallet_id.in_(wallet_ids),
                WalletPerformance.window == window,
            )
            .order_by(WalletPerformance.as_of.desc())
        )
    ).all()
    for row in rows:
        latest.setdefault(row.wallet_id, row)
    return latest


@router.get("/status")
async def htis_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    settings = get_settings()
    redis = get_redis()
    heartbeat_ok = await redis.get("mtip:htis:heartbeat") is not None
    wallet_count = await session.scalar(select(func.count()).select_from(Wallet))
    reconstructed = await session.scalar(
        select(func.count()).select_from(Wallet).where(Wallet.last_reconstructed_at.is_not(None))
    )
    performance_count = await session.scalar(select(func.count()).select_from(WalletPerformance))
    trader_count = await session.scalar(select(func.count()).select_from(Trader))
    profitable = await session.scalar(
        select(func.count())
        .select_from(WalletPerformance)
        .where(
            WalletPerformance.window == "90d",
            WalletPerformance.profitable.is_(True),
            WalletPerformance.includes_unrealized_only.is_(False),
            WalletPerformance.data_complete.is_(True),
        )
    )
    return {
        "phase": 4,
        "enabled": settings.htis_enabled,
        "heartbeat_ok": heartbeat_ok,
        "history_days": settings.htis_history_days,
        "wallets": int(wallet_count or 0),
        "reconstructed": int(reconstructed or 0),
        "performance_rows": int(performance_count or 0),
        "traders": int(trader_count or 0),
        "profitable_realized": int(profitable or 0),
        "classifications": list(CLASSIFICATIONS),
    }


@router.get("/wallets")
async def list_htis_wallets(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
    window: str = Query(default="90d"),
) -> dict[str, Any]:
    if window not in {"7d", "30d", "90d", "lifetime"}:
        raise HTTPException(status_code=400, detail="window must be 7d, 30d, 90d, or lifetime")
    rows = (
        await session.execute(
            select(Wallet, Chain.slug)
            .join(Chain, Chain.id == Wallet.chain_id)
            .order_by(Wallet.last_reconstructed_at.desc().nulls_last(), Wallet.last_seen_at.desc())
            .limit(limit)
        )
    ).all()
    latest = await _latest_map(session, [wallet.id for wallet, _slug in rows], window)
    wallets = [_wallet_payload(wallet, slug, latest.get(wallet.id)) for wallet, slug in rows]
    return {
        "wallets": wallets,
        "count": len(wallets),
        "empty_reason": None if wallets else "No wallets have been discovered or registered yet.",
    }


@router.post("/wallets")
async def register_wallet(
    body: WalletRegister,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    from mtip.chains.capabilities import capabilities_for

    if not capabilities_for(body.chain).wallet_history:
        raise HTTPException(status_code=409, detail=f"wallet_history_unsupported_for_{body.chain}")
    store = HtisStore(session)
    try:
        wallet = await store.register_wallet(
            body.address,
            source="manual",
            label=body.label,
            tags=body.tags,
            monitored=body.monitored,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await store.queue_job(wallet)
    await session.commit()
    return _wallet_payload(wallet, "solana", None)


@router.post("/wallets/import")
async def import_wallets(
    body: WalletImport,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    from mtip.chains.capabilities import capabilities_for

    if not capabilities_for("solana").wallet_history:
        raise HTTPException(status_code=409, detail="wallet_history_unsupported_for_solana")
    store = HtisStore(session)
    imported: list[dict[str, Any]] = []
    rejected: list[dict[str, str]] = []
    for address in body.addresses:
        normalized = normalize_solana_address(address)
        if normalized is None:
            rejected.append({"address": address, "reason": "invalid Solana wallet address"})
            continue
        wallet = await store.register_wallet(
            normalized,
            source="import",
            tags=body.tags,
            monitored=body.monitored,
        )
        await store.queue_job(wallet)
        imported.append({"id": str(wallet.id), "address": wallet.address})
    await session.commit()
    return {"imported": imported, "rejected": rejected, "count": len(imported)}


@router.post("/wallets/{address}/tags")
async def tag_wallet(
    address: str,
    body: TagUpdate,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    store = HtisStore(session)
    wallet = await store.get_wallet(address)
    if wallet is None:
        raise HTTPException(status_code=404, detail="wallet not found")
    await store.set_tags(wallet, body.tags)
    await session.commit()
    return _wallet_payload(wallet, "solana", await store.latest_performance(wallet.id))


@router.post("/wallets/{address}/monitor")
async def monitor_wallet(
    address: str,
    body: MonitorUpdate,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    store = HtisStore(session)
    wallet = await store.get_wallet(address)
    if wallet is None:
        raise HTTPException(status_code=404, detail="wallet not found")
    await store.set_monitored(wallet, body.monitored)
    await session.commit()
    return _wallet_payload(wallet, "solana", await store.latest_performance(wallet.id))


@router.get("/wallets/{address}")
async def wallet_profile(
    address: str,
    session: AsyncSession = Depends(db_session),
    window: str = Query(default="90d"),
) -> dict[str, Any]:
    store = HtisStore(session)
    wallet = await store.get_wallet(address)
    if wallet is None:
        raise HTTPException(status_code=404, detail="wallet not found")
    performance = await store.latest_performance(wallet.id, window=window)
    return _wallet_payload(wallet, "solana", performance)


@router.post("/wallets/{address}/reconstruct")
async def queue_reconstruction(
    address: str,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    store = HtisStore(session)
    wallet = await store.get_wallet(address)
    if wallet is None:
        normalized = normalize_solana_address(address)
        if normalized is None:
            raise HTTPException(status_code=400, detail="invalid Solana wallet address")
        wallet = await store.register_wallet(normalized, source="manual", monitored=True)
    job = await store.queue_job(wallet)
    await session.commit()
    return {"job_id": str(job.id), "wallet_id": str(wallet.id), "status": job.status}


@router.get("/jobs")
async def list_jobs(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    rows = (
        await session.scalars(
            select(HtisReconstructionJob)
            .order_by(HtisReconstructionJob.requested_at.desc())
            .limit(limit)
        )
    ).all()
    return {
        "jobs": [
            {
                "id": str(row.id),
                "wallet_id": str(row.wallet_id),
                "status": row.status,
                "requested_at": row.requested_at.isoformat(),
                "started_at": row.started_at.isoformat() if row.started_at else None,
                "finished_at": row.finished_at.isoformat() if row.finished_at else None,
                "detail": row.detail,
            }
            for row in rows
        ]
    }


@router.get("/watchlists")
async def list_watchlists(
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    stmt = select(WalletWatchlist).order_by(WalletWatchlist.name)
    if "owner" not in principal.roles:
        stmt = stmt.where(
            (WalletWatchlist.owner_user_id == principal.user.id)
            | (WalletWatchlist.owner_user_id.is_(None))
        )
    lists = (await session.scalars(stmt)).all()
    members_by_list: dict[UUID, list[str]] = {watchlist.id: [] for watchlist in lists}
    if lists:
        member_rows = (
            await session.execute(
                select(WalletWatchlistMember.watchlist_id, Wallet.address)
                .join(Wallet, Wallet.id == WalletWatchlistMember.wallet_id)
                .where(
                    WalletWatchlistMember.watchlist_id.in_([watchlist.id for watchlist in lists])
                )
            )
        ).all()
        for watchlist_id, address in member_rows:
            members_by_list.setdefault(watchlist_id, []).append(address)
    payload = [
        {
            "id": str(watchlist.id),
            "name": watchlist.name,
            "description": watchlist.description,
            "wallets": members_by_list.get(watchlist.id, []),
        }
        for watchlist in lists
    ]
    return {"watchlists": payload, "count": len(payload)}


@router.post("/watchlists")
async def create_watchlist(
    body: WatchlistCreate,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    store = HtisStore(session)
    watchlist = await store.create_watchlist(
        body.name, body.description, owner_user_id=principal.user.id
    )
    await session.commit()
    return {"id": str(watchlist.id), "name": watchlist.name, "description": watchlist.description}


@router.post("/watchlists/{watchlist_id}/members")
async def add_watchlist_member(
    watchlist_id: UUID,
    body: WatchlistMemberAdd,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    watchlist = await session.get(WalletWatchlist, watchlist_id)
    if watchlist is None:
        raise HTTPException(status_code=404, detail="watchlist not found")
    if (
        watchlist.owner_user_id is not None
        and watchlist.owner_user_id != principal.user.id
        and "owner" not in principal.roles
    ):
        raise HTTPException(status_code=403, detail="watchlist belongs to another operator")
    store = HtisStore(session)
    try:
        wallet = await store.register_wallet(body.address, source="watchlist", monitored=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await store.add_watchlist_member(watchlist, wallet)
    await session.commit()
    return {"watchlist_id": str(watchlist.id), "address": wallet.address}


@router.get("/rankings")
async def trader_rankings(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
    window: str = Query(default="90d"),
) -> dict[str, Any]:
    if window not in {"7d", "30d", "90d", "lifetime"}:
        raise HTTPException(status_code=400, detail="window must be 7d, 30d, 90d, or lifetime")
    latest_as_of = (
        select(
            WalletPerformance.wallet_id.label("wallet_id"),
            func.max(WalletPerformance.as_of).label("as_of"),
        )
        .where(
            WalletPerformance.window == window,
            WalletPerformance.realized_pnl_usd.is_not(None),
            WalletPerformance.includes_unrealized_only.is_(False),
        )
        .group_by(WalletPerformance.wallet_id)
        .subquery()
    )
    rows = (
        await session.execute(
            select(Wallet, Chain.slug, WalletPerformance)
            .join(Chain, Chain.id == Wallet.chain_id)
            .join(latest_as_of, latest_as_of.c.wallet_id == Wallet.id)
            .join(
                WalletPerformance,
                (WalletPerformance.wallet_id == Wallet.id)
                & (WalletPerformance.window == window)
                & (WalletPerformance.as_of == latest_as_of.c.as_of),
            )
            .order_by(WalletPerformance.realized_pnl_usd.desc())
            .limit(limit)
        )
    ).all()
    rankings = []
    for index, (wallet, slug, performance) in enumerate(rows, start=1):
        rankings.append(
            {
                "rank": index,
                **_wallet_payload(wallet, slug, performance),
            }
        )
    return {
        "rankings": rankings,
        "count": len(rankings),
        "window": window,
        "empty_reason": None
        if rankings
        else "No reconstructed realized PnL is available. Rankings never use unrealized gains.",
    }


@router.get("/smart-money")
async def smart_money(
    session: AsyncSession = Depends(db_session),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    data = await trader_rankings(session=session, limit=200, window="90d")
    qualified = []
    for row in data["rankings"]:
        performance = row.get("performance") or {}
        classifications = row.get("classifications") or []
        if (
            performance.get("profitable") is True
            and performance.get("data_complete") is True
            and not performance.get("includes_unrealized_only")
            and ("smart_money" in classifications or "consistently_profitable" in classifications)
        ):
            qualified.append(row)
        if len(qualified) >= limit:
            break
    return {
        "wallets": qualified,
        "count": len(qualified),
        "empty_reason": None
        if qualified
        else (
            "No wallets currently qualify as profitable from complete, realized, fee-aware "
            "reconstruction. Unrealized gains and incomplete history never qualify a wallet."
        ),
    }
