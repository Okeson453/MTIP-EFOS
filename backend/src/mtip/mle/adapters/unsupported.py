"""Non-EVM execution adapters that report readiness without fabricating swaps."""

from __future__ import annotations

from typing import Any

from mtip.chains.nonevm.aptos import AptosAdapter
from mtip.chains.nonevm.sui import SuiAdapter
from mtip.chains.nonevm.ton import TonAdapter
from mtip.chains.nonevm.tron import TronAdapter
from mtip.mle.types import UNSUPPORTED_NOTE


class ReachabilityExecutionAdapter:
    execution_supported = False

    def __init__(self, slug: str, family: str, chain_adapter: Any) -> None:
        self.slug = slug
        self.family = family
        self._chain = chain_adapter

    async def readiness(self) -> dict[str, Any]:
        rpc_ok = False
        reason = UNSUPPORTED_NOTE
        try:
            rpc_ok = bool(await self._chain.ping())
        except Exception as exc:  # noqa: BLE001
            reason = f"{UNSUPPORTED_NOTE} RPC probe failed: {exc}"
        return {
            "chain": self.slug,
            "family": self.family,
            "rpc_ok": rpc_ok,
            "quote_ready": False,
            "simulation_ready": False,
            "execution_supported": False,
            "reason": reason,
        }

    async def quote(self, request: dict[str, Any]) -> dict[str, Any]:
        del request
        return {
            "available": False,
            "chain": self.slug,
            "reason": UNSUPPORTED_NOTE,
            "broadcast": False,
        }

    async def simulate(self, unsigned_payload: str) -> dict[str, Any]:
        del unsigned_payload
        return {"ok": False, "reason": UNSUPPORTED_NOTE}


def sui_execution(adapter: SuiAdapter) -> ReachabilityExecutionAdapter:
    return ReachabilityExecutionAdapter("sui", "move", adapter)


def aptos_execution(adapter: AptosAdapter) -> ReachabilityExecutionAdapter:
    return ReachabilityExecutionAdapter("aptos", "move", adapter)


def ton_execution(adapter: TonAdapter) -> ReachabilityExecutionAdapter:
    return ReachabilityExecutionAdapter("ton", "ton", adapter)


def tron_execution(adapter: TronAdapter) -> ReachabilityExecutionAdapter:
    return ReachabilityExecutionAdapter("tron", "tron", adapter)
