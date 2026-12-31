"""HRE replay, backtests, paper trading, and shadow portfolio endpoints."""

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
from mtip.db.models.market import Token
from mtip.db.models.research import HistoricalBacktest, PaperTrade, ReplayRun
from mtip.events.runtime import get_event_bus
from mtip.hre.coverage import measure_coverage
from mtip.hre.engine import HreEngine
from mtip.hre.persist import HreStore
from mtip.hre.types import BACKTEST_KINDS, SIMULATED_NOTE
from mtip.ingestion.publisher import IngestionPublisher
from mtip.security.audit import record_audit_event
from mtip.security.rbac import Permission
from mtip.validation.paper import run_paper_validation

router = APIRouter(prefix="/api/v1/hre", tags=["hre"])


def _fmt(value: object) -> str | None:
    if value is None:
        return None
    return format(value, "f")


HEARTBEAT_KEY = "mtip:hre:heartbeat"


class LaunchRequest(BaseModel):
    kind: str = Field(default="strategy")
    family: str = Field(default="independent")


def _backtest_payload(row: HistoricalBacktest) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "strategy_id": str(row.strategy_id) if row.strategy_id else None,
        "kind": row.kind,
        "status": row.status,
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "finished_at": row.finished_at.isoformat() if row.finished_at else None,
        "params": row.params,
        "metrics": row.metrics,
        "coverage": row.coverage,
        "look_ahead_guard": row.look_ahead_guard,
        "includes_fees_and_slippage": row.includes_fees_and_slippage,
        "result_label": row.result_label,
        "live_realized_pnl": False,
    }


def _replay_payload(row: ReplayRun) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "status": row.status,
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "finished_at": row.finished_at.isoformat() if row.finished_at else None,
        "coverage": row.coverage,
        "summary": row.summary,
        "result_label": row.result_label,
        "live_realized_pnl": False,
    }


@router.get("/status")
async def hre_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    coverage = await measure_coverage(session)
    store = HreStore(session)
    backtests = int(await session.scalar(select(func.count()).select_from(HistoricalBacktest)) or 0)
    paper_trades = int(await session.scalar(select(func.count()).select_from(PaperTrade)) or 0)
    replays = int(await session.scalar(select(func.count()).select_from(ReplayRun)) or 0)
    account = await store.paper_account()
    shadow = await store.shadow_portfolio()
    heartbeat_ok = await get_redis().get(HEARTBEAT_KEY) is not None
    return {
        "phase": 9,
        "heartbeat_ok": heartbeat_ok,
        "coverage": coverage,
        "counts": {
            "backtests": backtests,
            "paper_trades": paper_trades,
            "replays": replays,
        },
        "paper": {
            "result_label": "paper",
            "live_realized_pnl": False,
            "cash_usd": _fmt(account.cash_usd) if account else None,
            "equity_usd": _fmt(account.equity_usd) if account else None,
            "paper_realized_pnl_usd": _fmt(account.realized_pnl_usd) if account else None,
            "capital_source": account.capital_source if account else "unconfigured",
        },
        "shadow": {
            "result_label": "shadow",
            "live_realized_pnl": False,
            "status": shadow.status if shadow else "idle",
            "qualified_wallets": shadow.qualified_wallets if shadow else 0,
            "simulated_pnl_usd": (
                str(shadow.simulated_pnl_usd)
                if shadow and shadow.simulated_pnl_usd is not None
                else None
            ),
            "detail": shadow.detail if shadow else {},
        },
        "note": SIMULATED_NOTE,
    }


