from __future__ import annotations

import os
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from authutil import AuthedClient, owner_headers
from mtip.config import get_settings, reset_settings_cache
from mtip.main import create_app

pytestmark = pytest.mark.integration

HANDOFF = ["scout", "filter", "analyst", "risk", "executor", "logger"]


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
    client.cookies.clear()
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.mark.asyncio
async def test_end_to_end_pipeline_reads_live_subsystem_state(require_stack: None) -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            headers = await owner_headers(client)
            authed = AuthedClient(client, headers)
            status = await authed.get("/api/v1/system/status")
            assert status.status_code == 200
            assert status.json()["phase"] == 15
            assert status.json()["trading_mode"] in {"paper", "live", "emergency_suspension"}

            tokens = await authed.get("/api/v1/tokens?limit=5")
            pairs = await authed.get("/api/v1/pairs?limit=5")
            launches = await authed.get("/api/v1/mcie/launches")
            assert tokens.status_code == 200
            assert pairs.status_code == 200
            assert launches.status_code == 200
            missing_market_rows = (
                not tokens.json()["tokens"]
                or not pairs.json()["pairs"]
                or not launches.json()["launches"]
            )
            if missing_market_rows:
                pytest.skip("live ingested market rows are not present")
            assert tokens.json()["tokens"]
            assert pairs.json()["pairs"]
            assert launches.json()["launches"]

            scanner = await authed.get("/api/v1/mcie/scanner")
            assert scanner.status_code == 200
            assert scanner.json()["tokens"]
            assert all(
                row["verdict"] != "pass" or row.get("opportunity_status")
                for row in scanner.json()["tokens"]
            )
            security = await authed.get("/api/v1/mcie/security")
            assert security.status_code == 200
            for row in security.json()["tokens"]:
                if row["verdict"] == "pass":
                    checks = (row.get("security_assessment") or {}).get("checks") or {}
                    assert checks, "PASS requires persisted security checks"

            wallets = await authed.get("/api/v1/htis/wallets")
            rankings = await authed.get("/api/v1/htis/rankings")
            smart = await authed.get("/api/v1/htis/smart-money")
            assert wallets.status_code == 200
            assert rankings.status_code == 200
            assert smart.status_code == 200
            for row in smart.json().get("wallets") or []:
                performance = row.get("performance") or {}
                assert performance.get("profitable") is True
                assert performance.get("data_complete") is True
                assert performance.get("includes_unrealized_only") is not True

            graph = await authed.get("/api/v1/wie/graph")
            clusters = await authed.get("/api/v1/wie/clusters")
            assert graph.status_code == 200
            assert clusters.status_code == 200
            assert graph.json().get("identity_attribution") is not True

            opportunities = await authed.get("/api/v1/mse/opportunities")
            regime = await authed.get("/api/v1/mse/regime")
            assert opportunities.status_code == 200
            assert regime.status_code == 200
            for row in opportunities.json().get("opportunities") or []:
                if row.get("opportunity_status") == "blocked":
                    assert row.get("opportunity_score") is None

            agents = await authed.get("/api/v1/agents/status")
            assert agents.status_code == 200
            body = agents.json()
            assert [agent["name"] for agent in body["agents"]] == HANDOFF
            if not body["grok_configured"]:
                assert body["runtime_status"] in {
                    "degraded_no_xai_key",
                    "fallback_suspended",
                    "idle",
                }
            decisions = await authed.get("/api/v1/mae/decisions?limit=20")
            assert decisions.status_code == 200
            if not body["grok_configured"]:
                for row in decisions.json().get("decisions") or []:
                    provenance = str(row.get("provenance") or "")
                    assert "fabricat" not in provenance.lower()
                    assert row.get("decision")

            rme = await authed.get("/api/v1/rme/status")
            assert rme.status_code == 200
            assert rme.json()["exposure"]["pnl_available"] is False

            coverage = await authed.get("/api/v1/hre/coverage")
            backtests = await authed.get("/api/v1/hre/backtests")
            paper = await authed.get("/api/v1/hre/paper")
            shadow = await authed.get("/api/v1/hre/shadow")
            assert coverage.json()["synthetic_candles"] is False
            assert backtests.status_code == 200
            assert paper.json()["result_label"] == "paper"
            assert paper.json()["live_realized_pnl"] is False
            assert shadow.json()["result_label"] == "shadow"

            mle = await authed.get("/api/v1/mle/status")
            quote = await authed.get("/api/v1/mle/quote")
            assert mle.json()["broadcast_allowed"] is False
            assert "paper_mode_does_not_broadcast" in mle.json()["gate_reasons"]
            assert quote.status_code == 200
            assert quote.json()["live_fill"] is False
            assert quote.json().get("broadcast") is False

            tae = await authed.get("/api/v1/tae/status")
            books = tae.json()["books"]
            assert books["live"]["result_label"] == "live"
            assert books["paper"]["result_label"] == "paper"
            assert books["shadow"]["result_label"] == "shadow"
            assert books["simulated"]["result_label"] == "simulated"
            assert books["live"]["live_realized_pnl"] is False
            assert books["paper"]["live_realized_pnl"] is False

            aal = await authed.get("/api/v1/aal/status")
            alerts = await authed.get("/api/v1/aal/alerts")
            assert aal.status_code == 200
            assert alerts.status_code == 200
            headers = await _owner_headers(client)
            verify = await authed.get("/api/v1/aal/audit/verify", headers=headers)
            assert verify.status_code == 200
            assert verify.json()["ok"] is True


