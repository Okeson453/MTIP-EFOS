"""Chain-specific pre-sign simulation. Fail closed when simulation cannot run."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from mtip.config import Settings


@dataclass(frozen=True, slots=True)
class SimulationResult:
    ok: bool
    reason: str
    detail: dict[str, Any]


class Simulator(Protocol):
    async def simulate(
        self,
        *,
        chain_slug: str,
        unsigned_payload: str | None,
        simulation_payload: str | None = None,
    ) -> SimulationResult: ...


class RpcSimulator:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def simulate(
        self,
        *,
        chain_slug: str,
        unsigned_payload: str | None,
        simulation_payload: str | None = None,
    ) -> SimulationResult:
        payload = simulation_payload or unsigned_payload
        if not payload:
            return SimulationResult(False, "unsigned_payload_required_for_simulation", {})
        if chain_slug == "solana":
            return await self._simulate_solana(payload)
        if chain_slug in {
            "ethereum",
            "bnb",
            "base",
            "arbitrum",
            "polygon",
            "avalanche",
            "optimism",
        }:
            return await self._simulate_evm(chain_slug, payload)
        return SimulationResult(False, "simulation_unsupported_for_chain", {"chain": chain_slug})

    async def _simulate_solana(self, unsigned_payload: str) -> SimulationResult:
        endpoints = self._settings.solana_rpc_endpoints()
        last_error = "solana_rpc_unavailable"
        async with httpx.AsyncClient(timeout=self._settings.provider_timeout_seconds) as client:
            for url in endpoints:
                try:
                    response = await client.post(
                        url,
                        json={
                            "jsonrpc": "2.0",
                            "id": 1,
                            "method": "simulateTransaction",
                            "params": [unsigned_payload, {"encoding": "base64"}],
                        },
                    )
                    payload = response.json()
                    if "error" in payload:
                        last_error = str(payload["error"])
                        continue
                    value = (payload.get("result") or {}).get("value") or {}
                    if value.get("err") is not None:
                        return SimulationResult(
                            False, "solana_simulation_failed", {"err": value.get("err")}
                        )
                    return SimulationResult(
                        True,
                        "solana_simulation_ok",
                        {"units": value.get("unitsConsumed")},
                    )
                except Exception as exc:  # noqa: BLE001
                    last_error = str(exc)
        return SimulationResult(False, "solana_simulation_unavailable", {"error": last_error})

    async def _simulate_evm(self, chain_slug: str, unsigned_payload: str) -> SimulationResult:
        call = _evm_call(unsigned_payload)
        endpoints = self._settings.evm_rpc_endpoints(chain_slug)
        last_error = "evm_rpc_unavailable"
        async with httpx.AsyncClient(timeout=self._settings.provider_timeout_seconds) as client:
            for url in endpoints:
                try:
                    response = await client.post(
                        url,
                        json={
                            "jsonrpc": "2.0",
                            "id": 1,
                            "method": "eth_call",
                            "params": [call, "latest"],
                        },
                    )
                    payload = response.json()
                    if "error" in payload:
                        last_error = str(payload["error"])
                        continue
                    return SimulationResult(
                        True, "evm_simulation_ok", {"result": payload.get("result")}
                    )
                except Exception as exc:  # noqa: BLE001
                    last_error = str(exc)
        return SimulationResult(False, "evm_simulation_unavailable", {"error": last_error})


def _evm_call(unsigned_payload: str) -> dict[str, str]:
    text = unsigned_payload.strip()
    if text.startswith("{"):
        import json

        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return {"data": unsigned_payload}
        if isinstance(parsed, dict) and parsed.get("to") and parsed.get("data"):
            call = {"to": str(parsed["to"]), "data": str(parsed["data"])}
            if parsed.get("from"):
                call["from"] = str(parsed["from"])
            if parsed.get("value"):
                call["value"] = str(parsed["value"])
            return call
    return {"data": unsigned_payload}


class StaticSimulator:
    """Test double. Production signing never uses this path."""

    def __init__(self, result: SimulationResult) -> None:
        self._result = result

    async def simulate(
        self,
        *,
        chain_slug: str,
        unsigned_payload: str | None,
        simulation_payload: str | None = None,
    ) -> SimulationResult:
        del chain_slug, unsigned_payload, simulation_payload
        return self._result
