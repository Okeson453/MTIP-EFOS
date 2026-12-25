"""Build independent execution adapters from validated settings."""

from __future__ import annotations

from typing import Any

from mtip.chains.capabilities import attach_capabilities
from mtip.chains.factory import EVM_CHAINS, build_adapters
from mtip.config import Settings
from mtip.mle.adapters.evm import EvmExecutionAdapter
from mtip.mle.adapters.solana import SolanaExecutionAdapter
from mtip.mle.adapters.unsupported import (
    aptos_execution,
    sui_execution,
    ton_execution,
    tron_execution,
)
from mtip.providers.http import HttpProvider
from mtip.providers.market import JupiterClient
from mtip.providers.rpc import JsonRpcClient


def build_execution_adapters(settings: Settings, http: HttpProvider) -> dict[str, Any]:
    chain_adapters = build_adapters(settings, http)
    adapters: dict[str, Any] = {
        "solana": SolanaExecutionAdapter(
            JsonRpcClient("solana-rpc", settings.solana_rpc_endpoints(), http),
            JupiterClient(settings, http),
        )
    }
    for slug, cfg in EVM_CHAINS.items():
        adapters[slug] = EvmExecutionAdapter(
            slug,
            JsonRpcClient("evm-rpc", settings.evm_rpc_endpoints(slug), http),
            chain_id_numeric=int(cfg["chain_id_numeric"]),
        )
    adapters["sui"] = sui_execution(chain_adapters["sui"])
    adapters["aptos"] = aptos_execution(chain_adapters["aptos"])
    adapters["ton"] = ton_execution(chain_adapters["ton"])
    adapters["tron"] = tron_execution(chain_adapters["tron"])
    for adapter in adapters.values():
        attach_capabilities(adapter)
    return adapters
