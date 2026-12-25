"""Wrong-role, wrong-owner, MFA login, and lockout coverage."""

from __future__ import annotations

import asyncio
import os
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import create_async_engine

from authutil import owner_headers
from mtip.cache.redis import get_redis
from mtip.config import get_settings, reset_settings_cache
from mtip.db.models.htis import WalletWatchlist
from mtip.db.models.identity import Role, User, UserRole
from mtip.main import create_app
from mtip.security.passwords import hash_password
from mtip.security.totp import totp_code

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


async def _create_user(email: str, password: str, role_name: str) -> None:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session:
        role = await session.scalar(select(Role).where(Role.name == role_name))
        assert role is not None
        user = User(email=email, password_hash=hash_password(password), is_active=True)
        session.add(user)
        await session.flush()
        session.add(UserRole(user_id=user.id, role_id=role.id))
        await session.commit()
    await engine.dispose()


async def _delete_user(email: str) -> None:
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session:
        user = await session.scalar(select(User).where(User.email == email))
        if user is not None:
            await session.execute(delete(UserRole).where(UserRole.user_id == user.id))
            await session.delete(user)
            await session.commit()
    await engine.dispose()


async def _disable_mfa() -> None:
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    async with engine.begin() as connection:
        await connection.execute(text("UPDATE users SET mfa_enabled = false"))
        await connection.execute(text("DELETE FROM mfa_credentials"))
    await engine.dispose()


@pytest.mark.asyncio
async def test_viewer_cannot_mutate_risk_config(require_stack: None) -> None:
    email = f"viewer-{uuid4().hex[:8]}@localhost"
    password = "viewer-password-ok"
    await _create_user(email, password, "viewer")
    app = create_app()
    transport = ASGITransport(app=app)
    try:
        async with app.router.lifespan_context(app):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                login = await client.post(
                    "/api/v1/auth/login", json={"email": email, "password": password}
                )
                assert login.status_code == 200, login.text
                headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
                readable = await client.get("/api/v1/rme/status", headers=headers)
                assert readable.status_code == 200
                denied = await client.put(
                    "/api/v1/rme/config",
                    headers=headers,
                    json={"max_concurrent_positions": 3},
                )
                assert denied.status_code == 403
    finally:
        await _delete_user(email)


@pytest.mark.asyncio
async def test_operator_cannot_mutate_another_users_watchlist(require_stack: None) -> None:
    email = f"operator-{uuid4().hex[:8]}@localhost"
    password = "operator-password-ok"
    await _create_user(email, password, "operator")
    app = create_app()
    transport = ASGITransport(app=app)
    watchlist_id = None
    try:
        async with app.router.lifespan_context(app):
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                owner = await owner_headers(client)
                created = await client.post(
                    "/api/v1/htis/watchlists",
                    headers=owner,
                    json={"name": f"owner-list-{uuid4().hex[:8]}"},
                )
                assert created.status_code == 200, created.text
                watchlist_id = created.json()["id"]
                login = await client.post(
                    "/api/v1/auth/login", json={"email": email, "password": password}
                )
                headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
                denied = await client.post(
                    f"/api/v1/htis/watchlists/{watchlist_id}/members",
                    headers=headers,
                    json={"address": "11111111111111111111111111111111"},
                )
                assert denied.status_code == 403
    finally:
        await _delete_user(email)
        if watchlist_id:
            settings = get_settings()
            engine = create_async_engine(settings.database_url)
            from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

            factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
            async with factory() as session:
                row = await session.get(WalletWatchlist, watchlist_id)
                if row is not None:
                    await session.delete(row)
                    await session.commit()
            await engine.dispose()


@pytest.mark.asyncio
async def test_enrolled_mfa_login_requires_challenge(require_stack: None) -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            headers = await owner_headers(client)
            try:
                enroll = await client.post("/api/v1/security/mfa/enroll", headers=headers)
                assert enroll.status_code == 200, enroll.text
                secret = enroll.json()["secret"]
                confirm = await client.post(
                    "/api/v1/security/mfa/confirm",
                    headers=headers,
                    json={"code": totp_code(secret)},
                )
                assert confirm.status_code == 200, confirm.text
                settings = get_settings()
                challenged = await client.post(
                    "/api/v1/auth/login",
                    json={
                        "email": settings.bootstrap_owner_email,
                        "password": settings.bootstrap_owner_password.get_secret_value(),
                    },
                )
                assert challenged.status_code == 200, challenged.text
                body = challenged.json()
                assert body["mfa_required"] is True
                assert "access_token" not in body
                await asyncio.sleep(1)
                verified = await client.post(
                    "/api/v1/auth/mfa/verify",
                    json={"mfa_token": body["mfa_token"], "code": totp_code(secret)},
                )
                if verified.status_code != 200:
                    await asyncio.sleep(30)
                    verified = await client.post(
                        "/api/v1/auth/mfa/verify",
                        json={"mfa_token": body["mfa_token"], "code": totp_code(secret)},
                    )
                assert verified.status_code == 200, verified.text
                assert verified.json()["access_token"]
            finally:
                await _disable_mfa()


