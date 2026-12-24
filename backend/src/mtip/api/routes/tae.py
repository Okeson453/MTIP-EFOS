"""TAE portfolio, performance, cost, and attribution endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import Principal, db_session, require_principal
from mtip.cache.redis import get_redis
from mtip.config import get_settings
from mtip.events.runtime import get_event_bus
from mtip.ingestion.publisher import IngestionPublisher
from mtip.security.audit import record_audit_event
from mtip.security.rbac import Permission
from mtip.tae.engine import HEARTBEAT_KEY, TaeEngine
from mtip.tae.types import BOOKS, DIMENSIONS, TAE_NOTE

router = APIRouter(prefix="/api/v1/tae", tags=["tae"])


def _engine(session: AsyncSession) -> TaeEngine:
    return TaeEngine(
        get_settings(),
        session,
        IngestionPublisher(get_event_bus(), get_redis(), producer="tae-api"),
        get_redis(),
    )


def _book_or_400(book: str) -> str:
    if book not in BOOKS:
        raise HTTPException(
            status_code=400,
            detail="book must be live, paper, shadow, or simulated",
        )
    return book


@router.get("/status")
async def tae_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    engine = _engine(session)
    live = await engine.compute_book("live")
    paper = await engine.compute_book("paper")
    shadow = await engine.compute_book("shadow")
    simulated = await engine.compute_book("simulated")
    heartbeat = await get_redis().get(HEARTBEAT_KEY)
    return {
        "phase": 11,
        "heartbeat_ok": heartbeat == "ok",
        "books": {
            "live": live,
            "paper": paper,
            "shadow": shadow,
            "simulated": simulated,
        },
        "live_pnl_available": live["pnl"]["realized"]["available"],
        "note": TAE_NOTE,
    }


@router.get("/portfolio")
async def tae_portfolio(
    session: AsyncSession = Depends(db_session),
    book: str = Query(default="live"),
) -> dict[str, Any]:
    payload = await _engine(session).compute_book(_book_or_400(book))
    return payload


@router.get("/performance")
async def tae_performance(
    session: AsyncSession = Depends(db_session),
    book: str = Query(default="live"),
) -> dict[str, Any]:
    payload = await _engine(session).compute_book(_book_or_400(book))
    return {
        "book": payload["book"],
        "result_label": payload["result_label"],
        "live_realized_pnl": payload["live_realized_pnl"],
        "performance": payload["performance"],
        "pnl": payload["pnl"],
        "note": TAE_NOTE,
    }


@router.get("/costs")
async def tae_costs(
    session: AsyncSession = Depends(db_session),
    book: str = Query(default="live"),
) -> dict[str, Any]:
    payload = await _engine(session).compute_book(_book_or_400(book))
    return {
        "book": payload["book"],
        "result_label": payload["result_label"],
        "live_realized_pnl": False,
        "costs": payload["costs"],
        "note": TAE_NOTE,
    }


@router.get("/attribution")
async def tae_attribution(
    session: AsyncSession = Depends(db_session),
    dimension: str = Query(default="strategy"),
    book: str | None = Query(default=None),
) -> dict[str, Any]:
    if dimension not in DIMENSIONS:
        raise HTTPException(
            status_code=400,
            detail="dimension must be strategy, wallet, chain, or agent",
        )
    engine = _engine(session)
    if dimension == "strategy":
        rows = await engine.strategy_attribution()
    elif dimension == "wallet":
        rows = await engine.wallet_attribution()
    elif dimension == "chain":
        rows = await engine.chain_attribution()
    else:
        rows = await engine.agent_attribution()
    if book is not None:
        selected = _book_or_400(book)
        rows = [row for row in rows if row["book"] == selected]
    return {
        "dimension": dimension,
        "rows": rows,
        "count": len(rows),
        "note": TAE_NOTE,
    }


@router.get("/agents")
async def tae_agents(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    rows = await _engine(session).agent_attribution()
    return {"agents": rows, "count": len(rows), "note": TAE_NOTE}


@router.post("/runs")
async def tae_run(
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    engine = _engine(session)
    result = await engine.run_cycle()
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="tae.cycle",
        resource_type="tae_rollup",
        resource_id="default",
        payload={"live_pnl_available": result["summary"]["live_pnl_available"]},
    )
    await session.commit()
    summary = result["summary"]
    if not isinstance(summary, dict):
        raise HTTPException(status_code=500, detail="TAE cycle returned an invalid summary")
    return summary
