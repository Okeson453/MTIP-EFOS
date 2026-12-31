from __future__ import annotations

import os

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from authutil import AuthedClient, owner_headers
from mtip.config import get_settings, reset_settings_cache
from mtip.db.schema import (
    AUDIT_REMEDIATION_TABLES,
    HYPERTABLES,
    PHASE_9_TABLES,
    PHASE_10_TABLES,
    PHASE_11_TABLES,
    PHASE_12_TABLES,
    PHASE_15_TABLES,
    SECTION_5_ENTITIES,
)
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
async def test_migrations_created_entities_and_hypertables(require_stack: None) -> None:
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    async with engine.connect() as connection:
        tables = {
            row[0]
            for row in (
                await connection.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
                )
            )
        }
        missing = [name for name in SECTION_5_ENTITIES if name not in tables]
        assert missing == []
        missing_phase9 = [name for name in PHASE_9_TABLES if name not in tables]
        assert missing_phase9 == []
        missing_phase10 = [name for name in PHASE_10_TABLES if name not in tables]
        assert missing_phase10 == []
        missing_phase11 = [name for name in PHASE_11_TABLES if name not in tables]
        assert missing_phase11 == []
        missing_phase12 = [name for name in PHASE_12_TABLES if name not in tables]
        assert missing_phase12 == []
        missing_phase15 = [name for name in PHASE_15_TABLES if name not in tables]
        assert missing_phase15 == []
        missing_audit = [name for name in AUDIT_REMEDIATION_TABLES if name not in tables]
        assert missing_audit == []
        hypertables = {
            row[0]
            for row in (
                await connection.execute(
                    text("SELECT hypertable_name FROM timescaledb_information.hypertables")
                )
            )
        }
        for table, _column in HYPERTABLES:
            assert table in hypertables
        chain_count = await connection.scalar(text("SELECT count(*) FROM chains"))
        assert int(chain_count or 0) == 12
        priority = await connection.scalar(
            text("SELECT slug FROM chains WHERE is_production_priority IS TRUE")
        )
        assert priority == "solana"
    await engine.dispose()


@pytest.mark.asyncio
async def test_canonical_ledger_constraint(require_stack: None) -> None:
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    async with engine.connect() as connection:
        pk = await connection.scalar(
            text(
                """
                SELECT pg_get_constraintdef(oid)
                FROM pg_constraint
                WHERE conrelid = 'transaction_ledger_keys'::regclass
                  AND contype = 'p'
                """
            )
        )
        assert pk == "PRIMARY KEY (chain_id, tx_hash)"
    await engine.dispose()


