from __future__ import annotations

import httpx
import pytest

from mtip.chains.evm.adapter import EvmAdapter
from mtip.chains.evm.codec import decode_abi_string, decode_abi_uint
from mtip.chains.factory import EVM_CHAINS, build_adapters
from mtip.chains.nonevm.aptos import AptosAdapter
from mtip.chains.nonevm.sui import SuiAdapter
from mtip.chains.nonevm.ton import TonAdapter
from mtip.chains.nonevm.tron import TronAdapter
from mtip.chains.solana.adapter import SolanaAdapter
from mtip.config import Settings
from mtip.providers.cache import MemoryCache
from mtip.providers.http import HttpProvider
from mtip.providers.rpc import JsonRpcClient


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
        provider_max_retries=1,
        provider_retry_base_ms=1,
    )


def test_evm_codec_decodes_string_and_uint() -> None:
    # ABI encoding of "USDC"
    payload = (
        "0x"
        "0000000000000000000000000000000000000000000000000000000000000020"
        "0000000000000000000000000000000000000000000000000000000000000004"
        "5553444300000000000000000000000000000000000000000000000000000000"
    )
    assert decode_abi_string(payload) == "USDC"
    assert decode_abi_uint("0x06") == 6


def test_factory_builds_independent_adapters() -> None:
    settings = _settings()
    http = HttpProvider(settings, cache=MemoryCache())
    adapters = build_adapters(settings, http)
    assert set(adapters) == {
        "solana",
        "ethereum",
        "bnb",
        "base",
        "arbitrum",
        "polygon",
        "avalanche",
        "optimism",
        "sui",
        "aptos",
        "ton",
        "tron",
    }
    assert isinstance(adapters["solana"], SolanaAdapter)
    assert isinstance(adapters["ethereum"], EvmAdapter)
    assert isinstance(adapters["base"], EvmAdapter)
    assert adapters["ethereum"] is not adapters["base"]
    assert adapters["ethereum"].chain_id_numeric == 1
    assert adapters["base"].chain_id_numeric == 8453
    assert isinstance(adapters["sui"], SuiAdapter)
    assert isinstance(adapters["aptos"], AptosAdapter)
    assert isinstance(adapters["ton"], TonAdapter)
    assert isinstance(adapters["tron"], TronAdapter)
    assert set(EVM_CHAINS) == {
        "ethereum",
        "bnb",
        "base",
        "arbitrum",
        "polygon",
        "avalanche",
        "optimism",
    }


@pytest.mark.asyncio
async def test_solana_mint_metadata_from_rpc_fixture() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = request.read()
        if b"getAccountInfo" in body:
            return httpx.Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "result": {
                        "value": {
                            "owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                            "data": {
                                "parsed": {
                                    "type": "mint",
                                    "info": {
                                        "decimals": 6,
                                        "mintAuthority": "Auth111",
                                        "freezeAuthority": None,
                                        "supply": "1000",
                                        "isInitialized": True,
                                    },
                                }
                            },
                        }
                    },
                },
            )
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": "ok"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    http = HttpProvider(_settings(), cache=MemoryCache(), client=client)
    adapter = SolanaAdapter(
        JsonRpcClient("solana-rpc", ["https://solana.example"], http),
        "wss://solana.example",
    )
    meta = await adapter.get_token_metadata("Mint111")
    assert meta is not None
    assert meta["decimals"] == 6
    assert meta["mint_authority_revoked"] is False
    assert meta["freeze_authority_revoked"] is True
    await client.aclose()


@pytest.mark.asyncio
async def test_evm_adapter_reads_chain_id_and_erc20() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = request.content
        if b"eth_chainId" in body:
            result: object = "0x1"
        elif b"eth_blockNumber" in body:
            result = "0x10"
        elif b"eth_getCode" in body:
            result = "0x6001"
        elif b"0x95d89b41" in body:
            result = (
                "0x0000000000000000000000000000000000000000000000000000000000000020"
                "0000000000000000000000000000000000000000000000000000000000000004"
                "5553444300000000000000000000000000000000000000000000000000000000"
            )
        elif b"0x06fdde03" in body:
            result = (
                "0x0000000000000000000000000000000000000000000000000000000000000020"
                "0000000000000000000000000000000000000000000000000000000000000004"
                "5553444300000000000000000000000000000000000000000000000000000000"
            )
        elif b"0x313ce567" in body:
            result = "0x06"
        else:
            result = None
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": result})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    http = HttpProvider(_settings(), cache=MemoryCache(), client=client)
    adapter = EvmAdapter(
        "ethereum",
        JsonRpcClient("evm-rpc", ["https://eth.example"], http),
        chain_id_numeric=1,
        native_symbol="ETH",
        dexscreener_chain_id="ethereum",
    )
    assert await adapter.ping() is True
    meta = await adapter.get_token_metadata("0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48")
    assert meta is not None
    assert meta["symbol"] == "USDC"
    assert meta["decimals"] == 6
    assert meta["mint_authority_revoked"] is None
    await client.aclose()
