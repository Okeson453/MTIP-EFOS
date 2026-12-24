from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from mtip.api.routes.health import router as health_router


def test_health_route_without_lifespan() -> None:
    app = FastAPI()
    app.include_router(health_router)
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "MTIP"


def test_metrics_route_exposes_prometheus() -> None:
    app = FastAPI()
    app.include_router(health_router)
    client = TestClient(app)
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "mtip_http_requests_total" in response.text or "python_info" in response.text
