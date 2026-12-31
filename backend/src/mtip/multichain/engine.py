"""Persist Phase 8 multi-chain intelligence from live adapters and providers."""

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.chains.factory import DEXSCREENER_CHAIN_IDS, build_adapters
from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.chains import Chain
from mtip.db.models.deployment import DeadLetterRecord
from mtip.db.models.market import Token, TokenPerformance
from mtip.db.models.mcie import TokenIntelligenceReport
from mtip.db.models.multichain import (
    ChainExecutionReadiness,
    ChainProviderHealth,
    CrossChainOpportunity,
    CrossChainWalletRelation,
    NormalizedChainEvent,
    TokenIdentityRelation,
)
from mtip.db.models.wallets import Wallet
from mtip.ingestion.persist import IngestionStore
from mtip.intel.cross_chain import CrossChainIntel, evm_security_verdict
from mtip.multichain.adapters import build_unified_adapters
from mtip.multichain.engines import (
    MODEL_VERSION,
    PHASE8_CHAINS,
    detect_reorg,
    execution_readiness,
    freshness,
    identity_relationship,
    mae_payloads,
    normalize_event,
    opportunity_record,
    provider_failure_result,
    security_checks,
    wallet_relationship,
)
from mtip.providers.errors import ProviderError
from mtip.providers.http import HttpProvider
from mtip.providers.market import DexScreenerClient
from mtip.providers.security import GoPlusClient


