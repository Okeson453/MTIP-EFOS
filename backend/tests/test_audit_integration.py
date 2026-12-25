"""Integration coverage for default-deny auth, sessions, and capabilities."""

from __future__ import annotations

import os

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from starlette.testclient import TestClient

from authutil import AuthedClient, owner_headers
from mtip.config import get_settings, reset_settings_cache
from mtip.main import create_app

pytestmark = pytest.mark.integration


async def _database_available() -> bool:
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
    finally:
        await engine.dispose()


@pytest.fixture
async def require_stack() -> None:
    reset_settings_cache()
    if os.getenv("MTIP_SKIP_INTEGRATION") == "1":
        pytest.skip("integration disabled")
    if not await _database_available():
        pytest.skip("database is not available")


@pytest.mark.asyncio
async def test_private_routes_and_websockets_require_auth(require_stack: None) -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            for path in (
                "/api/v1/system/status",
                "/api/v1/dashboard/status",
                "/api/v1/rme/status",
                "/api/v1/portfolio",
                "/api/v1/mcie/scanner",
            ):
                denied = await client.get(path)
                assert denied.status_code == 401, path
            headers = await owner_headers(client)
            authed = AuthedClient(client, headers)
            allowed = await authed.get("/api/v1/rme/status")
            assert allowed.status_code == 200
            assert allowed.json()["mode"] == "paper"
            expired = await client.get(
                "/api/v1/rme/status",
                headers={"Authorization": "Bearer expired.token.value"},
            )
            assert expired.status_code == 401
            logout = await authed.post("/api/v1/auth/logout")
            assert logout.status_code == 200
            revoked = await authed.get("/api/v1/rme/status")
            assert revoked.status_code == 401

    from starlette.websockets import WebSocketDisconnect

    with TestClient(app) as sync_client:
        with pytest.raises(WebSocketDisconnect):
            with sync_client.websocket_connect("/api/v1/dashboard/ws"):
                pass
        with pytest.raises(WebSocketDisconnect):
            with sync_client.websocket_connect("/api/v1/aal/ws"):
                pass


@pytest.mark.asyncio
async def test_chain_capabilities_are_exposed_and_enforced(require_stack: None) -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            headers = await owner_headers(client)
            authed = AuthedClient(client, headers)
            chains = await authed.get("/api/v1/chains")
            assert chains.status_code == 200
            rows = {row["slug"]: row for row in chains.json()["chains"]}
            assert rows["solana"]["capabilities"]["signing"] is True
            assert rows["sui"]["capabilities"]["quote"] is False
            quote = await authed.get("/api/v1/mle/quote?chain=sui")
            assert quote.status_code == 200
            assert quote.json()["available"] is False
            assert "unsupported" in str(quote.json().get("reason"))


@pytest.mark.asyncio
async def test_api_key_lifecycle_and_scope_enforcement(require_stack: None) -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            headers = await owner_headers(client)
            created = await client.post(
                "/api/v1/auth/api-keys",
                headers=headers,
                json={"name": "reader", "scopes": ["system:read"], "expires_in_seconds": 3600},
            )
            assert created.status_code == 200, created.text
            raw = created.json()["api_key"]
            key_id = created.json()["id"]
            readable = await client.get("/api/v1/system/status", headers={"X-API-Key": raw})
            assert readable.status_code == 200
            denied = await client.post(
                "/api/v1/auth/api-keys",
                headers={"X-API-Key": raw},
                json={"name": "writer", "scopes": ["config:write"]},
            )
            assert denied.status_code == 403
            listed = await client.get("/api/v1/auth/api-keys", headers=headers)
            assert listed.status_code == 200
            assert any(row["id"] == key_id for row in listed.json()["keys"])
            revoked = await client.post(f"/api/v1/auth/api-keys/{key_id}/revoke", headers=headers)
            assert revoked.status_code == 200
            after = await client.get("/api/v1/system/status", headers={"X-API-Key": raw})
            assert after.status_code == 401
