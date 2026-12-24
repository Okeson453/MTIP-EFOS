from __future__ import annotations

import os

import pytest

from mtip.chains.factory import build_adapters
from mtip.config import Settings
from mtip.providers.cache import MemoryCache
from mtip.providers.http import HttpProvider
from mtip.providers.market import DexScreenerClient, JupiterClient, PumpFunClient, RaydiumClient

pytestmark = pytest.mark.live


def _enabled() -> bool:
    return os.getenv("MTIP_LIVE_PROVIDER_TESTS") == "1"


@pytest.fixture
def live_settings() -> Settings:
    if not _enabled():
        pytest.skip("live provider tests disabled")
    return Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
    )


@pytest.mark.asyncio
async def test_live_public_market_and_rpc(live_settings: Settings) -> None:
    http = HttpProvider(live_settings, cache=MemoryCache())
    try:
        adapters = build_adapters(live_settings, http)
        assert await adapters["solana"].ping() is True
        slot = await adapters["solana"].get_latest_block()
        assert isinstance(slot.get("slot"), int)

        usdc = await adapters["solana"].get_token_metadata(
            "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
        )
        assert usdc is not None
        assert usdc["decimals"] == 6

        for slug in ("ethereum", "base", "bnb", "arbitrum", "polygon", "avalanche", "optimism"):
            assert await adapters[slug].ping() is True

        assert await adapters["sui"].ping() is True
        sui_meta = await adapters["sui"].get_token_metadata("0x2::sui::SUI")
        assert sui_meta is not None
        assert sui_meta["symbol"] == "SUI"

        assert await adapters["aptos"].ping() is True
        apt = await adapters["aptos"].get_token_metadata("0x1::aptos_coin::AptosCoin")
        assert apt is not None
        assert apt["decimals"] == 8

        assert await adapters["ton"].ping() is True
        assert await adapters["tron"].ping() is True

        jupiter = JupiterClient(live_settings, http)
        recent = await jupiter.recent_tokens()
        assert isinstance(recent, list)

        dex = DexScreenerClient(live_settings, http)
        pairs = await dex.token_pairs("solana", "So11111111111111111111111111111111111111112")
        assert isinstance(pairs, list)

        pump = PumpFunClient(live_settings, http)
        live = await pump.currently_live(limit=1)
        assert isinstance(live, list)

        raydium = RaydiumClient(live_settings, http)
        pools = await raydium.pools(page_size=1)
        assert isinstance(pools, list)
    finally:
        await http.aclose()
