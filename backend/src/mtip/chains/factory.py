"""Build independent adapter instances from validated settings."""

from __future__ import annotations

from typing import Any

from mtip.chains.capabilities import attach_capabilities
from mtip.chains.evm.adapter import EvmAdapter
from mtip.chains.nonevm.aptos import AptosAdapter
from mtip.chains.nonevm.sui import SuiAdapter
from mtip.chains.nonevm.ton import TonAdapter
from mtip.chains.nonevm.tron import TronAdapter
from mtip.chains.solana.adapter import SolanaAdapter
from mtip.config import Settings
from mtip.providers.http import HttpProvider
from mtip.providers.rpc import JsonRpcClient

EVM_CHAINS: dict[str, dict[str, Any]] = {
    "ethereum": {
        "chain_id_numeric": 1,
        "native_symbol": "ETH",
        "dexscreener_chain_id": "ethereum",
    },
    "bnb": {"chain_id_numeric": 56, "native_symbol": "BNB", "dexscreener_chain_id": "bsc"},
    "base": {"chain_id_numeric": 8453, "native_symbol": "ETH", "dexscreener_chain_id": "base"},
    "arbitrum": {
        "chain_id_numeric": 42161,
        "native_symbol": "ETH",
        "dexscreener_chain_id": "arbitrum",
    },
    "polygon": {
        "chain_id_numeric": 137,
        "native_symbol": "POL",
        "dexscreener_chain_id": "polygon",
    },
    "avalanche": {
        "chain_id_numeric": 43114,
        "native_symbol": "AVAX",
        "dexscreener_chain_id": "avalanche",
    },
    "optimism": {
        "chain_id_numeric": 10,
        "native_symbol": "ETH",
        "dexscreener_chain_id": "optimism",
    },
}

DEXSCREENER_CHAIN_IDS: dict[str, str] = {
    "solana": "solana",
    **{slug: str(cfg["dexscreener_chain_id"]) for slug, cfg in EVM_CHAINS.items()},
    "sui": "sui",
    "aptos": "aptos",
    "ton": "ton",
    "tron": "tron",
}


def build_adapters(settings: Settings, http: HttpProvider) -> dict[str, Any]:
    adapters: dict[str, Any] = {
        "solana": SolanaAdapter(
            JsonRpcClient("solana-rpc", settings.solana_rpc_endpoints(), http),
            settings.solana_ws_url,
        )
    }
    for slug, cfg in EVM_CHAINS.items():
        adapters[slug] = EvmAdapter(
            slug,
            JsonRpcClient("evm-rpc", settings.evm_rpc_endpoints(slug), http),
            chain_id_numeric=int(cfg["chain_id_numeric"]),
            native_symbol=str(cfg["native_symbol"]),
            dexscreener_chain_id=str(cfg["dexscreener_chain_id"]),
        )
    adapters["sui"] = SuiAdapter(settings.sui_graphql_url, http)
    adapters["aptos"] = AptosAdapter(settings.aptos_rpc_url, http)
    adapters["ton"] = TonAdapter(settings, http)
    adapters["tron"] = TronAdapter(settings, http)
    for adapter in adapters.values():
        attach_capabilities(adapter)
    return adapters
