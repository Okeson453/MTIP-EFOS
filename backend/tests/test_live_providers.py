from __future__ import annotations

import os

import pytest

from mtip.chains.factory import build_adapters
from mtip.config import Settings
from mtip.mcie.inspect import inspect_mint_account
from mtip.providers.cache import MemoryCache
from mtip.providers.http import HttpProvider
from mtip.providers.market import DexScreenerClient, JupiterClient, PumpFunClient, RaydiumClient
from mtip.providers.security import GoPlusClient, RugCheckClient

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


@pytest.mark.asyncio
async def test_live_mcie_security_sources(live_settings: Settings) -> None:
    http = HttpProvider(live_settings, cache=MemoryCache())
    mint = "CfbFHk3ATnMCaB3Dfp7z1JDHQyhgtYH4R5w2Qj1Apump"
    try:
        adapters = build_adapters(live_settings, http)
        metadata = await adapters["solana"].get_token_metadata(mint)
        assert metadata is not None
        checks = inspect_mint_account(metadata)
        assert checks["mint_authority"]["status"] in {"verified", "unverified"}
        if metadata.get("mint_authority_revoked") is True:
            assert checks["mint_authority"]["passed"] is True

        rug = await RugCheckClient(live_settings, http).report(mint)
        assert rug is None or isinstance(rug.get("creator"), str) or "risks" in rug

        goplus = await GoPlusClient(live_settings, http).solana_token(mint)
        assert goplus is None or "mintable" in goplus or "freezable" in goplus

        pump = await PumpFunClient(live_settings, http).coin(mint)
        assert pump is None or pump.get("mint") == mint

        quote = await JupiterClient(live_settings, http).quote(
            input_mint=mint,
            output_mint="So11111111111111111111111111111111111111112",
            amount=1_000_000,
        )
        assert quote is None or "routePlan" in quote or "outAmount" in quote

        largest = await adapters["solana"].get_token_largest_accounts(mint)
        if largest is None:
            scanned = await adapters["solana"].get_token_accounts_by_mint(
                mint,
                program_id=str(metadata.get("owner_program") or ""),
            )
            assert scanned is None or isinstance(scanned, list)
        else:
            assert isinstance(largest, list)
    finally:
        await http.aclose()