@pytest.mark.asyncio
async def test_live_api_health_ready_metrics_and_core_routes(require_stack: None) -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            headers = await owner_headers(client)
            authed = AuthedClient(client, headers)
            health = await client.get("/health")
            assert health.status_code == 200
            assert health.json()["status"] == "ok"
            assert "X-Correlation-ID" in health.headers

            ready = await client.get("/ready")
            assert ready.status_code == 200
            assert ready.json()["status"] == "ready"

            metrics = await client.get("/metrics")
            assert metrics.status_code == 200
            assert "mtip_dependency_up" in metrics.text

            status = await authed.get("/api/v1/system/status")
            assert status.status_code == 200
            body = status.json()
            assert body["phase"] == 15
            assert body["counts"]["chains"] == 12
            assert "pnl" not in body

            chains = await authed.get("/api/v1/chains")
            assert chains.status_code == 200
            assert len(chains.json()["chains"]) == 12

            ingestion = await authed.get("/api/v1/ingestion/status")
            assert ingestion.status_code == 200
            assert "integrity" in ingestion.json()
            assert ingestion.json()["integrity"]["new_trades_eligible"] in {True, False}

            tokens = await authed.get("/api/v1/tokens")
            assert tokens.status_code == 200
            assert "tokens" in tokens.json()

            adapters = await authed.get("/api/v1/adapters/health")
            assert adapters.status_code == 200
            assert len(adapters.json()["adapters"]) == 12

            mcie = await authed.get("/api/v1/mcie/status")
            assert mcie.status_code == 200
            assert mcie.json()["phase"] == 3
            screening = await authed.get("/api/v1/mcie/screening")
            assert screening.status_code == 200
            assert screening.json()["thresholds"]["min_volume_60m_usd"] == "40000.00000000" or str(
                screening.json()["thresholds"]["min_volume_60m_usd"]
            ).startswith("40000")
            htis = await authed.get("/api/v1/htis/status")
            assert htis.status_code == 200
            assert htis.json()["phase"] == 4
            wallets = await authed.get("/api/v1/htis/wallets")
            assert wallets.status_code == 200
            assert "wallets" in wallets.json()
            rankings = await authed.get("/api/v1/htis/rankings")
            assert rankings.status_code == 200
            smart = await authed.get("/api/v1/htis/smart-money")
            assert smart.status_code == 200
            wie = await authed.get("/api/v1/wie/status")
            assert wie.status_code == 200
            assert wie.json()["phase"] == 5
            assert wie.json()["identity_attribution"] is False
            graph = await authed.get("/api/v1/wie/graph?min_strength=verified")
            assert graph.status_code == 200
            assert "nodes" in graph.json()
            assert "edges" in graph.json()
            clusters = await authed.get("/api/v1/wie/clusters")
            assert clusters.status_code == 200
            assert "clusters" in clusters.json()
            mse = await authed.get("/api/v1/mse/status")
            assert mse.status_code == 200
            assert mse.json()["phase"] == 6
            strategies = await authed.get("/api/v1/mse/strategies")
            assert strategies.status_code == 200
            assert len(strategies.json()["strategies"]) >= 3
            comparison = await authed.get("/api/v1/mse/comparison")
            assert comparison.status_code == 200
            assert "guardrail" in comparison.json()
            regime = await authed.get("/api/v1/mse/regime")
            assert regime.status_code == 200
            opportunities = await authed.get("/api/v1/mse/opportunities")
            assert opportunities.status_code == 200
            if opportunities.json()["opportunities"]:
                token_id = opportunities.json()["opportunities"][0]["token_id"]
                detail = await authed.get(f"/api/v1/mse/opportunities/{token_id}")
                assert detail.status_code == 200
                assert detail.json()["token_id"] == token_id
            missing_id = "00000000-0000-0000-0000-000000000001"
            missing = await authed.get(f"/api/v1/mse/opportunities/{missing_id}")
            assert missing.status_code == 404
            signals = await authed.get("/api/v1/mse/signals")
            assert signals.status_code == 200
            client.cookies.clear()
            denied_strategy = await client.patch(
                f"/api/v1/mse/strategies/{strategies.json()['strategies'][0]['id']}",
                json={"is_enabled": True},
            )
            assert denied_strategy.status_code == 401
            denied_wallet = await client.post(
                "/api/v1/htis/wallets",
                json={"address": "11111111111111111111111111111111"},
            )
            assert denied_wallet.status_code == 401

            scanner = await authed.get("/api/v1/mcie/scanner")
            assert scanner.status_code == 200
            assert "tokens" in scanner.json()
            launches = await authed.get("/api/v1/mcie/launches")
            assert launches.status_code == 200
            assert "launches" in launches.json()
            security = await authed.get("/api/v1/mcie/security")
            assert security.status_code == 200
            denied = await client.put(
                "/api/v1/mcie/screening",
                json={
                    "top10_holder_max_pct": "0.25",
                    "min_volume_60m_usd": "40000",
                },
            )
            assert denied.status_code == 401

            denied_audit = await client.get("/api/v1/audit/events")
            assert denied_audit.status_code == 401

            portfolio = await authed.get("/api/v1/portfolio")
            assert portfolio.status_code == 200
            assert portfolio.json()["pnl"] is None
            assert portfolio.json()["pnl_available"] is False
            orders = await authed.get("/api/v1/orders")
            assert orders.status_code == 200
            assert "orders" in orders.json()
            positions = await authed.get("/api/v1/positions")
            assert positions.status_code == 200

            agents = await authed.get("/api/v1/agents/status")
            assert agents.status_code == 200
            agent_body = agents.json()
            assert agent_body["phase"] == 7
            assert [agent["name"] for agent in agent_body["agents"]] == [
                "scout",
                "filter",
                "analyst",
                "risk",
                "executor",
                "logger",
            ]
            allowed = {
                "idle",
                "running",
                "degraded_no_xai_key",
                "fallback_suspended",
                "failed",
            }
            assert all(agent["status"] in allowed for agent in agent_body["agents"])
            mae = await authed.get("/api/v1/mae/status")
            assert mae.status_code == 200
            proposals = await authed.get("/api/v1/mae/proposals")
            assert proposals.status_code == 200
            costs = await authed.get("/api/v1/mae/costs")
            assert costs.status_code == 200
            denied_run = await client.post("/api/v1/mae/runs")
            assert denied_run.status_code == 401

            rme = await authed.get("/api/v1/rme/status")
            assert rme.status_code == 200
            rme_body = rme.json()
            assert rme_body["phase"] == 8
            assert rme_body["mode"] in {"paper", "live", "emergency_suspension"}
            assert rme_body["exposure"]["pnl_available"] is False
            assessments = await authed.get("/api/v1/rme/assessments")
            assert assessments.status_code == 200
            signer = await authed.get("/api/v1/rme/signer")
            assert signer.status_code == 200
            assert signer.json()["keys_exposed"] is False
            denied_emergency = await client.post(
                "/api/v1/rme/emergency", json={"reason": "integration halt"}
            )
            assert denied_emergency.status_code == 401
            denied_live = await client.post(
                "/api/v1/rme/mode/live", json={"reason": "should stay blocked"}
            )
            assert denied_live.status_code == 401

            hre = await authed.get("/api/v1/hre/status")
            assert hre.status_code == 200
            hre_body = hre.json()
            assert hre_body["phase"] == 9
            assert hre_body["paper"]["live_realized_pnl"] is False
            assert hre_body["shadow"]["result_label"] == "shadow"
            coverage = await authed.get("/api/v1/hre/coverage")
            assert coverage.status_code == 200
            assert coverage.json()["synthetic_candles"] is False
            backtests = await authed.get("/api/v1/hre/backtests")
            assert backtests.status_code == 200
            paper = await authed.get("/api/v1/hre/paper")
            assert paper.status_code == 200
            assert paper.json()["result_label"] == "paper"
            shadow = await authed.get("/api/v1/hre/shadow")
            assert shadow.status_code == 200
            assert shadow.json()["live_realized_pnl"] is False
            denied_hre = await client.post(
                "/api/v1/hre/runs", json={"kind": "strategy", "family": "independent"}
            )
            assert denied_hre.status_code == 401

            mle = await authed.get("/api/v1/mle/status")
            assert mle.status_code == 200
            mle_body = mle.json()
            assert mle_body["phase"] == 10
            assert mle_body["broadcast_allowed"] is False
            assert mle_body["mode"] in {"paper", "live", "emergency_suspension"}
            positions = await authed.get("/api/v1/mle/positions")
            assert positions.status_code == 200
            assert "live" in positions.json()
            orders = await authed.get("/api/v1/mle/orders")
            assert orders.status_code == 200
            receipts = await authed.get("/api/v1/mle/receipts")
            assert receipts.status_code == 200
            denied_execute = await client.post(
                "/api/v1/mle/execute",
                json={"proposal_id": "00000000-0000-0000-0000-000000000001"},
            )
            assert denied_execute.status_code == 401

            tae = await authed.get("/api/v1/tae/status")
            assert tae.status_code == 200
            tae_body = tae.json()
            assert tae_body["phase"] == 11
            assert tae_body["live_pnl_available"] is False
            assert tae_body["books"]["live"]["result_label"] == "live"
            assert tae_body["books"]["paper"]["result_label"] == "paper"
            assert tae_body["books"]["shadow"]["result_label"] == "shadow"
            assert tae_body["books"]["simulated"]["result_label"] == "simulated"
            assert tae_body["books"]["live"]["pnl"]["realized"]["available"] is False
            assert tae_body["books"]["live"]["invested_capital"]["available"] is False
            assert tae_body["books"]["live"]["pnl"]["unrealized"]["available"] is False
            paper_capital = tae_body["books"]["paper"]["invested_capital"]
            assert paper_capital["available"] in {True, False}
            if paper_capital["available"]:
                assert paper_capital.get("value") is not None
            assert tae_body["books"]["paper"]["live_realized_pnl"] is False
            live_portfolio = await authed.get("/api/v1/tae/portfolio?book=live")
            assert live_portfolio.status_code == 200
            paper_portfolio = await authed.get("/api/v1/tae/portfolio?book=paper")
            assert paper_portfolio.status_code == 200
            performance = await authed.get("/api/v1/tae/performance?book=live")
            assert performance.status_code == 200
            costs = await authed.get("/api/v1/tae/costs?book=paper")
            assert costs.status_code == 200
            attribution = await authed.get("/api/v1/tae/attribution?dimension=strategy")
            assert attribution.status_code == 200
            agents = await authed.get("/api/v1/tae/agents")
            assert agents.status_code == 200
            denied_tae = await client.post("/api/v1/tae/runs")
            assert denied_tae.status_code == 401
            aal = await authed.get("/api/v1/aal/status")
            assert aal.status_code == 200
            aal_body = aal.json()
            assert aal_body["phase"] == 12
            assert aal_body["telegram"]["status"] == "unconfigured"
            assert aal_body["telegram"]["sent"] is False
            aal_health = await authed.get("/api/v1/aal/health")
            assert aal_health.status_code == 200
            assert "workers" in aal_health.json()
            aal_reports = await authed.get("/api/v1/aal/reports")
            assert aal_reports.status_code == 200
            denied_verify = await client.get("/api/v1/aal/audit/verify")
            assert denied_verify.status_code == 401
            denied_aal = await client.post("/api/v1/aal/runs")
            assert denied_aal.status_code == 401

            dashboard = await authed.get("/api/v1/dashboard/status")
            assert dashboard.status_code == 200
            dashboard_body = dashboard.json()
            assert dashboard_body["phase"] == 15
            assert dashboard_body["portfolio"]["live_label"] == "live"
            assert dashboard_body["portfolio"]["paper_label"] == "paper"
            assert "value" in dashboard_body["portfolio"]["live_pnl"]
            analytics = await authed.get("/api/v1/chains/analytics")
            assert analytics.status_code == 200
            analytics_body = analytics.json()
            assert analytics_body["count"] == 12
            assert analytics_body["production_priority"] == "solana"
            assert all(
                row["volume_state"] in {"sampled", "unavailable"}
                for row in analytics_body["chains"]
            )
            config = await authed.get("/api/v1/system/config")
            assert config.status_code == 200
            config_body = config.json()
            assert config_body["secrets_masked"] is True
            assert config_body["grok"]["api_key"] is None
            assert config_body["telegram"]["bot_token"] is None
            assert "CHANGE_ME" not in str(config_body)
            missing_token = await authed.get("/api/v1/tokens/not-a-real-mint")
            assert missing_token.status_code == 404
            missing_pair = await authed.get("/api/v1/pairs/not-a-real-pair")
            assert missing_pair.status_code == 404

            settings = get_settings()
            login = await authed.post(
                "/api/v1/auth/login",
                json={
                    "email": settings.bootstrap_owner_email,
                    "password": settings.bootstrap_owner_password.get_secret_value(),
                },
            )
            assert login.status_code == 200
            token = login.json()["access_token"]
            me = await authed.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
            assert me.status_code == 200
            assert "owner" in me.json()["roles"]
            updated = await authed.put(
                "/api/v1/mcie/screening",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "top10_holder_max_pct": "0.25",
                    "min_volume_60m_usd": "40000",
                    "require_mint_revoked": True,
                    "require_freeze_revoked": True,
                    "require_lp_lock_or_burn": True,
                    "require_developer_check": True,
                    "require_bundled_evaluation": True,
                },
            )
            assert updated.status_code == 200
            assert str(updated.json()["thresholds"]["min_volume_60m_usd"]).startswith("40000")
            registered = await authed.post(
                "/api/v1/htis/wallets",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "address": "11111111111111111111111111111111",
                    "label": "system-program",
                    "tags": ["watch"],
                    "monitored": True,
                },
            )
            assert registered.status_code == 200
            assert registered.json()["address"] == "11111111111111111111111111111111"
            imported = await authed.post(
                "/api/v1/htis/wallets/import",
                headers={"Authorization": f"Bearer {token}"},
                json={"addresses": ["not-a-wallet", "11111111111111111111111111111111"]},
            )
            assert imported.status_code == 200
            patched = await authed.patch(
                f"/api/v1/mse/strategies/{strategies.json()['strategies'][0]['id']}",
                headers={"Authorization": f"Bearer {token}"},
                json={"is_enabled": True},
            )
            assert patched.status_code == 200
            assert patched.json()["is_enabled"] is True
            assert imported.json()["rejected"]
            watchlist = await authed.post(
                "/api/v1/htis/watchlists",
                headers={"Authorization": f"Bearer {token}"},
                json={"name": "phase4-watch", "description": "integration"},
            )
            assert watchlist.status_code == 200
            audit = await authed.get(
                "/api/v1/audit/events",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert audit.status_code == 200
            assert "events" in audit.json()
            verify = await authed.get(
                "/api/v1/aal/audit/verify",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert verify.status_code == 200
            assert verify.json()["ok"] is True
            for row in smart.json()["wallets"]:
                performance = row.get("performance") or {}
                classifications = row.get("classifications") or []
                assert performance.get("profitable") is True
                assert performance.get("data_complete") is True
                assert (
                    "smart_money" in classifications or "consistently_profitable" in classifications
                )
