"""Authenticate WebSocket handshakes before accepting subscriptions."""

from __future__ import annotations

from fastapi import WebSocket

from mtip.api.deps import authenticate_websocket_token
from mtip.config import get_settings
from mtip.db.session import get_session_factory

WS_POLICY_VIOLATION = 1008


def websocket_token(websocket: WebSocket) -> str | None:
    query_token = websocket.query_params.get("token")
    if query_token:
        return query_token
    header = websocket.headers.get("authorization") or websocket.headers.get("Authorization")
    if header and header.lower().startswith("bearer "):
        return header.split(" ", 1)[1]
    cookie = websocket.cookies.get("mtip_session")
    return cookie or None


async def accept_authenticated(websocket: WebSocket) -> bool:
    token = websocket_token(websocket)
    factory = get_session_factory()
    async with factory() as session:
        principal = await authenticate_websocket_token(session, get_settings(), token)
    if principal is None:
        await websocket.close(code=WS_POLICY_VIOLATION)
        return False
    await websocket.accept()
    return True