@pytest.mark.asyncio
async def test_idempotency_replay_and_blocked_live_execute(require_stack: None) -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            headers = await owner_headers(client)
            authed = AuthedClient(client, headers)
            headers = await _owner_headers(client)
            first = await authed.post(
                "/api/v1/mle/execute",
                headers=headers,
                json={"proposal_id": "00000000-0000-0000-0000-000000000001"},
            )
            second = await authed.post(
                "/api/v1/mle/execute",
                headers=headers,
                json={"proposal_id": "00000000-0000-0000-0000-000000000001"},
            )
            assert first.status_code in {404, 409}
            assert second.status_code in {404, 409}
            if first.status_code == 409:
                detail = first.json()["detail"]
                assert detail["broadcast"] is False
                assert detail["result_label"] == "blocked"
            orders = await authed.get("/api/v1/mle/orders")
            assert orders.json()["orders"] == []

            replay = await authed.post(
                "/api/v1/rme/sign",
                headers=headers,
                json={
                    "chain_slug": "solana",
                    "key_id": "missing",
                    "payload_hash": "00" * 32,
                    "authorization_token": "replayed-token",
                    "idempotency_key": "phase14-replay-1",
                    "nonce": "phase14-nonce-1",
                    "purpose": "trading",
                },
            )
            replay_again = await authed.post(
                "/api/v1/rme/sign",
                headers=headers,
                json={
                    "chain_slug": "solana",
                    "key_id": "missing",
                    "payload_hash": "00" * 32,
                    "authorization_token": "replayed-token",
                    "idempotency_key": "phase14-replay-1",
                    "nonce": "phase14-nonce-1",
                    "purpose": "trading",
                },
            )
            assert replay.status_code in {400, 403, 404, 409, 422}
            assert replay_again.status_code in {400, 403, 404, 409, 422}

            from mtip.cache.redis import get_redis

            redis = get_redis()
            key = "phase14-idempotency-probe"
            first_acq = await redis.acquire_idempotency(key, ttl_seconds=30)
            second_acq = await redis.acquire_idempotency(key, ttl_seconds=30)
            assert first_acq is True
            assert second_acq is False


