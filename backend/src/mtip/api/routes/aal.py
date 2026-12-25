"""AAL alerts, reports, monitoring, audit verification, and live WebSocket."""

from __future__ import annotations

import asyncio
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.aal.audit import verify_audit_chain
from mtip.aal.engine import AalEngine
from mtip.aal.monitor import collect_health
from mtip.aal.persist import AalStore
from mtip.aal.telegram import TelegramSender
from mtip.aal.types import AAL_NOTE, HEARTBEAT_KEY
from mtip.api.deps import Principal, db_session, require_principal
from mtip.api.ws_auth import accept_authenticated
from mtip.cache.redis import get_redis
from mtip.config import get_settings
from mtip.db.models.alerts import AalDeliveryAttempt, AalEvent, AalReport
from mtip.db.models.audit import Notification
from mtip.db.session import get_session_factory
from mtip.events.runtime import get_event_bus
from mtip.ingestion.publisher import IngestionPublisher
from mtip.security.audit import record_audit_event
from mtip.security.rbac import Permission

router = APIRouter(prefix="/api/v1/aal", tags=["aal"])


def _engine(session: AsyncSession) -> AalEngine:
    return AalEngine(
        get_settings(),
        session,
        IngestionPublisher(get_event_bus(), get_redis(), producer="aal-api"),
        get_redis(),
    )


def _alert_payload(row: Notification) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "channel": row.channel,
        "category": row.category,
        "severity": row.severity,
        "title": row.title,
        "body": row.body,
        "status": row.status,
        "source": row.source,
        "result_label": row.result_label,
        "dedupe_key": row.dedupe_key,
        "delivered_at": row.delivered_at.isoformat() if row.delivered_at else None,
        "acknowledged_at": row.acknowledged_at.isoformat() if row.acknowledged_at else None,
        "resolved_at": row.resolved_at.isoformat() if row.resolved_at else None,
        "acknowledged_by": row.acknowledged_by,
        "created_at": row.created_at.isoformat(),
    }


def _event_payload(row: AalEvent) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "occurred_at": row.occurred_at.isoformat(),
        "category": row.category,
        "severity": row.severity,
        "source": row.source,
        "title": row.title,
        "body": row.body,
        "alert_id": str(row.alert_id) if row.alert_id else None,
        "result_label": row.result_label,
        "payload": row.payload,
    }


def _report_payload(row: AalReport) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "kind": row.kind,
        "period_start": row.period_start.isoformat(),
        "period_end": row.period_end.isoformat(),
        "sample_state": row.sample_state,
        "generated_at": row.generated_at.isoformat(),
        "payload": row.payload,
    }


def _attempt_payload(row: AalDeliveryAttempt) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "notification_id": str(row.notification_id),
        "channel": row.channel,
        "status": row.status,
        "attempt_no": row.attempt_no,
        "error": row.error,
        "provider_message_id": row.provider_message_id,
        "attempted_at": row.attempted_at.isoformat(),
        "sent": row.status == "sent" and bool(row.provider_message_id),
    }


async def snapshot(session: AsyncSession) -> dict[str, Any]:
    settings = get_settings()
    store = AalStore(session)
    health = await collect_health(get_redis(), settings)
    counts = await store.alert_counts()
    heartbeat = await get_redis().get(HEARTBEAT_KEY)
    telegram = TelegramSender(settings).status_payload()
    alerts = [_alert_payload(row) for row in await store.list_alerts(limit=200, open_only=True)]
    events = [_event_payload(row) for row in await store.list_events(limit=30)]
    reports = [_report_payload(row) for row in await store.list_reports(limit=10)]
    attempts = [_attempt_payload(row) for row in await store.latest_telegram_attempts(limit=10)]
    return {
        "phase": 12,
        "heartbeat_ok": heartbeat == "ok",
        "counts": counts,
        "health": health,
        "telegram": telegram,
        "alerts": alerts,
        "events": events,
        "reports": reports,
        "telegram_attempts": attempts,
        "note": AAL_NOTE,
        "empty_reason": None
        if alerts
        else "No alerts have been recorded yet. The AAL worker raises alerts from live ledgers.",
    }


