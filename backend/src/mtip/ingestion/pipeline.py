"""One ingestion cycle: probe adapters, persist real records, publish events."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.chains.factory import DEXSCREENER_CHAIN_IDS, build_adapters
from mtip.chains.solana.adapter import WRAPPED_SOL, SolanaAdapter
from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.intel import SocialSignal
from mtip.ingestion.persist import IngestionStore, _ts_from_iso, _ts_from_unix
from mtip.ingestion.publisher import IngestionPublisher
from mtip.intel.social import extract_social_listings
from mtip.logging import get_logger
from mtip.providers.errors import ProviderError
from mtip.providers.http import HttpProvider
from mtip.providers.integrity import IntegrityStore, evaluate_integrity
from mtip.providers.market import (
    DexScreenerClient,
    JupiterClient,
    MeteoraClient,
    OrcaClient,
    PumpFunClient,
    RaydiumClient,
)

logger = get_logger(__name__)

WORKER_NAME = "mtip-ingestion"


def _clip_raw(payload: dict[str, Any] | None) -> dict[str, Any] | None:
    if payload is None:
        return None
    # Keep a bounded raw snapshot; never drop the canonical hash/status fields.
    text = str(payload)
    if len(text) <= 20_000:
        return payload
    return {"truncated": True, "keys": list(payload)[:40]}


class IngestionPipeline:
    def __init__(
        self,
        settings: Settings,
        session: AsyncSession,
        http: HttpProvider,
        publisher: IngestionPublisher,
        integrity: IntegrityStore,
    ) -> None:
        self.settings = settings
        self.session = session
        self.http = http
        self.publisher = publisher
        self.integrity = integrity
        self.store = IngestionStore(session)
        self.adapters = build_adapters(settings, http)
        self.dexscreener = DexScreenerClient(settings, http)
        self.jupiter = JupiterClient(settings, http)
        self.pumpfun = PumpFunClient(settings, http)
        self.raydium = RaydiumClient(settings, http)
        self.orca = OrcaClient(settings, http)
        self.meteora = MeteoraClient(settings, http)

    async def run_cycle(self) -> dict[str, Any]:
        correlation_id = uuid.uuid4()
        await self.integrity.write_heartbeat(self.settings.ingestion_heartbeat_ttl_seconds)
        adapter_health = await self._probe_adapters(correlation_id)
        market_ok = await self._ingest_solana(correlation_id)
        integrity = evaluate_integrity(
            solana_rpc_ok=adapter_health.get("solana", {}).get("status") == "up",
            market_feed_ok=market_ok,
            worker_heartbeat_ok=True,
        )
        await self.integrity.write_heartbeat(self.settings.ingestion_heartbeat_ttl_seconds)
        await self.integrity.save(integrity)
        await self.store.save_checkpoint(
            worker_name=WORKER_NAME,
            chain_slug="platform",
            cursor=utcnow().isoformat(),
            detail={"integrity": integrity.as_dict(), "adapters": adapter_health},
        )
        await self.session.commit()
        logger.info(
            "ingestion_cycle_complete",
            reliable=integrity.market_data_reliable,
            adapters=len(adapter_health),
        )
        return {"integrity": integrity.as_dict(), "adapters": adapter_health}

    async def _probe_adapters(self, correlation_id: uuid.UUID) -> dict[str, Any]:
        results: dict[str, Any] = {}
        for slug, adapter in self.adapters.items():
            try:
                health = await adapter.health()
            except Exception as exc:  # noqa: BLE001
                health = {
                    "slug": slug,
                    "family": getattr(adapter, "family", "unknown"),
                    "status": "down",
                    "error": str(exc),
                }
            family = health.get("family")
            family_value = family.value if hasattr(family, "value") else str(family)
            latest = health.get("latest") if isinstance(health.get("latest"), dict) else {}
            latest_ref = None
            if isinstance(latest, dict):
                latest_ref = (
                    str(
                        latest.get("slot")
                        or latest.get("block_number")
                        or latest.get("checkpoint")
                        or latest.get("ledger_version")
                        or latest.get("seqno")
                        or ""
                    )
                    or None
                )
            results[slug] = health
            await self.store.save_adapter_health(
                chain_slug=slug,
                family=family_value,
                status=str(health.get("status") or "down"),
                latest_ref=latest_ref,
                detail=health,
                market_data_reliable=health.get("status") == "up",
            )
            if latest_ref:
                await self.store.save_checkpoint(
                    worker_name=WORKER_NAME,
                    chain_slug=slug,
                    cursor=latest_ref,
                    detail={"status": health.get("status"), "latest": latest},
                )
            await self.publisher.publish(
                "chain.adapter.health",
                {"slug": slug, "status": health.get("status"), "latest_ref": latest_ref},
                idempotency_key=(
                    f"health:{slug}:{latest_ref or 'none'}:{utcnow().strftime('%Y%m%d%H%M')}"
                ),
                correlation_id=correlation_id,
            )
        return results

    async def _ingest_solana(self, correlation_id: uuid.UUID) -> bool:
        adapter = self.adapters["solana"]
        if not isinstance(adapter, SolanaAdapter):
            return False
        market_ok = False
        discovered: dict[str, dict[str, Any]] = {}

        jupiter_rows = await self._safe_list(self.jupiter.recent_tokens, "jupiter")
        if jupiter_rows:
            market_ok = True
        for row in jupiter_rows[:25]:
            mint = row.get("id")
            if isinstance(mint, str):
                discovered[mint] = {
                    "symbol": row.get("symbol"),
                    "name": row.get("name"),
                    "decimals": row.get("decimals"),
                    "launchpad": row.get("launchpad"),
                    "dev": row.get("dev"),
                    "first_pool": row.get("firstPool"),
                    "created": (row.get("firstPool") or {}).get("createdAt")
                    if isinstance(row.get("firstPool"), dict)
                    else None,
                    "source": "jupiter",
                }

        pump_rows = await self._safe_list(lambda: self.pumpfun.currently_live(limit=15), "pumpfun")
        newest_rows = await self._safe_list(lambda: self.pumpfun.newest(limit=25), "pumpfun")
        if pump_rows or newest_rows:
            market_ok = True
        for row in [*newest_rows, *pump_rows]:
            mint = row.get("mint")
            if isinstance(mint, str):
                discovered.setdefault(mint, {})
                discovered[mint].update(
                    {
                        "symbol": row.get("symbol") or discovered[mint].get("symbol"),
                        "name": row.get("name") or discovered[mint].get("name"),
                        "launchpad": "pump.fun",
                        "dev": row.get("creator") or discovered[mint].get("dev"),
                        "created": row.get("created_timestamp"),
                        "metadata_uri": row.get("metadata_uri") or row.get("image_uri"),
                        "source": discovered[mint].get("source") or "pumpfun",
                    }
                )

        bonk_rows = await self._safe_list(lambda: self.raydium.bonk_launches(size=10), "bonkfun")
        for row in bonk_rows:
            mint = row.get("mint")
            if isinstance(mint, str):
                discovered.setdefault(mint, {})
                discovered[mint].update(
                    {
                        "symbol": row.get("symbol") or discovered[mint].get("symbol"),
                        "name": row.get("name") or discovered[mint].get("name"),
                        "launchpad": "bonk.fun",
                        "dev": row.get("creator") or discovered[mint].get("dev"),
                        "created": row.get("createAt"),
                        "pool_id": row.get("poolId"),
                        "source": discovered[mint].get("source") or "bonkfun",
                    }
                )

        try:
            profiles = await self.dexscreener.latest_profiles()
            if profiles:
                market_ok = True
        except ProviderError:
            profiles = []

        wallets_seen = 0
        launchpad_items = [
            (mint, meta)
            for mint, meta in discovered.items()
            if meta.get("launchpad") in {"pump.fun", "bonk.fun", "raydium-launchlab"}
        ]
        other_items = [
            (mint, meta)
            for mint, meta in discovered.items()
            if meta.get("launchpad") not in {"pump.fun", "bonk.fun", "raydium-launchlab"}
        ]
        for mint, meta in (launchpad_items + other_items)[:40]:
            await self._persist_solana_token(
                adapter,
                mint,
                meta,
                correlation_id,
                ingest_balances=wallets_seen < self.settings.ingestion_wallet_limit,
            )
            if isinstance(meta.get("dev"), str):
                wallets_seen += 1

        priced_mints = [mint for mint, _meta in (launchpad_items + other_items)[:40]]
        if WRAPPED_SOL not in priced_mints:
            priced_mints.append(WRAPPED_SOL)
        await self._ingest_jupiter_prices(priced_mints, correlation_id)
        await self._ingest_venue_pools(correlation_id)
        await self._ingest_dexscreener_profiles(profiles, correlation_id)
        return market_ok

    async def _persist_solana_token(
        self,
        adapter: SolanaAdapter,
        mint: str,
        meta: dict[str, Any],
        correlation_id: uuid.UUID,
        ingest_balances: bool = False,
    ) -> None:
        onchain: dict[str, Any] | None = None
        try:
            onchain = await adapter.get_token_metadata(mint)
        except ProviderError as exc:
            logger.warning("solana_mint_lookup_failed", mint=mint, error=str(exc))
        decimals = None
        if onchain and isinstance(onchain.get("decimals"), int):
            decimals = onchain["decimals"]
        elif isinstance(meta.get("decimals"), int):
            decimals = meta["decimals"]
        token = await self.store.upsert_token(
            "solana",
            mint,
            symbol=meta.get("symbol") if isinstance(meta.get("symbol"), str) else None,
            name=meta.get("name") if isinstance(meta.get("name"), str) else None,
            decimals=decimals,
            token_standard=onchain.get("token_standard") if onchain else None,
            mint_authority=onchain.get("mint_authority") if onchain else None,
            freeze_authority=onchain.get("freeze_authority") if onchain else None,
            mint_authority_revoked=onchain.get("mint_authority_revoked") if onchain else None,
            freeze_authority_revoked=onchain.get("freeze_authority_revoked") if onchain else None,
            metadata_uri=meta.get("metadata_uri")
            if isinstance(meta.get("metadata_uri"), str)
            else None,
        )
        await self.publisher.publish(
            "chain.token.discovered",
            {
                "chain": "solana",
                "address": mint,
                "symbol": token.symbol,
                "source": meta.get("source"),
            },
            idempotency_key=f"token:solana:{mint}",
            correlation_id=correlation_id,
        )

        deployer = None
        dev = meta.get("dev")
        if isinstance(dev, str) and dev and dev != "11111111111111111111111111111111":
            deployer = await self.store.upsert_wallet("solana", dev, label="deployer")

        launchpad = meta.get("launchpad")
        if isinstance(launchpad, str) and launchpad:
            launched_at = _ts_from_iso(meta.get("created")) or _ts_from_unix(meta.get("created"))
            await self.store.upsert_launch(
                "solana",
                token,
                launchpad=launchpad,
                deployer=deployer,
                launched_at=launched_at,
            )
            await self.publisher.publish(
                "chain.launch.discovered",
                {"chain": "solana", "address": mint, "launchpad": launchpad},
                idempotency_key=f"launch:solana:{mint}",
                correlation_id=correlation_id,
            )

        try:
            pairs = await self.dexscreener.token_pairs("solana", mint)
        except ProviderError:
            pairs = []
        for pair_row in pairs[:5]:
            await self._persist_dexscreener_pair("solana", pair_row, correlation_id)

        if deployer is not None and ingest_balances:
            await self._ingest_wallet_balances(adapter, deployer.address, correlation_id)

    async def _ingest_jupiter_prices(self, mints: list[str], correlation_id: uuid.UUID) -> None:
        if not mints:
            return
        try:
            payload = await self.jupiter.prices(mints)
        except ProviderError as exc:
            logger.warning("jupiter_price_lookup_failed", error=str(exc))
            return
        for mint, row in payload.items():
            if not isinstance(mint, str) or not isinstance(row, dict):
                continue
            price = row.get("usdPrice")
            liquidity = row.get("liquidity")
            if price is None and liquidity is None:
                continue
            token = await self.store.upsert_token("solana", mint)
            await self.store.record_performance(
                token,
                source="jupiter",
                price_usd=price,
                liquidity_usd=liquidity,
            )
            await self.publisher.publish(
                "chain.token.priced",
                {
                    "chain": "solana",
                    "address": mint,
                    "source": "jupiter",
                    "price_usd": price,
                },
                idempotency_key=f"price:solana:{mint}:{utcnow().strftime('%Y%m%d%H%M')}",
                correlation_id=correlation_id,
            )

    async def _ingest_venue_pools(self, correlation_id: uuid.UUID) -> None:
        raydium_pools = await self._safe_list(lambda: self.raydium.pools(page_size=8), "raydium")
        newest_raydium = await self._safe_list(
            lambda: self.raydium.pools(page_size=8, sort_field="liquidity"),
            "raydium",
        )
        seen_pools = {row.get("id") or row.get("poolId") for row in raydium_pools}
        for row in newest_raydium:
            pool_id = row.get("id") or row.get("poolId")
            if pool_id not in seen_pools:
                raydium_pools.append(row)
                seen_pools.add(pool_id)
        for row in raydium_pools:
            mint_a = _nested_address(row.get("mintA") or row.get("mint1"))
            mint_b = _nested_address(row.get("mintB") or row.get("mint2"))
            pool_id = row.get("id") or row.get("poolId")
            if isinstance(pool_id, str) and mint_a and mint_b:
                await self._persist_pool_pair(
                    pool_address=pool_id,
                    dex="raydium",
                    mint_a=mint_a,
                    mint_b=mint_b,
                    symbol_a=_nested_symbol(row.get("mintA")),
                    symbol_b=_nested_symbol(row.get("mintB")),
                    pool_type=str(row.get("type") or row.get("pooltype") or "raydium"),
                    correlation_id=correlation_id,
                    price=row.get("price"),
                    liquidity=row.get("tvl") or row.get("liquidity"),
                )

        orca_pools = await self._safe_list(lambda: self.orca.pools(limit=8), "orca")
        for row in orca_pools:
            mint_a = row.get("tokenMintA")
            mint_b = row.get("tokenMintB")
            pool_id = row.get("address")
            if isinstance(pool_id, str) and isinstance(mint_a, str) and isinstance(mint_b, str):
                await self._persist_pool_pair(
                    pool_address=pool_id,
                    dex="orca",
                    mint_a=mint_a,
                    mint_b=mint_b,
                    pool_type="whirlpool",
                    correlation_id=correlation_id,
                    liquidity=row.get("tvlUsdc") or row.get("liquidity"),
                )

        meteora_pools = await self._safe_list(lambda: self.meteora.pools(page_size=8), "meteora")
        for row in meteora_pools:
            raw_x = row.get("token_x")
            raw_y = row.get("token_y")
            token_x = raw_x if isinstance(raw_x, dict) else {}
            token_y = raw_y if isinstance(raw_y, dict) else {}
            mint_a = token_x.get("address")
            mint_b = token_y.get("address")
            pool_id = row.get("address")
            symbol_a = token_x.get("symbol")
            symbol_b = token_y.get("symbol")
            if isinstance(pool_id, str) and isinstance(mint_a, str) and isinstance(mint_b, str):
                await self._persist_pool_pair(
                    pool_address=pool_id,
                    dex="meteora",
                    mint_a=mint_a,
                    mint_b=mint_b,
                    symbol_a=symbol_a if isinstance(symbol_a, str) else None,
                    symbol_b=symbol_b if isinstance(symbol_b, str) else None,
                    pool_type="dlmm",
                    correlation_id=correlation_id,
                    liquidity=row.get("liquidity") or row.get("tvl"),
                )

        adapter = self.adapters["solana"]
        if isinstance(adapter, SolanaAdapter) and raydium_pools:
            pool_id = raydium_pools[0].get("id")
            if isinstance(pool_id, str):
                await self._ingest_pool_transactions(adapter, pool_id, correlation_id)

    async def _persist_pool_pair(
        self,
        *,
        pool_address: str,
        dex: str,
        mint_a: str,
        mint_b: str,
        correlation_id: uuid.UUID,
        symbol_a: str | None = None,
        symbol_b: str | None = None,
        pool_type: str | None = None,
        price: object = None,
        liquidity: object = None,
    ) -> None:
        token_a = await self.store.upsert_token("solana", mint_a, symbol=symbol_a)
        token_b = await self.store.upsert_token("solana", mint_b, symbol=symbol_b)
        pair = await self.store.upsert_pair(
            "solana",
            pair_address=pool_address,
            venue=dex,
            base=token_a,
            quote=token_b,
        )
        pool = await self.store.upsert_pool(
            "solana",
            pool_address=pool_address,
            dex=dex,
            token_a=token_a,
            token_b=token_b,
            pair=pair,
            pool_type=pool_type,
        )
        await self.store.record_performance(
            token_a,
            source=dex,
            price_usd=price,
            liquidity_usd=liquidity,
        )
        await self.publisher.publish(
            "chain.pool.discovered",
            {"chain": "solana", "pool": pool.pool_address, "dex": dex},
            idempotency_key=f"pool:solana:{pool_address}",
            correlation_id=correlation_id,
        )
        if pair is not None:
            await self.publisher.publish(
                "chain.pair.discovered",
                {"chain": "solana", "pair": pair.pair_address, "venue": dex},
                idempotency_key=f"pair:solana:{pair.pair_address}",
                correlation_id=correlation_id,
            )

    async def _persist_dexscreener_pair(
        self, slug: str, row: dict[str, Any], correlation_id: uuid.UUID
    ) -> None:
        pair_address = row.get("pairAddress")
        raw_base = row.get("baseToken")
        raw_quote = row.get("quoteToken")
        base = raw_base if isinstance(raw_base, dict) else {}
        quote = raw_quote if isinstance(raw_quote, dict) else {}
        base_addr = base.get("address")
        quote_addr = quote.get("address")
        if not (
            isinstance(pair_address, str)
            and isinstance(base_addr, str)
            and isinstance(quote_addr, str)
        ):
            return
        base_symbol = base.get("symbol")
        base_name = base.get("name")
        quote_symbol = quote.get("symbol")
        quote_name = quote.get("name")
        token_base = await self.store.upsert_token(
            slug,
            base_addr,
            symbol=base_symbol if isinstance(base_symbol, str) else None,
            name=base_name if isinstance(base_name, str) else None,
        )
        token_quote = await self.store.upsert_token(
            slug,
            quote_addr,
            symbol=quote_symbol if isinstance(quote_symbol, str) else None,
            name=quote_name if isinstance(quote_name, str) else None,
        )
        venue = str(row.get("dexId") or "dexscreener")
        pair = await self.store.upsert_pair(
            slug,
            pair_address=pair_address,
            venue=venue,
            base=token_base,
            quote=token_quote,
            first_seen_at=_ts_from_unix(row.get("pairCreatedAt")),
        )
        await self.store.upsert_pool(
            slug,
            pool_address=pair_address,
            dex=venue,
            token_a=token_base,
            token_b=token_quote,
            pair=pair,
            pool_type=_first_label(row.get("labels")),
        )
        liquidity = row.get("liquidity") if isinstance(row.get("liquidity"), dict) else {}
        volume = row.get("volume") if isinstance(row.get("volume"), dict) else {}
        await self.store.record_performance(
            token_base,
            source="dexscreener",
            price_usd=row.get("priceUsd"),
            market_cap_usd=row.get("marketCap"),
            fdv_usd=row.get("fdv"),
            liquidity_usd=liquidity.get("usd") if isinstance(liquidity, dict) else None,
            volume_60m_usd=volume.get("h1") if isinstance(volume, dict) else None,
        )
        await self._persist_social_listings(token_base.id, row)
        await self.publisher.publish(
            "chain.pair.discovered",
            {"chain": slug, "pair": pair_address, "venue": venue},
            idempotency_key=f"pair:{slug}:{pair_address}",
            correlation_id=correlation_id,
        )

    async def _ingest_dexscreener_profiles(
        self, profiles: list[dict[str, Any]], correlation_id: uuid.UUID
    ) -> None:
        reverse = {value: key for key, value in DEXSCREENER_CHAIN_IDS.items()}
        for row in profiles[:40]:
            chain_id = row.get("chainId")
            address = row.get("tokenAddress")
            if not isinstance(chain_id, str) or not isinstance(address, str):
                continue
            slug = reverse.get(chain_id)
            if slug is None:
                continue
            await self.store.upsert_token(slug, address)
            try:
                pairs = await self.dexscreener.token_pairs(chain_id, address)
            except ProviderError:
                pairs = []
            for pair_row in pairs[:3]:
                await self._persist_dexscreener_pair(slug, pair_row, correlation_id)

    async def _ingest_pool_transactions(
        self, adapter: SolanaAdapter, pool_address: str, correlation_id: uuid.UUID
    ) -> None:
        try:
            signatures = await adapter.get_signatures_for_address(
                pool_address, limit=self.settings.ingestion_tx_limit
            )
        except ProviderError as exc:
            logger.warning("solana_signatures_failed", pool=pool_address, error=str(exc))
            return
        for item in signatures:
            signature = item.get("signature")
            if not isinstance(signature, str):
                continue
            try:
                tx = await adapter.get_transaction(signature)
            except ProviderError:
                continue
            if tx is None:
                continue
            block_time = _ts_from_unix(tx.get("block_time")) or utcnow()
            fee = tx.get("fee_lamports")
            fee_native = None
            if isinstance(fee, int):
                fee_native = Decimal(fee) / Decimal(1_000_000_000)
            recorded = await self.store.record_transaction(
                "solana",
                tx_hash=signature,
                block_time=block_time,
                status=str(tx.get("status") or "confirmed"),
                block_number=tx.get("slot") if isinstance(tx.get("slot"), int) else None,
                fee_native=fee_native,
                raw=_clip_raw(tx.get("raw") if isinstance(tx.get("raw"), dict) else None),
                chain_status=str(tx.get("status")),
            )
            if recorded is not None:
                await self.publisher.publish(
                    "chain.tx.ingested",
                    {"chain": "solana", "tx_hash": signature, "slot": tx.get("slot")},
                    idempotency_key=f"tx:solana:{signature}",
                    correlation_id=correlation_id,
                )

    async def _ingest_wallet_balances(
        self, adapter: SolanaAdapter, address: str, correlation_id: uuid.UUID
    ) -> None:
        wallet = await self.store.upsert_wallet("solana", address)
        sol_token = await self.store.upsert_token(
            "solana",
            WRAPPED_SOL,
            symbol="SOL",
            name="Wrapped SOL",
            decimals=9,
            token_standard="spl-token",  # noqa: S106
        )
        try:
            native = await adapter.get_native_balance(address)
        except ProviderError:
            native = None
        if native and native.get("lamports") is not None:
            await self.store.record_balance(
                wallet,
                sol_token,
                balance=Decimal(str(native["lamports"])),
                source="solana-rpc",
            )
        try:
            accounts = await adapter.get_token_accounts(address)
        except ProviderError:
            accounts = []
        for account in accounts[:8]:
            mint = account.get("mint")
            amount = account.get("amount")
            if not isinstance(mint, str) or amount is None:
                continue
            token = await self.store.upsert_token(
                "solana",
                mint,
                decimals=account.get("decimals")
                if isinstance(account.get("decimals"), int)
                else None,
            )
            await self.store.record_balance(
                wallet,
                token,
                balance=Decimal(str(amount)),
                source="solana-rpc",
            )
        await self.publisher.publish(
            "chain.wallet.observed",
            {"chain": "solana", "address": address},
            idempotency_key=f"wallet:solana:{address}:{utcnow().strftime('%Y%m%d%H')}",
            correlation_id=correlation_id,
        )

    async def _safe_list(self, factory: Any, provider: str) -> list[dict[str, Any]]:
        try:
            rows = await factory()
        except ProviderError as exc:
            logger.warning("provider_list_failed", provider=provider, error=str(exc))
            return []
        if not isinstance(rows, list):
            return []
        return [row for row in rows if isinstance(row, dict)]

    async def _persist_social_listings(self, token_id: uuid.UUID, pair_row: dict[str, Any]) -> None:
        listings = extract_social_listings(pair_row)
        now = utcnow()
        for item in listings:
            existing = await self.session.scalar(
                select(SocialSignal).where(
                    SocialSignal.token_id == token_id,
                    SocialSignal.platform == item["platform"],
                    SocialSignal.url == item["url"],
                )
            )
            if existing is None:
                self.session.add(
                    SocialSignal(
                        token_id=token_id,
                        platform=item["platform"],
                        url=item["url"],
                        source="dexscreener",
                        confidence=Decimal("0.6000"),
                        attributable=True,
                        evidence={
                            "listing_only": True,
                            "engagement_metrics": None,
                            "fabricated": False,
                        },
                        observed_at=now,
                    )
                )
            else:
                existing.confidence = Decimal("0.6000")
                evidence = dict(existing.evidence or {})
                evidence["last_seen_at"] = now.isoformat()
                evidence["listing_only"] = True
                evidence["engagement_metrics"] = None
                evidence["fabricated"] = False
                existing.evidence = evidence


def _nested_address(value: object) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        address = value.get("address") or value.get("mint")
        return address if isinstance(address, str) else None
    return None


def _nested_symbol(value: object) -> str | None:
    if isinstance(value, dict):
        symbol = value.get("symbol")
        return symbol if isinstance(symbol, str) else None
    return None


def _first_label(value: object) -> str | None:
    if isinstance(value, list) and value:
        first = value[0]
        return str(first)
    return None
