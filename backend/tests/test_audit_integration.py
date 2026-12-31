"""Integration coverage for default-deny auth, sessions, and capabilities."""

from __future__ import annotations

import os

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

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

    with TestClient(app) as sync_client:
        with pytest.raises(WebSocketDisconnect) as dashboard_closed:
            with sync_client.websocket_connect("/api/v1/dashboard/ws"):
                pass
        assert dashboard_closed.value.code == 1008
        with pytest.raises(WebSocketDisconnect) as aal_closed:
            with sync_client.websocket_connect("/api/v1/aal/ws"):
                pass
        assert aal_closed.value.code == 1008


@pytest.mark.asyncio
async def test_dashboard_websocket_echoes_bearer_subprotocol_for_cookie_session(
    require_stack: None,
) -> None:
    app = create_app()
    settings = get_settings()
    with TestClient(app) as client:
        login = client.post(
            "/api/v1/auth/login",
            json={
                "email": settings.bootstrap_owner_email,
                "password": settings.bootstrap_owner_password.get_secret_value(),
            },
        )
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]
        with client.websocket_connect(
            "/api/v1/dashboard/ws", subprotocols=["mtip-bearer", token]
        ) as websocket:
            assert websocket.accepted_subprotocol == "mtip-bearer"
            payload = websocket.receive_json()
            assert payload["type"] == "dashboard.snapshot"
        with pytest.raises(WebSocketDisconnect) as query_closed:
            with client.websocket_connect(f"/api/v1/dashboard/ws?token={token}"):
                pass
        assert query_closed.value.code == 1008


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
            screened = await authed.get("/api/v1/mcie/scanner?chain=sui")
            assert screened.status_code == 409
            wallet = await authed.post(
                "/api/v1/htis/wallets",
                json={
                    "address": "11111111111111111111111111111111",
                    "chain": "ethereum",
                },
            )
            assert wallet.status_code == 409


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
            short = await client.post(
                "/api/v1/auth/api-keys",
                headers=headers,
                json={"name": "expiring", "scopes": ["system:read"], "expires_in_seconds": 60},
            )
            assert short.status_code == 200, short.text
            short_raw = short.json()["api_key"]
            short_id = short.json()["id"]
            used = await client.get("/api/v1/system/status", headers={"X-API-Key": short_raw})
            assert used.status_code == 200
            listed_keys = await client.get("/api/v1/auth/api-keys", headers=headers)
            match = next(row for row in listed_keys.json()["keys"] if row["id"] == short_id)
            assert match.get("last_used_at")
            from datetime import timedelta
            from uuid import UUID

            from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

            from mtip.core.time import utcnow
            from mtip.db.models.identity import ApiKey

            settings = get_settings()
            engine = create_async_engine(settings.database_url)
            factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
            async with factory() as session:
                row = await session.get(ApiKey, UUID(short_id))
                assert row is not None
                row.expires_at = utcnow() - timedelta(seconds=1)
                await session.commit()
            await engine.dispose()
            expired = await client.get("/api/v1/system/status", headers={"X-API-Key": short_raw})
            assert expired.status_code == 401
            await client.post(f"/api/v1/auth/api-keys/{short_id}/revoke", headers=headers)


@pytest.mark.asyncio
async def test_concurrent_aal_raise_keeps_one_notification(require_stack: None) -> None:
    import asyncio
    from uuid import uuid4

    from sqlalchemy import delete, func, select
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from mtip.aal.engine import AalEngine
    from mtip.aal.rules import AlertCandidate
    from mtip.cache.redis import get_redis, init_redis
    from mtip.db.models.audit import Notification
    from mtip.events.bus import InMemoryEventBus
    from mtip.ingestion.publisher import IngestionPublisher

    settings = get_settings()
    await init_redis(settings)
    engine = create_async_engine(settings.database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    bus = InMemoryEventBus()
    await bus.start()
    publisher = IngestionPublisher(bus, get_redis(), producer="audit")
    dedupe_key = f"audit.concurrent.{uuid4()}"
    candidate = AlertCandidate(
        dedupe_key=dedupe_key,
        category="system",
        severity="warning",
        source="audit",
        title="Concurrent AAL raise",
        body="Two workers raised the same dedupe key.",
        result_label=None,
        payload={"source": "audit"},
    )

    async def raise_once() -> bool:
        async with factory() as session:
            created = await AalEngine(settings, session, publisher, get_redis())._raise(candidate)
            await session.commit()
            return created

    try:
        results = await asyncio.gather(raise_once(), raise_once(), raise_once())
        assert results.count(True) == 1
        assert results.count(False) == 2
        async with factory() as session:
            count = await session.scalar(
                select(func.count())
                .select_from(Notification)
                .where(Notification.dedupe_key == dedupe_key)
            )
            assert int(count or 0) == 1
    finally:
        async with factory() as session:
            await session.execute(delete(Notification).where(Notification.dedupe_key == dedupe_key))
            await session.commit()
        await bus.stop()
        await engine.dispose()
