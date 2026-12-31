from __future__ import annotations

import asyncio
import os
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from authutil import AuthedClient, owner_headers
from mtip.config import get_settings, reset_settings_cache
from mtip.main import create_app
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


async def _owner_headers(client: AsyncClient) -> dict[str, str]:
    settings = get_settings()
    login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": settings.bootstrap_owner_email,
            "password": settings.bootstrap_owner_password.get_secret_value(),
        },
    )
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


async def _fresh_code(secret: str, previous: str | None = None) -> str:
    while True:
        code = totp_code(secret)
        if previous is None or code != previous:
            return code
        await asyncio.sleep(1)


async def _disable_mfa() -> None:
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    async with engine.begin() as connection:
        await connection.execute(text("UPDATE users SET mfa_enabled = false"))
        await connection.execute(text("DELETE FROM mfa_credentials"))
    await engine.dispose()


@pytest.mark.asyncio
async def test_readiness_stays_fail_closed_on_fresh_stack(require_stack: None) -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            headers = await owner_headers(client)
            authed = AuthedClient(client, headers)
            status = await authed.get("/api/v1/system/status")
            assert status.json()["phase"] == 15
            assert status.json()["version"] == "1.0.0"
            assert status.json()["trading_mode"] == "paper"
            readiness = await authed.get("/api/v1/deployment/readiness")
            assert readiness.status_code == 200
            body = readiness.json()
            assert body["ready"] is False
            assert body["live_broadcast_allowed"] is False
            assert body["keys_exposed"] is False
            assert (
                "signer_enabled" in body["blocked_reasons"]
                or "live_trading_enabled" in body["blocked_reasons"]
            )
            client.cookies.clear()
            denied = await client.post(
                "/api/v1/deployment/activate-live",
                json={
                    "reason": "should stay blocked",
                    "confirmation": "ACTIVATE LIVE TRADING",
                    "mfa_code": "000000",
                },
            )
            assert denied.status_code == 401
            deployment = await authed.get("/api/v1/deployment/status")
            assert deployment.status_code == 200
            assert deployment.json()["trading_mode"] == "paper"
            assert deployment.json()["treasury"]["withdrawals_allowed"] is False
            rpc = await authed.get("/api/v1/deployment/rpc")
            assert rpc.status_code == 200
            assert rpc.json()["failover_configured"] is True
            recon = await authed.get("/api/v1/deployment/reconciliation")
            assert recon.status_code == 200
            assert recon.json()["chain_balances_available"] is False
            denied_dlq = await client.get("/api/v1/deployment/dlq")
            assert denied_dlq.status_code == 401
            headers = await _owner_headers(client)
            dlq = await authed.get("/api/v1/deployment/dlq", headers=headers)
            assert dlq.status_code == 200


@pytest.mark.asyncio
async def test_mfa_vault_and_live_activation_require_owner_ceremony(
    require_stack: None,
) -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            headers = await owner_headers(client)
            authed = AuthedClient(client, headers)
            headers = await _owner_headers(client)
            try:
                enroll = await authed.post("/api/v1/security/mfa/enroll", headers=headers)
                assert enroll.status_code == 200, enroll.text
                secret = enroll.json()["secret"]
                assert secret
                code = await _fresh_code(secret)
                confirm = await authed.post(
                    "/api/v1/security/mfa/confirm",
                    headers=headers,
                    json={"code": code},
                )
                assert confirm.status_code == 200, confirm.text
                security = await authed.get("/api/v1/security/status", headers=headers)
                assert security.status_code == 200
                payload: dict[str, Any] = security.json()
                assert payload["mfa"]["enrolled"] is True
                assert payload["treasury"]["agents_can_withdraw"] is False
                assert payload["treasury"]["agents_can_read_private_keys"] is False
                assert payload["vault"]["values_exposed"] is False

                vault_code = await _fresh_code(secret, code)
                stored = await authed.post(
                    "/api/v1/security/vault",
                    headers=headers,
                    json={
                        "name": "ops_webhook",
                        "value": "rotated-placeholder-value",
                        "mfa_code": vault_code,
                    },
                )
                assert stored.status_code == 200, stored.text
                assert stored.json()["value"] is None

                rotate_code = await _fresh_code(secret, vault_code)
                rotated = await authed.post(
                    "/api/v1/security/secrets/rotate",
                    headers=headers,
                    json={"mfa_code": rotate_code, "names": ["ops_webhook"]},
                )
                assert rotated.status_code == 200, rotated.text
                assert rotated.json()["values_exposed"] is False
                assert "rotated-placeholder-value" not in rotated.text

                live_code = await _fresh_code(secret, rotate_code)
                blocked = await authed.post(
                    "/api/v1/deployment/activate-live",
                    headers=headers,
                    json={
                        "reason": "phase 15 live ceremony",
                        "confirmation": "ACTIVATE LIVE TRADING",
                        "mfa_code": live_code,
                    },
                )
                assert blocked.status_code == 409
                mode = await authed.get("/api/v1/rme/mode")
                assert mode.json()["mode"] == "paper"
                signer = await authed.get("/api/v1/rme/signer")
                assert signer.json()["keys_exposed"] is False
            finally:
                await _disable_mfa()