@pytest.mark.asyncio
async def test_emergency_suspension_blocks_entries_and_preserves_audit(
    require_stack: None,
) -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            headers = await owner_headers(client)
            authed = AuthedClient(client, headers)
            headers = await _owner_headers(client)
            before = await authed.get("/api/v1/aal/audit/verify", headers=headers)
            assert before.json()["ok"] is True
            triggered = await authed.post(
                "/api/v1/rme/emergency",
                headers=headers,
                json={"reason": "phase 14 emergency validation"},
            )
            try:
                assert triggered.status_code == 200
                assert triggered.json()["mode"] == "emergency_suspension"
                mode = await authed.get("/api/v1/rme/mode")
                assert mode.json()["mode"] == "emergency_suspension"
                paper = await authed.post("/api/v1/hre/paper/runs", headers=headers)
                assert paper.status_code == 200
                paper_body = paper.json()["paper"]
                assert paper_body["blocked_reason"] == "emergency_suspension_blocks_new_entries"
                mle = await authed.get("/api/v1/mle/status")
                assert mle.json()["broadcast_allowed"] is False
                aal = await authed.post("/api/v1/aal/runs", headers=headers)
                assert aal.status_code == 200
                alerts = await authed.get("/api/v1/aal/alerts?limit=50")
                categories = {
                    str(row.get("category") or row.get("dedupe_key") or "")
                    for row in alerts.json().get("alerts") or []
                }
                titles = " ".join(
                    str(row.get("title") or "") + str(row.get("dedupe_key") or "")
                    for row in alerts.json().get("alerts") or []
                )
                assert "emergency" in titles.lower() or any(
                    "emergency" in item for item in categories
                )
                after = await authed.get("/api/v1/aal/audit/verify", headers=headers)
                assert after.json()["ok"] is True
                assert after.json()["event_count"] >= before.json()["event_count"]
            finally:
                reset = await authed.post(
                    "/api/v1/rme/emergency/reset",
                    headers=headers,
                    json={"reason": "phase 14 emergency reset"},
                )
                paper_mode = await authed.post(
                    "/api/v1/rme/mode/paper",
                    headers=headers,
                    json={"reason": "phase 14 restore paper mode"},
                )
                assert reset.status_code in {200, 409}
                assert paper_mode.status_code in {200, 409}
                restored = await authed.get("/api/v1/rme/mode")
                assert restored.json()["mode"] == "paper"


@pytest.mark.asyncio
async def test_paper_validation_isolates_live_book(require_stack: None) -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            headers = await owner_headers(client)
            authed = AuthedClient(client, headers)
            denied = await client.post("/api/v1/hre/paper/validation")
            assert denied.status_code == 401
            headers = await _owner_headers(client)
            live_orders_before = (await authed.get("/api/v1/mle/orders")).json()["orders"]
            live_positions_before = (await authed.get("/api/v1/mle/positions")).json()["live"]
            result = await authed.post("/api/v1/hre/paper/validation", headers=headers)
            if (
                result.status_code == 409
                and "no token has persisted bars and liquidity for a paper fill" in result.text
            ):
                pytest.skip("paper validation needs persisted bars and liquidity")
            assert result.status_code == 200, result.text
            body: dict[str, Any] = result.json()
            assert body["result_label"] == "paper"
            assert body["live_realized_pnl"] is False
            assert body["live_book_unchanged"] is True
            assert body["live_fill_leak"] is False
            opened = body["open_close"]["opened"]
            merged = body["open_close"]["merged"]
            closed = body["open_close"]["closed"]
            assert opened["status"] == "filled"
            assert merged["status"] == "filled"
            assert closed["status"] == "filled"
            assert opened["fees_usd"] is not None
            assert opened["slippage_bps"] is not None
            assert opened["delay_ms"] is not None
            assert opened["market_data_source"]
            assert body["stop_loss"]["triggered"] is True
            assert body["trailing_stop"]["triggered"] is True
            paper = await authed.get("/api/v1/hre/paper")
            assert paper.json()["result_label"] == "paper"
            assert paper.json()["live_realized_pnl"] is False
            assert paper.json()["trades"]
            assert all(row["result_label"] == "paper" for row in paper.json()["trades"])
            live_orders_after = (await authed.get("/api/v1/mle/orders")).json()["orders"]
            live_positions_after = (await authed.get("/api/v1/mle/positions")).json()["live"]
            assert live_orders_after == live_orders_before
            assert live_positions_after == live_positions_before
            tae = await authed.get("/api/v1/tae/status")
            assert tae.json()["books"]["live"]["pnl"]["realized"]["available"] is False
            assert tae.json()["books"]["paper"]["result_label"] == "paper"
            mle = await authed.get("/api/v1/mle/status")
            assert mle.json()["broadcast_allowed"] is False


@pytest.mark.asyncio
async def test_aal_websocket_pushes_live_snapshot(require_stack: None) -> None:
    from starlette.testclient import TestClient

    app = create_app()
    with TestClient(app) as client:
        settings = get_settings()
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
            "/api/v1/aal/ws", subprotocols=["mtip-bearer", token]
        ) as websocket:
            payload = websocket.receive_json()
            assert payload["type"] == "aal.snapshot"
            data = payload["data"]
            assert "alerts" in data
            assert "health" in data
            assert data["phase"] == 12
