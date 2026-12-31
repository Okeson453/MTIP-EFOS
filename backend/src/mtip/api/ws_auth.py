"""Authenticate WebSocket handshakes before accepting subscriptions."""

from __future__ import annotations

from fastapi import WebSocket

from mtip.api.deps import authenticate_websocket_token
from mtip.config import get_settings
from mtip.db.session import get_session_factory

WS_POLICY_VIOLATION = 1008
WS_BEARER_PROTOCOL = "mtip-bearer"


def websocket_token(websocket: WebSocket) -> tuple[str | None, str | None]:
    if websocket.query_params.get("token"):
        return None, None
    header = websocket.headers.get("authorization") or websocket.headers.get("Authorization")
    if header and header.lower().startswith("bearer "):
        return header.split(" ", 1)[1], None
    cookie = websocket.cookies.get("mtip_session")
    if cookie:
        return cookie, None
    protocols = websocket.headers.get("sec-websocket-protocol") or ""
    parts = [part.strip() for part in protocols.split(",") if part.strip()]
    if len(parts) >= 2 and parts[0] == WS_BEARER_PROTOCOL:
        return parts[1], WS_BEARER_PROTOCOL
    return None, None


async def accept_authenticated(websocket: WebSocket) -> bool:
    token, protocol = websocket_token(websocket)
    factory = get_session_factory()
    async with factory() as session:
        principal = await authenticate_websocket_token(session, get_settings(), token)
    if principal is None:
        await websocket.close(code=WS_POLICY_VIOLATION)
        return False
    # Browsers fail the handshake if they offered a subprotocol and the server
    # accepts without selecting one. Cookie or header auth can succeed while the
    # client still offered mtip-bearer.
    offered = websocket.headers.get("sec-websocket-protocol") or ""
    parts = [part.strip() for part in offered.split(",") if part.strip()]
    selected = protocol or (WS_BEARER_PROTOCOL if WS_BEARER_PROTOCOL in parts else None)
    if selected:
        await websocket.accept(subprotocol=selected)
    else:
        await websocket.accept()
    return True