@router.get("/coverage")
async def hre_coverage(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    return await measure_coverage(session)


@router.get("/replays")
async def list_replays(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    rows = await HreStore(session).latest_replays()
    return {
        "replays": [_replay_payload(row) for row in rows],
        "empty_reason": None if rows else "No historical replay runs have been persisted yet.",
        "result_label": "simulated",
    }


@router.get("/backtests")
async def list_backtests(
    session: AsyncSession = Depends(db_session),
    kind: str | None = Query(default=None),
) -> dict[str, Any]:
    rows = await HreStore(session).latest_backtests()
    if kind:
        rows = [row for row in rows if row.kind == kind]
    return {
        "backtests": [_backtest_payload(row) for row in rows],
        "empty_reason": None if rows else "No backtests have been run.",
        "result_label": "simulated",
        "note": SIMULATED_NOTE,
    }


@router.get("/backtests/{backtest_id}")
async def get_backtest(
    backtest_id: UUID,
    session: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    row = await session.get(HistoricalBacktest, backtest_id)
    if row is None:
        raise HTTPException(status_code=404, detail="backtest not found")
    return _backtest_payload(row)


@router.post("/runs")
async def launch_run(
    body: LaunchRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    if body.kind not in {*BACKTEST_KINDS, "replay"}:
        raise HTTPException(status_code=400, detail="unsupported HRE launch kind")
    settings = get_settings()
    engine = HreEngine(
        settings,
        session,
        IngestionPublisher(get_event_bus(), get_redis(), producer="hre"),
        get_redis(),
    )
    result = await engine.launch(kind=body.kind, family=body.family)
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="hre.run.launched",
        resource_type="hre_run",
        resource_id=str(result.id),
        payload={"kind": body.kind, "family": body.family, "result_label": "simulated"},
    )
    await session.commit()
    if isinstance(result, ReplayRun):
        return _replay_payload(result)
    return _backtest_payload(result)


@router.get("/paper")
async def paper_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    store = HreStore(session)
    account = await store.paper_account()
    positions = await store.open_paper_positions()
    trades = await store.paper_trades()
    tokens: dict[UUID, Token] = {}
    for position in positions:
        token = await session.get(Token, position.token_id)
        if token is not None:
            tokens[position.token_id] = token
    return {
        "result_label": "paper",
        "live_realized_pnl": False,
        "account": {
            "cash_usd": _fmt(account.cash_usd) if account else None,
            "equity_usd": _fmt(account.equity_usd) if account else None,
            "paper_realized_pnl_usd": _fmt(account.realized_pnl_usd) if account else None,
            "capital_source": account.capital_source if account else "unconfigured",
            "as_of": account.as_of.isoformat() if account else None,
        },
        "positions": [
            {
                "id": str(row.id),
                "token_id": str(row.token_id),
                "symbol": tokens[row.token_id].symbol if row.token_id in tokens else None,
                "address": tokens[row.token_id].address if row.token_id in tokens else None,
                "quantity": str(row.quantity),
                "avg_entry_price_usd": (
                    str(row.avg_entry_price_usd) if row.avg_entry_price_usd is not None else None
                ),
                "opened_at": row.opened_at.isoformat(),
                "mode": "paper",
                "result_label": "paper",
            }
            for row in positions
        ],
        "trades": [
            {
                "id": str(row.id),
                "token_id": str(row.token_id),
                "side": row.side,
                "status": row.status,
                "quantity": str(row.quantity),
                "simulated_fill_price_usd": (
                    str(row.simulated_fill_price_usd)
                    if row.simulated_fill_price_usd is not None
                    else None
                ),
                "fees_usd": str(row.fees_usd) if row.fees_usd is not None else None,
                "slippage_bps": str(row.slippage_bps) if row.slippage_bps is not None else None,
                "delay_ms": row.delay_ms,
                "failure_reason": row.failure_reason,
                "executed_at": row.executed_at.isoformat(),
                "result_label": row.result_label,
                "live_realized_pnl": False,
            }
            for row in trades
        ],
        "empty_reason": (
            None
            if trades or positions
            else (
                "Paper trading is active. No paper fills are recorded yet. "
                + (
                    "Paper capital is configured. "
                    if account is not None
                    and account.cash_usd is not None
                    and account.capital_source == "owner_configured_paper_capital"
                    else "Unconfigured paper capital blocks new entries. "
                )
                + "Paper PnL is never live profit."
            )
        ),
        "note": SIMULATED_NOTE,
    }


@router.get("/shadow")
async def shadow_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    store = HreStore(session)
    shadow = await store.shadow_portfolio()
    trades = await store.shadow_trades()
    return {
        "result_label": "shadow",
        "live_realized_pnl": False,
        "status": shadow.status if shadow else "idle",
        "qualified_wallets": shadow.qualified_wallets if shadow else 0,
        "cash_usd": _fmt(shadow.cash_usd) if shadow else None,
        "equity_usd": _fmt(shadow.equity_usd) if shadow else None,
        "simulated_pnl_usd": _fmt(shadow.simulated_pnl_usd) if shadow else None,
        "detail": shadow.detail if shadow else {},
        "trades": [
            {
                "id": str(row.id),
                "wallet_id": str(row.wallet_id) if row.wallet_id else None,
                "token_id": str(row.token_id),
                "side": row.side,
                "status": row.status,
                "simulated_fill_price_usd": (
                    str(row.simulated_fill_price_usd)
                    if row.simulated_fill_price_usd is not None
                    else None
                ),
                "observed_at": row.observed_at.isoformat(),
                "reason": row.reason,
                "result_label": "shadow",
            }
            for row in trades
        ],
        "empty_reason": (
            None
            if trades
            else (
                "Shadow portfolio is idle until a wallet qualifies from complete realized "
                "reconstruction. Shadow PnL is never live profit."
            )
        ),
        "note": SIMULATED_NOTE,
    }


@router.post("/paper/runs")
async def launch_paper_cycle(
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.TRADING_EXECUTE)
    settings = get_settings()
    engine = HreEngine(
        settings,
        session,
        IngestionPublisher(get_event_bus(), get_redis(), producer="hre"),
        get_redis(),
    )
    summary = await engine.run_cycle()
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="hre.paper.cycle",
        resource_type="paper_account",
        resource_id="default",
        payload={"result_label": "paper", "live_realized_pnl": False},
    )
    await session.commit()
    return summary


@router.post("/paper/validation")
async def launch_paper_validation(
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.TRADING_EXECUTE)
    settings = get_settings()
    try:
        summary = await run_paper_validation(session, settings, get_redis())
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="hre.paper.validation",
        resource_type="paper_account",
        resource_id="default",
        payload={
            "result_label": "paper",
            "live_realized_pnl": False,
            "live_book_unchanged": summary.get("live_book_unchanged"),
        },
    )
    await session.commit()
    return summary
