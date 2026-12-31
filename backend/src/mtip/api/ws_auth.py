"""Authenticate WebSocket handshakes before accepting subscriptions."""

from __future__ import annotations

from fastapi import WebSocket

from mtip.api.deps import authenticate_websocket_token
from mtip.config import get_settings
from mtip.db.session import get_session_factory
from mtip.security.rbac import Permission, has_permission

WS_POLICY_VIOLATION = 1008


def websocket_token(websocket: WebSocket) -> tuple[str | None, str | None]:
    settings = get_settings()
    header = websocket.headers.get("authorization") or websocket.headers.get("Authorization")
    if header and header.lower().startswith("bearer "):
        return header.split(" ", 1)[1], None
    protocol = websocket.headers.get("sec-websocket-protocol") or ""
    for part in protocol.split(","):
        candidate = part.strip()
        if candidate.startswith("mtip."):
            return candidate[5:], candidate
    cookie = websocket.cookies.get("mtip_session")
    if cookie:
        return cookie, None
    query_token = websocket.query_params.get("token")
    if query_token and settings.environment != "production":
        return query_token, None
    return None, None


async def accept_authenticated(websocket: WebSocket) -> bool:
    token, protocol = websocket_token(websocket)
    factory = get_session_factory()
    async with factory() as session:
        principal = await authenticate_websocket_token(session, get_settings(), token)
    if principal is None:
        await websocket.close(code=WS_POLICY_VIOLATION)
        return False
    if not (
        has_permission(principal.roles, Permission.TRADING_READ)
        or has_permission(principal.roles, Permission.SYSTEM_READ)
    ):
        await websocket.close(code=WS_POLICY_VIOLATION)
        return False
    if protocol:
        await websocket.accept(subprotocol=protocol)
    else:
        await websocket.accept()
    return True