@pytest.mark.asyncio
async def test_login_lockout_is_scoped_and_clears(require_stack: None) -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    email = f"missing-{uuid4().hex[:8]}@localhost"
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            for _ in range(5):
                failed = await client.post(
                    "/api/v1/auth/login",
                    json={"email": email, "password": "wrong-password"},
                )
                assert failed.status_code == 401
            locked = await client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": "wrong-password"},
            )
            assert locked.status_code == 429
            redis = get_redis()
            await redis.delete(f"mtip:throttle:login:{email}")
            await redis.delete(f"mtip:lockout:login:{email}")
            await redis.delete("mtip:throttle:login-ip:127.0.0.1")
            await redis.delete("mtip:lockout:login-ip:127.0.0.1")
            settings = get_settings()
            owner = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": settings.bootstrap_owner_email,
                    "password": settings.bootstrap_owner_password.get_secret_value(),
                },
            )
            assert owner.status_code == 200, owner.text


@pytest.mark.asyncio
async def test_totp_replay_and_mfa_lockout(require_stack: None) -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            headers = await owner_headers(client)
            try:
                enroll = await client.post("/api/v1/security/mfa/enroll", headers=headers)
                secret = enroll.json()["secret"]
                confirm = await client.post(
                    "/api/v1/security/mfa/confirm",
                    headers=headers,
                    json={"code": totp_code(secret)},
                )
                assert confirm.status_code == 200, confirm.text
                settings = get_settings()
                challenged = await client.post(
                    "/api/v1/auth/login",
                    json={
                        "email": settings.bootstrap_owner_email,
                        "password": settings.bootstrap_owner_password.get_secret_value(),
                    },
                )
                body = challenged.json()
                code = totp_code(secret)
                first = await client.post(
                    "/api/v1/auth/mfa/verify",
                    json={"mfa_token": body["mfa_token"], "code": code},
                )
                if first.status_code != 200:
                    await asyncio.sleep(30)
                    code = totp_code(secret)
                    first = await client.post(
                        "/api/v1/auth/mfa/verify",
                        json={"mfa_token": body["mfa_token"], "code": code},
                    )
                assert first.status_code == 200, first.text
                replay = await client.post(
                    "/api/v1/auth/mfa/verify",
                    json={"mfa_token": body["mfa_token"], "code": code},
                )
                assert replay.status_code in {401, 409}
                redis = get_redis()
                email = settings.bootstrap_owner_email
                for _ in range(5):
                    failed = await client.post(
                        "/api/v1/auth/mfa/verify",
                        json={"mfa_token": body["mfa_token"], "code": "000000"},
                    )
                    assert failed.status_code in {401, 409, 429}
                locked = await client.post(
                    "/api/v1/auth/mfa/verify",
                    json={"mfa_token": body["mfa_token"], "code": "000000"},
                )
                assert locked.status_code == 429
                await redis.delete(f"mtip:throttle:mfa:{email}")
                await redis.delete(f"mtip:lockout:mfa:{email}")
            finally:
                await _disable_mfa()


@pytest.mark.asyncio
async def test_step_up_required_when_session_is_stale(require_stack: None) -> None:
    from datetime import timedelta

    from sqlalchemy import update
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from mtip.core.time import utcnow
    from mtip.db.models.identity import AuthSession

    app = create_app()
    transport = ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            headers = await owner_headers(client)
            settings = get_settings()
            engine = create_async_engine(settings.database_url)
            factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
            async with factory() as session:
                await session.execute(
                    update(AuthSession).values(
                        authenticated_at=utcnow() - timedelta(hours=2),
                        step_up_at=None,
                    )
                )
                await session.commit()
            await engine.dispose()
            denied = await client.post(
                "/api/v1/security/vault",
                headers=headers,
                json={"name": "probe", "value": "unused", "mfa_code": "000000"},
            )
            assert denied.status_code == 401