class MultichainEngine:
    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        http: HttpProvider,
    ) -> None:
        self.session = session
        self.settings = settings
        self.http = http
        self.store = IngestionStore(session)
        self.adapters = build_unified_adapters(build_adapters(settings, http))
        self.dexscreener = DexScreenerClient(settings, http)
        self.goplus = GoPlusClient(settings, http)

    async def run_cycle(self) -> dict[str, Any]:
        now = utcnow()
        health = await self._probe_and_persist_health(now)
        discovered = await self._discover_tokens(health, now)
        identities = await self._persist_identity_relations(now)
        wallets = await self._persist_wallet_relations(now)
        opportunities = await self._persist_opportunities(health, now)
        readiness = await self._persist_readiness(health, now)
        await self.session.flush()
        return {
            "chains_up": sum(1 for row in health.values() if row.get("status") == "up"),
            "discovered": discovered,
            "identities": identities,
            "wallet_relations": wallets,
            "opportunities": opportunities,
            "readiness": len(readiness),
            "live_execution_authorized": False,
            "model_version": MODEL_VERSION,
        }

    async def snapshot(self) -> dict[str, Any]:
        readiness = (
            await self.session.scalars(
                select(ChainExecutionReadiness).order_by(ChainExecutionReadiness.chain)
            )
        ).all()
        health = (
            await self.session.scalars(
                select(ChainProviderHealth)
                .order_by(ChainProviderHealth.observed_at.desc())
                .limit(24)
            )
        ).all()
        events = (
            await self.session.scalars(
                select(NormalizedChainEvent)
                .order_by(NormalizedChainEvent.observed_at.desc())
                .limit(40)
            )
        ).all()
        identities = (
            await self.session.scalars(
                select(TokenIdentityRelation)
                .order_by(TokenIdentityRelation.observed_at.desc())
                .limit(40)
            )
        ).all()
        wallets = (
            await self.session.scalars(
                select(CrossChainWalletRelation)
                .order_by(CrossChainWalletRelation.observed_at.desc())
                .limit(40)
            )
        ).all()
        opportunities = (
            await self.session.scalars(
                select(CrossChainOpportunity)
                .order_by(CrossChainOpportunity.observed_at.desc())
                .limit(40)
            )
        ).all()
        return {
            "model_version": MODEL_VERSION,
            "phase8_chains": list(PHASE8_CHAINS),
            "primary_execution_network": "solana",
            "live_execution_authorized": False,
            "authorizes_trade": False,
            "readiness": [
                {
                    "chain": row.chain,
                    "ingestion": row.ingestion,
                    "intelligence": row.intelligence,
                    "security": row.security,
                    "simulation": row.simulation,
                    "execution": row.execution,
                    "live_execution_authorized": row.live_execution_authorized,
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in readiness
            ],
            "provider_health": [
                {
                    "chain": row.chain,
                    "provider": row.provider,
                    "status": row.status,
                    "evidence": row.evidence,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in health
            ],
            "events": [
                {
                    "network": row.network,
                    "tx_id": row.tx_id,
                    "block_ref": row.block_ref,
                    "provider": row.provider,
                    "confirmation": row.confirmation,
                    "chain_specific": row.chain_specific,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in events
            ],
            "identities": [
                {
                    "left_chain": row.left_chain,
                    "left_address": row.left_address,
                    "right_chain": row.right_chain,
                    "right_address": row.right_address,
                    "relationship": row.relationship,
                    "identity_claimed": row.identity_claimed,
                    "confidence": str(row.confidence) if row.confidence is not None else None,
                    "source": row.source,
                    "evidence": row.evidence,
                }
                for row in identities
            ],
            "wallets": [
                {
                    "left_chain": row.left_chain,
                    "left_address": row.left_address,
                    "right_chain": row.right_chain,
                    "right_address": row.right_address,
                    "relationship": row.relationship,
                    "ownership_verified": row.ownership_verified,
                    "inferred": row.inferred,
                    "evidence": row.evidence,
                }
                for row in wallets
            ],
            "opportunities": [
                {
                    "id": str(row.id),
                    "chain": row.chain,
                    "token": row.token,
                    "venue": row.venue,
                    "confidence": str(row.confidence) if row.confidence is not None else None,
                    "realizable_arbitrage": row.realizable_arbitrage,
                    "evidence": row.evidence,
                    "expires_at": row.expires_at.isoformat() if row.expires_at else None,
                    "observed_at": row.observed_at.isoformat(),
                }
                for row in opportunities
            ],
            "mae": mae_payloads(
                [
                    {
                        "chain": row.chain,
                        "ingestion": row.ingestion,
                    }
                    for row in readiness
                ],
                [
                    {"chain": row.chain, "token": row.token, "confidence": str(row.confidence)}
                    for row in opportunities
                ],
            ),
            "empty_reason": None
            if readiness
            else "No Phase 8 readiness records have been persisted yet.",
        }

    async def token_lookup(self, chain: str, address: str) -> dict[str, Any]:
        adapter = self.adapters.get(chain)
        if adapter is None:
            return {"found": False, "reason": "chain_not_in_phase8_scope"}
        chain_row = await self.session.scalar(select(Chain).where(Chain.slug == chain))
        persisted = None
        if chain_row is not None:
            persisted = await self.session.scalar(
                select(Token).where(Token.chain_id == chain_row.id, Token.address == address)
            )
        validation = await adapter.validate_token(address)
        relations = (
            await self.session.scalars(
                select(TokenIdentityRelation).where(
                    (
                        (TokenIdentityRelation.left_chain == chain)
                        & (TokenIdentityRelation.left_address == address)
                    )
                    | (
                        (TokenIdentityRelation.right_chain == chain)
                        & (TokenIdentityRelation.right_address == address)
                    )
                )
            )
        ).all()
        return {
            "chain": chain,
            "address": address,
            "persisted": None
            if persisted is None
            else {
                "symbol": persisted.symbol,
                "name": persisted.name,
                "decimals": persisted.decimals,
                "token_standard": persisted.token_standard,
            },
            "validation": validation,
            "relations": [
                {
                    "relationship": row.relationship,
                    "identity_claimed": row.identity_claimed,
                    "source": row.source,
                    "confidence": str(row.confidence) if row.confidence is not None else None,
                }
                for row in relations
            ],
        }

    async def wallet_activity(self, chain: str, address: str) -> dict[str, Any]:
        adapter = self.adapters.get(chain)
        if adapter is None:
            return {"available": False, "reason": "chain_not_in_phase8_scope"}
        activity = await adapter.wallet_activity(address)
        return {"chain": chain, "address": address, **activity}

    async def risk_result(self, chain: str, address: str) -> dict[str, Any]:
        adapter = self.adapters.get(chain)
        if adapter is None:
            return {"verdict": "quarantine", "reason": "chain_not_in_phase8_scope"}
        validation = await adapter.validate_token(address)
        raw_metadata = validation.get("metadata")
        metadata = raw_metadata if isinstance(raw_metadata, dict) else {}
        evm_report = None
        if chain != "solana" and adapter.chain_id_numeric is not None:
            evm_report = await self.goplus.evm_token(adapter.chain_id_numeric, address)
        checks = security_checks(
            chain=chain,
            mint_authority=metadata.get("mint_authority") if metadata else None,
            freeze_authority=metadata.get("freeze_authority") if metadata else None,
            evm_report=evm_report if isinstance(evm_report, dict) else None,
        )
        if chain != "solana":
            goplus = evm_security_verdict(evm_report if isinstance(evm_report, dict) else None)
            checks["goplus"] = goplus
            if goplus["verdict"] != "pass":
                checks["verdict"] = goplus["verdict"]
                checks["reasons"] = list(checks.get("reasons") or []) + list(goplus["reasons"])
        checks["validation"] = validation
        checks["authorizes_trade"] = False
        return checks

    async def _probe_and_persist_health(self, now: Any) -> dict[str, dict[str, Any]]:
        results: dict[str, dict[str, Any]] = {}
        for slug, adapter in self.adapters.items():
            health = await adapter.network_health()
            status = str(health.get("status") or "down")
            latest = health.get("latest") if isinstance(health.get("latest"), dict) else {}
            block_ref = None
            if isinstance(latest, dict):
                raw_ref = latest.get("slot") or latest.get("block_number")
                block_ref = str(raw_ref) if raw_ref is not None else None
            previous = await self.session.scalar(
                select(NormalizedChainEvent)
                .where(
                    NormalizedChainEvent.network == slug,
                    NormalizedChainEvent.provider == "chain_adapter",
                )
                .order_by(NormalizedChainEvent.observed_at.desc())
                .limit(1)
            )
            reorg = detect_reorg(
                previous_ref=previous.block_ref if previous is not None else None,
                current_ref=block_ref,
            )
            self.session.add(
                ChainProviderHealth(
                    chain=slug,
                    provider="chain_adapter",
                    status=status,
                    evidence={
                        "health": {
                            "status": status,
                            "endpoint": health.get("endpoint"),
                            "error": health.get("error"),
                        },
                        "reorg": reorg,
                        "metadata": adapter.chain_metadata(),
                    },
                    observed_at=now,
                )
            )
            family = adapter.chain_metadata().get("family") or "unknown"
            await self.store.save_adapter_health(
                chain_slug=slug,
                family=str(family),
                status=status,
                latest_ref=block_ref,
                detail={"source": "phase8", "health": health, "reorg": reorg},
                market_data_reliable=status == "up",
            )
            if status != "up":
                failure = provider_failure_result(str(health.get("error") or "adapter_down"))
                await self._dead_letter(slug, failure, now)
                results[slug] = {"status": "down", "latest": latest, "reorg": reorg}
                continue
            event = normalize_event(
                {
                    "chain_id": str(adapter.chain_id_numeric or slug),
                    "network": slug,
                    "tx_id": f"block:{block_ref or 'unknown'}",
                    "block_ref": block_ref,
                    "event_timestamp": now.isoformat(),
                    "provider": "chain_adapter",
                    "confirmation": "reorg_suspected"
                    if reorg.get("reorg_suspected")
                    else "observed",
                    "chain_specific": latest,
                    "event_index": 0,
                }
            )
            if event["normalized"] and event["idempotency_key"]:
                await self._upsert_event(event, now)
            results[slug] = {
                "status": "up",
                "latest": latest,
                "reorg": reorg,
                "block_ref": block_ref,
            }
        return results

    async def _discover_tokens(self, health: dict[str, dict[str, Any]], now: Any) -> int:
        try:
            profiles = await self.dexscreener.latest_profiles()
        except ProviderError as exc:
            await self._dead_letter("dexscreener", provider_failure_result(str(exc)), now)
            return 0
        reverse = {value: key for key, value in DEXSCREENER_CHAIN_IDS.items()}
        written = 0
        per_chain: dict[str, int] = defaultdict(int)
        for row in profiles:
            chain_id = row.get("chainId")
            address = row.get("tokenAddress")
            if not isinstance(chain_id, str) or not isinstance(address, str):
                continue
            slug = reverse.get(chain_id)
            if slug not in PHASE8_CHAINS:
                continue
            if health.get(slug, {}).get("status") != "up":
                continue
            if per_chain[slug] >= self.settings.multichain_discovery_limit:
                continue
            token = await self.store.upsert_token(slug, address)
            adapter = self.adapters[slug]
            validation = await adapter.validate_token(address)
            metadata = validation.get("metadata")
            if isinstance(metadata, dict):
                await self.store.upsert_token(
                    slug,
                    address,
                    symbol=metadata.get("symbol")
                    if isinstance(metadata.get("symbol"), str)
                    else None,
                    name=metadata.get("name") if isinstance(metadata.get("name"), str) else None,
                    decimals=metadata.get("decimals")
                    if isinstance(metadata.get("decimals"), int)
                    else None,
                    token_standard=metadata.get("token_standard")
                    if isinstance(metadata.get("token_standard"), str)
                    else None,
                    mint_authority=metadata.get("mint_authority")
                    if isinstance(metadata.get("mint_authority"), str)
                    else None,
                    freeze_authority=metadata.get("freeze_authority")
                    if isinstance(metadata.get("freeze_authority"), str)
                    else None,
                    mint_authority_revoked=metadata.get("mint_authority_revoked")
                    if isinstance(metadata.get("mint_authority_revoked"), bool)
                    else None,
                    freeze_authority_revoked=metadata.get("freeze_authority_revoked")
                    if isinstance(metadata.get("freeze_authority_revoked"), bool)
                    else None,
                )
            try:
                pairs = await self.dexscreener.token_pairs(chain_id, address)
            except ProviderError as exc:
                await self._dead_letter(slug, provider_failure_result(str(exc)), now)
                pairs = []
            for pair in pairs[:2]:
                await self._persist_pair(slug, token, pair)
            event = normalize_event(
                {
                    "chain_id": str(adapter.chain_id_numeric or slug),
                    "network": slug,
                    "tx_id": f"discover:{address}",
                    "block_ref": health.get(slug, {}).get("block_ref"),
                    "event_timestamp": now.isoformat(),
                    "token_id": address,
                    "provider": "dexscreener",
                    "confirmation": "indexed",
                    "chain_specific": {
                        "profile": {
                            "chainId": chain_id,
                            "tokenAddress": address,
                            "url": row.get("url"),
                        },
                        "validation": {
                            "valid": validation.get("valid"),
                            "on_chain": validation.get("on_chain"),
                        },
                    },
                }
            )
            if event["normalized"] and event["idempotency_key"]:
                await self._upsert_event(event, now)
            per_chain[slug] += 1
            written += 1
        written += await self._discover_seed_pairs(health, now, per_chain)
        return written

    async def _discover_seed_pairs(
        self,
        health: dict[str, dict[str, Any]],
        now: Any,
        per_chain: dict[str, int],
    ) -> int:
        """Fill chains missing from the latest profile window with live pair data."""
        seeds = {
            "ethereum": (
                "ethereum",
                "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2",
            ),
            "bnb": ("bsc", "0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c"),
            "base": ("base", "0x4200000000000000000000000000000000000006"),
            "arbitrum": (
                "arbitrum",
                "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1",
            ),
            "polygon": (
                "polygon",
                "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270",
            ),
        }
        written = 0
        for slug, (chain_id, address) in seeds.items():
            if health.get(slug, {}).get("status") != "up":
                continue
            if per_chain.get(slug, 0) > 0:
                continue
            try:
                pairs = await self.dexscreener.token_pairs(chain_id, address)
            except ProviderError as exc:
                await self._dead_letter(slug, provider_failure_result(str(exc)), now)
                continue
            if not pairs:
                continue
            token = await self.store.upsert_token(slug, address)
            adapter = self.adapters[slug]
            validation = await adapter.validate_token(address)
            for pair in pairs[:2]:
                await self._persist_pair(slug, token, pair)
            event = normalize_event(
                {
                    "chain_id": str(adapter.chain_id_numeric or slug),
                    "network": slug,
                    "tx_id": f"seed:{address}",
                    "block_ref": health.get(slug, {}).get("block_ref"),
                    "event_timestamp": now.isoformat(),
                    "token_id": address,
                    "provider": "dexscreener",
                    "confirmation": "indexed",
                    "chain_specific": {
                        "seed_token": address,
                        "pair_count": len(pairs),
                        "validation": {
                            "valid": validation.get("valid"),
                            "on_chain": validation.get("on_chain"),
                        },
                    },
                }
            )
            if event["normalized"] and event["idempotency_key"]:
                await self._upsert_event(event, now)
            written += 1
        return written

    async def _persist_pair(self, slug: str, token: Token, pair: dict[str, Any]) -> None:
        raw_base = pair.get("baseToken")
        raw_quote = pair.get("quoteToken")
        base = raw_base if isinstance(raw_base, dict) else {}
        quote = raw_quote if isinstance(raw_quote, dict) else {}
        base_addr = base.get("address")
        quote_addr = quote.get("address")
        pair_address = pair.get("pairAddress")
        if not (
            isinstance(base_addr, str)
            and isinstance(quote_addr, str)
            and isinstance(pair_address, str)
        ):
            return
        token_base = await self.store.upsert_token(
            slug,
            base_addr,
            symbol=base.get("symbol") if isinstance(base.get("symbol"), str) else None,
            name=base.get("name") if isinstance(base.get("name"), str) else None,
        )
        token_quote = await self.store.upsert_token(
            slug,
            quote_addr,
            symbol=quote.get("symbol") if isinstance(quote.get("symbol"), str) else None,
            name=quote.get("name") if isinstance(quote.get("name"), str) else None,
        )
        venue = str(pair.get("dexId") or "dexscreener")
        stored_pair = await self.store.upsert_pair(
            slug,
            pair_address=pair_address,
            venue=venue,
            base=token_base,
            quote=token_quote,
        )
        await self.store.upsert_pool(
            slug,
            pool_address=pair_address,
            dex=venue,
            token_a=token_base,
            token_b=token_quote,
            pair=stored_pair,
        )
        liquidity = pair.get("liquidity") if isinstance(pair.get("liquidity"), dict) else {}
        volume = pair.get("volume") if isinstance(pair.get("volume"), dict) else {}
        # DexScreener price, market cap, and FDV describe the pair base token.
        await self.store.record_performance(
            token_base,
            source="dexscreener",
            price_usd=pair.get("priceUsd"),
            market_cap_usd=pair.get("marketCap"),
            fdv_usd=pair.get("fdv"),
            liquidity_usd=liquidity.get("usd") if isinstance(liquidity, dict) else None,
            volume_60m_usd=volume.get("h1") if isinstance(volume, dict) else None,
        )

    async def _persist_identity_relations(self, now: Any) -> int:
        await CrossChainIntel(self.session).correlate()
        tokens = (await self.session.scalars(select(Token).limit(400))).all()
        chains = {row.id: row.slug for row in (await self.session.scalars(select(Chain))).all()}
        by_symbol: dict[str, list[Token]] = defaultdict(list)
        for token in tokens:
            if token.symbol:
                by_symbol[token.symbol.upper()].append(token)
        written = 0
        for members in by_symbol.values():
            for index, left in enumerate(members):
                for right in members[index + 1 :]:
                    left_chain = chains.get(left.chain_id)
                    right_chain = chains.get(right.chain_id)
                    if not left_chain or not right_chain or left_chain == right_chain:
                        continue
                    if left_chain not in PHASE8_CHAINS or right_chain not in PHASE8_CHAINS:
                        continue
                    relation = identity_relationship(
                        left_chain=left_chain,
                        left_address=left.address,
                        right_chain=right_chain,
                        right_address=right.address,
                        shared_symbol=left.symbol,
                        bridge_evidence=None,
                        wrapped_evidence=None,
                    )
                    existing = await self.session.scalar(
                        select(TokenIdentityRelation).where(
                            TokenIdentityRelation.left_chain == left_chain,
                            TokenIdentityRelation.left_address == left.address,
                            TokenIdentityRelation.right_chain == right_chain,
                            TokenIdentityRelation.right_address == right.address,
                            TokenIdentityRelation.relationship == relation["relationship"],
                        )
                    )
                    row = existing or TokenIdentityRelation(
                        left_chain=left_chain,
                        left_address=left.address,
                        right_chain=right_chain,
                        right_address=right.address,
                        relationship=str(relation["relationship"]),
                        source=str(relation["source"]),
                        observed_at=now,
                    )
                    row.identity_claimed = bool(relation["identity_claimed"])
                    row.confidence = (
                        Decimal(str(relation["confidence"]))
                        if relation.get("confidence") is not None
                        else None
                    )
                    row.source = str(relation["source"])
                    row.evidence = relation
                    row.observed_at = now
                    if existing is None:
                        self.session.add(row)
                    written += 1
                    if written >= 80:
                        return written
        return written

    async def _persist_wallet_relations(self, now: Any) -> int:
        wallets = (await self.session.scalars(select(Wallet).limit(300))).all()
        chains = {row.id: row.slug for row in (await self.session.scalars(select(Chain))).all()}
        by_address: dict[str, list[Wallet]] = defaultdict(list)
        for wallet in wallets:
            by_address[wallet.address.lower()].append(wallet)
        written = 0
        for members in by_address.values():
            for index, left in enumerate(members):
                for right in members[index + 1 :]:
                    left_chain = chains.get(left.chain_id)
                    right_chain = chains.get(right.chain_id)
                    if not left_chain or not right_chain or left_chain == right_chain:
                        continue
                    if left_chain not in PHASE8_CHAINS or right_chain not in PHASE8_CHAINS:
                        continue
                    label = None
                    if left.is_infrastructure or right.is_infrastructure:
                        label = "infrastructure"
                    relation = wallet_relationship(
                        same_address=True,
                        shared_funder=None,
                        funder_label=label,
                        bridge_observed=False,
                    )
                    existing = await self.session.scalar(
                        select(CrossChainWalletRelation).where(
                            CrossChainWalletRelation.left_chain == left_chain,
                            CrossChainWalletRelation.left_address == left.address,
                            CrossChainWalletRelation.right_chain == right_chain,
                            CrossChainWalletRelation.right_address == right.address,
                            CrossChainWalletRelation.relationship == relation["relationship"],
                        )
                    )
                    row = existing or CrossChainWalletRelation(
                        left_chain=left_chain,
                        left_address=left.address,
                        right_chain=right_chain,
                        right_address=right.address,
                        relationship=str(relation["relationship"]),
                        observed_at=now,
                    )
                    row.ownership_verified = False
                    row.inferred = bool(relation["inferred"])
                    row.evidence = relation
                    row.observed_at = now
                    if existing is None:
                        self.session.add(row)
                    written += 1
        return written

    async def _persist_opportunities(self, health: dict[str, dict[str, Any]], now: Any) -> int:
        chains = {row.id: row.slug for row in (await self.session.scalars(select(Chain))).all()}
        tokens = (await self.session.scalars(select(Token).limit(200))).all()
        written = 0
        for token in tokens:
            slug = chains.get(token.chain_id)
            if slug not in PHASE8_CHAINS:
                continue
            if health.get(slug, {}).get("status") != "up":
                continue
            perf = await self.session.scalar(
                select(TokenPerformance)
                .where(TokenPerformance.token_id == token.id)
                .order_by(TokenPerformance.observed_at.desc())
                .limit(1)
            )
            report = await self.session.scalar(
                select(TokenIntelligenceReport).where(TokenIntelligenceReport.token_id == token.id)
            )
            data_freshness = freshness(
                perf.observed_at if perf is not None else None,
                now,
                self.settings.multichain_max_data_age_seconds,
            )
            record = opportunity_record(
                chain=slug,
                token=token.address,
                venue=None,
                liquidity_usd=Decimal(perf.liquidity_usd)
                if perf is not None and perf.liquidity_usd is not None
                else None,
                freshness=data_freshness,
                security_verdict=report.verdict if report is not None else None,
                price_divergence=None,
                bridge_cost_verified=False,
                fees_verified=False,
                liquidity_verified=False,
            )
            existing = await self.session.scalar(
                select(CrossChainOpportunity)
                .where(
                    CrossChainOpportunity.chain == slug,
                    CrossChainOpportunity.token == token.address,
                )
                .order_by(CrossChainOpportunity.observed_at.desc())
                .limit(1)
            )
            row = existing or CrossChainOpportunity(
                chain=slug,
                token=token.address,
                observed_at=now,
            )
            row.venue = record.get("venue") if isinstance(record.get("venue"), str) else None
            row.confidence = Decimal(str(record["confidence"]))
            row.realizable_arbitrage = False
            row.evidence = record
            row.expires_at = now + timedelta(minutes=15)
            row.observed_at = now
            if existing is None:
                self.session.add(row)
            written += 1
            if written >= 60:
                break
        return written

    async def _persist_readiness(
        self, health: dict[str, dict[str, Any]], now: Any
    ) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for slug in PHASE8_CHAINS:
            adapter = self.adapters.get(slug)
            adapter_up = health.get(slug, {}).get("status") == "up"
            flags = adapter.capabilities.as_dict() if adapter is not None else {}
            record = execution_readiness(
                chain=slug,
                adapter_up=adapter_up,
                quote_available=bool(flags.get("quote")) and adapter_up,
                simulation_supported=bool(flags.get("simulation")),
                live_trading_enabled=self.settings.live_trading_enabled,
                security_passed=False,
            )
            existing = await self.session.scalar(
                select(ChainExecutionReadiness).where(ChainExecutionReadiness.chain == slug)
            )
            row = existing or ChainExecutionReadiness(chain=slug, observed_at=now)
            row.ingestion = str(record["ingestion"])
            row.intelligence = str(record["intelligence"])
            row.security = str(record["security"])
            row.simulation = str(record["simulation"])
            row.execution = str(record["execution"])
            row.live_execution_authorized = False
            row.evidence = {
                **record,
                "capability_flags_are_not_operational_proof": True,
                "wallet_history": flags.get("wallet_history"),
                "health": health.get(slug),
            }
            row.observed_at = now
            if existing is None:
                self.session.add(row)
            rows.append(record)
        return rows

    async def _upsert_event(self, event: dict[str, Any], now: Any) -> None:
        key = str(event["idempotency_key"])
        existing = await self.session.scalar(
            select(NormalizedChainEvent).where(NormalizedChainEvent.idempotency_key == key)
        )
        if existing is not None:
            existing.confirmation = str(event.get("confirmation") or existing.confirmation)
            existing.chain_specific = event.get("chain_specific") or existing.chain_specific
            existing.observed_at = now
            return
        self.session.add(
            NormalizedChainEvent(
                idempotency_key=key,
                chain_id=str(event.get("chain_id")) if event.get("chain_id") else None,
                network=str(event["network"]),
                tx_id=str(event.get("tx_id")) if event.get("tx_id") else None,
                block_ref=str(event.get("block_ref")) if event.get("block_ref") else None,
                wallet_address=(
                    str(event["wallet_address"]) if event.get("wallet_address") else None
                ),
                token_id=str(event["token_id"]) if event.get("token_id") else None,
                provider=str(event["provider"]),
                confirmation=str(event.get("confirmation") or "unverified"),
                chain_specific=event.get("chain_specific") or {},
                observed_at=now,
            )
        )

    async def _dead_letter(self, chain: str, failure: dict[str, Any], now: Any) -> None:
        key = f"phase8:{chain}:{now.strftime('%Y%m%d%H%M')}"
        existing = await self.session.scalar(
            select(DeadLetterRecord).where(DeadLetterRecord.idempotency_key == key)
        )
        if existing is not None:
            return
        self.session.add(
            DeadLetterRecord(
                event_type="phase8.provider_failure",
                idempotency_key=key[:128],
                payload={"chain": chain, **failure},
                reason=str(failure.get("reason") or "provider_unavailable")[:1024],
                status="pending",
            )
        )
