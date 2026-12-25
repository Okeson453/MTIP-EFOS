"""Chain-specific pre-sign simulation. Fail closed when simulation cannot run."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from mtip.config import Settings
from mtip.signer.canonical import CanonicalPayloadError, canonical_unsigned_bytes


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
        if simulation_payload:
            return SimulationResult(False, "simulation_payload_substitute_rejected", {})
        if not unsigned_payload:
            return SimulationResult(False, "unsigned_payload_required_for_simulation", {})
        try:
            canonical_unsigned_bytes(chain_slug, unsigned_payload)
        except CanonicalPayloadError as exc:
            return SimulationResult(False, str(exc), {})
        if chain_slug == "solana":
            return await self._simulate_solana(unsigned_payload)
        if chain_slug in {
            "ethereum",
            "bnb",
            "base",
            "arbitrum",
            "polygon",
            "avalanche",
            "optimism",
        }:
            return await self._simulate_evm(chain_slug, unsigned_payload)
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
        call = _evm_call_from_unsigned(unsigned_payload)
        if call is None:
            return SimulationResult(False, "evm_unsigned_transaction_undecodable", {})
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


def _evm_call_from_unsigned(unsigned_payload: str) -> dict[str, str] | None:
    text = unsigned_payload.strip()
    if text.startswith("{"):
        import json

        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return None
        if isinstance(parsed, dict) and parsed.get("to") and parsed.get("data"):
            call = {"to": str(parsed["to"]), "data": str(parsed["data"])}
            if parsed.get("from"):
                call["from"] = str(parsed["from"])
            if parsed.get("value"):
                call["value"] = str(parsed["value"])
            return call
        return None
    raw_hex = text[2:] if text.startswith(("0x", "0X")) else text
    try:
        raw = bytes.fromhex(raw_hex)
    except ValueError:
        return None
    decoded = _decode_unsigned_eip1559(raw)
    return decoded


def _decode_unsigned_eip1559(raw: bytes) -> dict[str, str] | None:
    if not raw or raw[0] != 0x02:
        return None
    try:
        items = _rlp_decode(raw[1:])
    except ValueError:
        return None
    if not isinstance(items, list) or len(items) < 7:
        return None
    to_bytes = items[5]
    data_bytes = items[7] if len(items) > 7 else b""
    value_bytes = items[6]
    if not isinstance(to_bytes, bytes) or not isinstance(data_bytes, bytes):
        return None
    call = {
        "to": "0x" + to_bytes.hex(),
        "data": "0x" + data_bytes.hex(),
    }
    if isinstance(value_bytes, bytes):
        call["value"] = hex(int.from_bytes(value_bytes, "big") if value_bytes else 0)
    return call


def _rlp_decode(data: bytes) -> Any:
    value, offset = _rlp_item(data, 0)
    if offset != len(data):
        raise ValueError("trailing rlp bytes")
    return value


def _rlp_item(data: bytes, offset: int) -> tuple[Any, int]:
    if offset >= len(data):
        raise ValueError("truncated rlp")
    prefix = data[offset]
    if prefix <= 0x7F:
        return bytes([prefix]), offset + 1
    if prefix <= 0xB7:
        length = prefix - 0x80
        start = offset + 1
        end = start + length
        if end > len(data):
            raise ValueError("truncated rlp bytes")
        return data[start:end], end
    if prefix <= 0xBF:
        len_of_len = prefix - 0xB7
        start = offset + 1
        length = int.from_bytes(data[start : start + len_of_len], "big")
        payload_start = start + len_of_len
        end = payload_start + length
        if end > len(data):
            raise ValueError("truncated rlp bytes")
        return data[payload_start:end], end
    if prefix <= 0xF7:
        length = prefix - 0xC0
        start = offset + 1
        end = start + length
        if end > len(data):
            raise ValueError("truncated rlp list")
        return _rlp_list(data[start:end]), end
    len_of_len = prefix - 0xF7
    start = offset + 1
    length = int.from_bytes(data[start : start + len_of_len], "big")
    payload_start = start + len_of_len
    end = payload_start + length
    if end > len(data):
        raise ValueError("truncated rlp list")
    return _rlp_list(data[payload_start:end]), end


def _rlp_list(payload: bytes) -> list[Any]:
    items: list[Any] = []
    offset = 0
    while offset < len(payload):
        item, offset = _rlp_item(payload, offset)
        items.append(item)
    return items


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
        del chain_slug, unsigned_payload
        if simulation_payload:
            return SimulationResult(False, "simulation_payload_substitute_rejected", {})
        return self._result
