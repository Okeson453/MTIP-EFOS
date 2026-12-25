"""Dashboard aggregation and live terminal WebSocket."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import db_session
from mtip.api.ws_auth import accept_authenticated
from mtip.dashboard.snapshot import collect_dashboard_snapshot
from mtip.db.session import get_session_factory

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


@router.get("/status")
async def dashboard_status(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    return await collect_dashboard_snapshot(session)


@router.websocket("/ws")
async def dashboard_ws(websocket: WebSocket) -> None:
    if not await accept_authenticated(websocket):
        return
    delay = 1.0
    try:
        while True:
            factory = get_session_factory()
            try:
                async with factory() as session:
                    payload = await collect_dashboard_snapshot(session)
                await websocket.send_json({"type": "dashboard.snapshot", "data": payload})
                delay = 1.0
            except WebSocketDisconnect:
                raise
            except Exception:  # noqa: BLE001
                await websocket.send_json(
                    {
                        "type": "dashboard.error",
                        "detail": "snapshot_unavailable",
                    }
                )
                delay = min(delay * 2, 15.0)
            await asyncio.sleep(delay if delay > 1.0 else 2.0)
    except WebSocketDisconnect:
        return
