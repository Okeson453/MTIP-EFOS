from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

import httpx
import pytest

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[2]
API = os.getenv("MTIP_E2E_API_URL", "http://localhost:8000")


def _docker() -> str:
    path = shutil.which("docker")
    if path is None:
        pytest.skip("docker is not available")
    probe = subprocess.run(  # noqa: S603
        [path, "compose", "version"],
        capture_output=True,
        text=True,
        check=False,
    )
    if probe.returncode != 0:
        pytest.skip("docker compose is not available")
    return path


def _compose(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [_docker(), "compose", *args],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )


def _wait_ready(timeout_seconds: int = 90) -> None:
    deadline = time.time() + timeout_seconds
    last_error = "not started"
    while time.time() < deadline:
        try:
            response = httpx.get(f"{API}/ready", timeout=5.0)
            if response.status_code == 200 and response.json().get("status") == "ready":
                return
            last_error = response.text
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
        time.sleep(2)
    raise AssertionError(f"API did not become ready after restart: {last_error}")


def test_state_survives_api_and_worker_restart() -> None:
    if os.getenv("MTIP_SKIP_RESTART") == "1":
        pytest.skip("restart persistence disabled")
    try:
        ready = httpx.get(f"{API}/ready", timeout=10.0)
    except httpx.HTTPError:
        pytest.skip("compose API is not available")
    if ready.status_code != 200:
        pytest.skip("compose API is not available")
    settings_email = os.getenv("MTIP_BOOTSTRAP_OWNER_EMAIL", "owner@localhost")
    password = os.getenv("MTIP_BOOTSTRAP_OWNER_PASSWORD")
    if not password:
        env = _compose("exec", "-T", "backend", "printenv", "MTIP_BOOTSTRAP_OWNER_PASSWORD")
        password = env.stdout.strip()
    login = httpx.post(
        f"{API}/api/v1/auth/login",
        json={"email": settings_email, "password": password},
        timeout=10.0,
    )
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    before_status = httpx.get(f"{API}/api/v1/system/status", headers=headers, timeout=10.0)
    if before_status.status_code != 200:
        pytest.skip("compose API is not available")
    before = before_status.json()
    paper_before = httpx.get(f"{API}/api/v1/hre/paper", headers=headers, timeout=10.0).json()
    audit_before = httpx.get(f"{API}/api/v1/aal/audit/verify", headers=headers, timeout=10.0).json()
    assert audit_before["ok"] is True

    _compose(
        "restart",
        "backend",
        "ingestion",
        "mcie",
        "htis",
        "wie",
        "mse",
        "mae",
        "rme",
        "hre",
        "mle",
        "tae",
        "aal",
        "deployment",
    )
    _wait_ready()

    login_after = httpx.post(
        f"{API}/api/v1/auth/login",
        json={"email": settings_email, "password": password},
        timeout=10.0,
    )
    headers_after = {"Authorization": f"Bearer {login_after.json()['access_token']}"}
    after = httpx.get(f"{API}/api/v1/system/status", headers=headers_after, timeout=10.0).json()
    assert after["counts"]["tokens"] >= before["counts"]["tokens"]
    assert after["counts"]["pairs"] >= before["counts"]["pairs"]
    assert after["counts"]["wallets"] >= before["counts"]["wallets"]
    paper_after = httpx.get(f"{API}/api/v1/hre/paper", headers=headers_after, timeout=10.0).json()
    assert len(paper_after.get("trades") or []) >= len(paper_before.get("trades") or [])
    audit_after = httpx.get(
        f"{API}/api/v1/aal/audit/verify", headers=headers_after, timeout=10.0
    ).json()
    assert audit_after["ok"] is True
    assert audit_after["event_count"] >= audit_before["event_count"]

    deadline = time.time() + 90
    health: dict[str, object] = {}
    while time.time() < deadline:
        health = httpx.get(f"{API}/api/v1/aal/health", headers=headers_after, timeout=10.0).json()
        workers = health.get("workers") or []
        required = [row for row in workers if isinstance(row, dict) and row.get("required")]
        if required and all(row.get("status") == "fresh" for row in required):
            break
        time.sleep(3)
    workers = health.get("workers") or []
    assert workers, "heartbeats did not recover after restart"
    required = [row for row in workers if isinstance(row, dict) and row.get("required")]
    assert required and all(row.get("status") == "fresh" for row in required)