@router.get("/status")
async def aal_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    return await snapshot(session)


@router.get("/alerts")
async def aal_alerts(
    session: AsyncSession = Depends(db_session),
    limit: int = 50,
    status: str | None = None,
    category: str | None = None,
) -> dict[str, Any]:
    store = AalStore(session)
    rows = await store.list_alerts(
        limit=max(1, min(limit, 200)),
        status=status,
        category=category,
        open_only=status is None,
    )
    return {
        "alerts": [_alert_payload(row) for row in rows],
        "counts": await store.alert_counts(),
        "empty_reason": None if rows else "No alerts match the current filter.",
    }


@router.get("/events")
async def aal_events(
    session: AsyncSession = Depends(db_session),
    limit: int = 50,
) -> dict[str, Any]:
    rows = await AalStore(session).list_events(limit=max(1, min(limit, 200)))
    return {
        "events": [_event_payload(row) for row in rows],
        "empty_reason": None if rows else "No AAL events have been recorded yet.",
    }


@router.get("/health")
async def aal_health() -> dict[str, Any]:
    health = await collect_health(get_redis(), get_settings())
    heartbeat = await get_redis().get(HEARTBEAT_KEY)
    health["aal_heartbeat_ok"] = heartbeat == "ok"
    return health


@router.get("/reports")
async def aal_reports(
    session: AsyncSession = Depends(db_session),
    kind: str | None = Query(default=None),
    limit: int = 20,
) -> dict[str, Any]:
    if kind is not None and kind not in {"daily_performance", "weekly_strategy"}:
        raise HTTPException(
            status_code=400,
            detail="kind must be daily_performance or weekly_strategy",
        )
    rows = await AalStore(session).list_reports(kind=kind, limit=max(1, min(limit, 50)))
    return {
        "reports": [_report_payload(row) for row in rows],
        "empty_reason": None if rows else "No scheduled reports have been generated yet.",
        "note": AAL_NOTE,
    }


@router.get("/telegram")
async def aal_telegram(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    payload = TelegramSender(get_settings()).status_payload()
    attempts = await AalStore(session).latest_telegram_attempts(limit=20)
    payload["attempts"] = [_attempt_payload(row) for row in attempts]
    payload["sent_receipts"] = [item for item in payload["attempts"] if item["sent"] is True]
    return payload


@router.get("/audit/verify")
async def aal_audit_verify(
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.AUDIT_READ)
    return await verify_audit_chain(session)


@router.post("/alerts/{alert_id}/ack")
async def aal_ack(
    alert_id: UUID,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.TRADING_READ)
    alert = await session.get(Notification, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="alert not found")
    updated = await _engine(session).acknowledge(alert, principal.user.email)
    await session.commit()
    return _alert_payload(updated)


@router.post("/alerts/{alert_id}/resolve")
async def aal_resolve(
    alert_id: UUID,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    alert = await session.get(Notification, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="alert not found")
    updated = await _engine(session).resolve(alert, principal.user.email)
    await session.commit()
    return _alert_payload(updated)


@router.post("/runs")
async def aal_run(
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    result = await _engine(session).run_cycle()
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="aal.cycle",
        resource_type="aal",
        resource_id="default",
        payload={"raised": result["raised"], "open": result["counts"]["open"]},
    )
    await session.commit()
    return result


@router.websocket("/ws")
async def aal_ws(websocket: WebSocket) -> None:
    if not await accept_authenticated(websocket):
        return
    delay = 1.0
    try:
        while True:
            factory = get_session_factory()
            try:
                async with factory() as session:
                    payload = await snapshot(session)
                await websocket.send_json({"type": "aal.snapshot", "data": payload})
                delay = 1.0
            except WebSocketDisconnect:
                raise
            except Exception:  # noqa: BLE001
                await websocket.send_json({"type": "aal.error", "detail": "snapshot_unavailable"})
                delay = min(delay * 2, 15.0)
            await asyncio.sleep(delay if delay > 1.0 else 2.0)
    except WebSocketDisconnect:
        return
