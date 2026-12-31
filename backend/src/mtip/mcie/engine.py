"""One MCIE cycle: discover, verify security, screen, persist, publish."""

from __future__ import annotations

import asyncio
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.chains.solana.adapter import TOKEN_2022_PROGRAM, TOKEN_PROGRAM, WRAPPED_SOL, SolanaAdapter
from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.market import LiquidityPool, Token, TokenLaunch, TokenPerformance, TradingPair
from mtip.db.models.mcie import TokenIntelligenceReport
from mtip.db.models.wallets import Wallet
from mtip.ingestion.persist import IngestionStore
from mtip.ingestion.publisher import IngestionPublisher
from mtip.logging import get_logger
from mtip.mcie.discovery import (
    early_activity,
    liquidity_change,
    migration_status,
    tag_narratives,
    unusual_flow,
    volume_acceleration,
)
from mtip.mcie.inspect import (
    INFRA_OWNERS,
    concentration_from_holders,
    developer_history_from_providers,
    inspect_mint_account,
    inspect_sellability,
    inspect_volume,
)
from mtip.mcie.persist import McieStore
from mtip.mcie.screening import ScreeningThresholds, screen_token
from mtip.mcie.types import NOT_APPLICABLE, VERIFIED, check, unverified
from mtip.mcie.venues import known_dex_venues, known_launchpads
from mtip.providers.errors import ProviderError
from mtip.providers.market import DexScreenerClient, JupiterClient, PumpFunClient
from mtip.providers.security import BubblemapsClient, GoPlusClient, RugCheckClient, SolscanClient

logger = get_logger(__name__)
SYSTEM_PROGRAM = "11111111111111111111111111111111"
INCINERATOR = "1nc1nerator11111111111111111111111111111111"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT_MINT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
QUOTE_MINTS = frozenset({WRAPPED_SOL, USDC_MINT, USDT_MINT})


def pairs_for_mint(pairs: list[dict[str, Any]], mint: str) -> list[dict[str, Any]]:
    matched: list[dict[str, Any]] = []
    for pair in pairs:
        raw_base = pair.get("baseToken")
        base = raw_base if isinstance(raw_base, dict) else {}
        if base.get("address") == mint:
            matched.append(pair)
    return matched


def jupiter_row_for_mint(
    rows: list[dict[str, Any]],
    mint: str,
) -> dict[str, Any] | None:
    for row in rows:
        if row.get("id") == mint:
            return row
    return None


def _signature_wallets(signatures: list[dict[str, Any]]) -> list[str] | None:
    wallets: list[str] = []
    for row in signatures:
        wallet = row.get("wallet")
        if not isinstance(wallet, str) or not wallet:
            return None
        wallets.append(wallet)
    return wallets


def _fee_payer(transaction: dict[str, Any] | None) -> str | None:
    if not isinstance(transaction, dict):
        return None
    raw = transaction.get("raw")
    if not isinstance(raw, dict):
        return None
    body = raw.get("transaction")
    if not isinstance(body, dict):
        return None
    message = body.get("message")
    if not isinstance(message, dict):
        return None
    keys = message.get("accountKeys")
    if not isinstance(keys, list) or not keys:
        return None
    first = keys[0]
    if isinstance(first, str) and first:
        return first
    if isinstance(first, dict) and isinstance(first.get("pubkey"), str):
        return str(first["pubkey"])
    return None


def _int_slots(signatures: list[dict[str, Any]]) -> list[int]:
    slots: list[int] = []
    for row in signatures:
        slot = row.get("slot")
        if isinstance(slot, int):
            slots.append(slot)
    return slots


def _decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


class McieEngine:
    def __init__(
        self,
        settings: Settings,
        session: AsyncSession,
        adapter: SolanaAdapter,
        publisher: IngestionPublisher,
        dexscreener: DexScreenerClient,
        jupiter: JupiterClient,
        pumpfun: PumpFunClient,
        rugcheck: RugCheckClient,
        goplus: GoPlusClient,
        solscan: SolscanClient,
        bubblemaps: BubblemapsClient,
    ) -> None:
        self.settings = settings
        self.session = session
        self.adapter = adapter
        self.publisher = publisher
        self.dexscreener = dexscreener
        self.jupiter = jupiter
        self.pumpfun = pumpfun
        self.rugcheck = rugcheck
        self.goplus = goplus
        self.solscan = solscan
        self.bubblemaps = bubblemaps
        self.store = McieStore(session)
        self.ingest = IngestionStore(session)

    async def run_cycle(self) -> dict[str, Any]:
        correlation_id = uuid.uuid4()
        thresholds = await self.store.load_thresholds(self.settings)
        discovered = await self._discover_structure(correlation_id)
        tokens = await self._tokens_for_cycle()
        token_ids = [token.id for token in tokens]
        queued = len(token_ids)
        await self.session.commit()
        assessed = 0
        for token_id in token_ids:
            mint = None
            try:
                token = await self.session.get(Token, token_id)
                if token is None:
                    continue
                mint = token.address
                await self.assess_token(token, thresholds, correlation_id)
                await self.session.commit()
                assessed += 1
            except Exception as exc:  # noqa: BLE001
                await self.session.rollback()
                logger.error("mcie_assess_failed", mint=mint, error=str(exc))
        await self.ingest.save_checkpoint(
            worker_name="mtip-mcie",
            chain_slug="platform",
            cursor=utcnow().isoformat(),
            detail={
                "assessed": assessed,
                "queued": queued,
                "discovered": discovered,
                "launchpads": list(known_launchpads()),
                "venues": list(known_dex_venues()),
            },
        )
        await self.session.commit()
        logger.info("mcie_cycle_complete", assessed=assessed, queued=queued)
        return {"assessed": assessed, "queued": queued, "discovered": discovered}

    async def _discover_structure(self, correlation_id: uuid.UUID) -> int:
        chain = await self.store.chain("solana")
        recorded = 0
        pairs = (
            await self.session.scalars(
                select(TradingPair)
                .where(TradingPair.chain_id == chain.id)
                .order_by(TradingPair.created_at.desc())
                .limit(25)
            )
        ).all()
        for pair in pairs:
            row = await self.store.record_signal(
                chain_id=chain.id,
                token_id=pair.base_token_id,
                signal_type="trading_pair",
                idempotency_key=f"pair:{pair.pair_address}",
                source=pair.venue,
                detail={"pair_address": pair.pair_address, "venue": pair.venue},
            )
            if row is not None:
                recorded += 1
                await self.publisher.publish(
                    "mcie.discovery.signal",
                    {
                        "signal_type": "trading_pair",
                        "pair_address": pair.pair_address,
                        "venue": pair.venue,
                    },
                    idempotency_key=f"mcie:pair:{pair.pair_address}",
                    correlation_id=correlation_id,
                )
        pools = (
            await self.session.scalars(
                select(LiquidityPool)
                .where(LiquidityPool.chain_id == chain.id)
                .order_by(LiquidityPool.created_at.desc())
                .limit(25)
            )
        ).all()
        for pool in pools:
            row = await self.store.record_signal(
                chain_id=chain.id,
                token_id=pool.token_a_id,
                signal_type="liquidity_pool",
                idempotency_key=f"pool:{pool.pool_address}",
                source=pool.dex,
                detail={
                    "pool_address": pool.pool_address,
                    "dex": pool.dex,
                    "lp_mint": pool.lp_mint,
                },
            )
            if row is not None:
                recorded += 1
                await self.publisher.publish(
                    "mcie.discovery.signal",
                    {
                        "signal_type": "liquidity_pool",
                        "pool_address": pool.pool_address,
                        "dex": pool.dex,
                    },
                    idempotency_key=f"mcie:pool:{pool.pool_address}",
                    correlation_id=correlation_id,
                )
        return recorded

    async def _tokens_for_cycle(self) -> list[Token]:
        chain = await self.store.chain("solana")
        stmt = (
            select(Token)
            .where(Token.chain_id == chain.id, Token.address.notin_(QUOTE_MINTS))
            .order_by(Token.updated_at.desc())
            .limit(max(self.settings.mcie_token_limit * 8, self.settings.mcie_token_limit))
        )
        tokens = list((await self.session.scalars(stmt)).all())
        token_ids = [token.id for token in tokens]
        reports: dict[uuid.UUID, TokenIntelligenceReport] = {}
        if token_ids:
            reports = {
                row.token_id: row
                for row in (
                    await self.session.scalars(
                        select(TokenIntelligenceReport).where(
                            TokenIntelligenceReport.token_id.in_(token_ids)
                        )
                    )
                ).all()
            }
        fresh: list[Token] = []
        stale: list[Token] = []
        cutoff = utcnow().timestamp() - self.settings.mcie_reassess_seconds
        for token in tokens:
            report = reports.get(token.id)
            if report is None:
                fresh.append(token)
            elif report.assessed_at.timestamp() < cutoff:
                stale.append(token)
        return (fresh + stale)[: self.settings.mcie_token_limit]

    async def assess_token(
        self,
        token: Token,
        thresholds: ScreeningThresholds,
        correlation_id: uuid.UUID,
    ) -> TokenIntelligenceReport:
        mint_meta = None
        try:
            mint_meta = await self.adapter.get_token_metadata(token.address)
        except ProviderError as exc:
            logger.warning("mcie_mint_lookup_failed", mint=token.address, error=str(exc))
        if mint_meta:
            token.mint_authority = mint_meta.get("mint_authority")
            token.freeze_authority = mint_meta.get("freeze_authority")
            token.mint_authority_revoked = mint_meta.get("mint_authority_revoked")
            token.freeze_authority_revoked = mint_meta.get("freeze_authority_revoked")
            token.token_standard = mint_meta.get("token_standard")
            if isinstance(mint_meta.get("decimals"), int):
                token.decimals = mint_meta["decimals"]

        checks = inspect_mint_account(mint_meta)
        gathered = await asyncio.gather(
            self._safe(lambda: self.pumpfun.coin(token.address)),
            self.rugcheck.report(token.address),
            self.goplus.solana_token(token.address),
            self.solscan.token_meta(token.address),
            self.bubblemaps.map_data(token.address),
            self._safe_list(lambda: self.dexscreener.token(token.address)),
            self._safe_list(lambda: self.jupiter.token_search(token.address)),
        )
        pump = gathered[0] if isinstance(gathered[0], dict) else None
        rug = gathered[1] if isinstance(gathered[1], dict) else None
        goplus = gathered[2] if isinstance(gathered[2], dict) else None
        solscan = gathered[3] if isinstance(gathered[3], dict) else None
        bubble = gathered[4] if isinstance(gathered[4], dict) else None
        pair_rows = gathered[5] if isinstance(gathered[5], list) else []
        jupiter_rows = gathered[6] if isinstance(gathered[6], list) else []
        pairs = pairs_for_mint(pair_rows, token.address)
        jupiter_row = jupiter_row_for_mint(jupiter_rows, token.address)

        holder_check, holder_rows = await self._holder_check(token, mint_meta, pump)
        checks["holder_concentration"] = holder_check
        checks["sellability"] = await self._sellability(token)
        checks["honeypot"] = checks["sellability"]
        volume_usd, volume_source, market = self._market_snapshot(pairs, pump, jupiter_row)
        checks["volume_60m"] = inspect_volume(volume_usd, source=volume_source)
        checks["lp_lock_or_burn"] = await self._lp_check(token, pump, rug)
        checks["liquidity_withdrawal_risk"] = checks["lp_lock_or_burn"]
        developer = await self._developer_check(token, pump, rug, goplus, jupiter_row)
        checks["developer_history"] = developer
        bundled = await self._bundled_check(token, pump)
        checks["bundled_launch"] = bundled
        checks["sniper_wallets"] = await self._sniper_check(token, pump)
        checks["wash_trading"] = self._wash_check(pairs)
        checks["insider_allocation"] = self._insider_check(rug, jupiter_row, holder_check)
        checks["provider_corroboration"] = self._provider_check(rug, goplus, solscan, bubble)

        launch = await self.session.scalar(
            select(TokenLaunch).where(TokenLaunch.token_id == token.id)
        )
        if launch is not None and bundled.get("status") == VERIFIED:
            launch.bundled_launch = bundled.get("passed") is False
        venues = await self._venues(token)
        discovery = await self._discovery(
            token, launch, pairs, pump, venues, market, correlation_id
        )
        await self.ingest.record_performance(
            token,
            source="mcie",
            market_cap_usd=market.get("market_cap_usd"),
            fdv_usd=market.get("fdv_usd"),
            liquidity_usd=market.get("liquidity_usd"),
            volume_60m_usd=market.get("volume_60m_usd"),
        )
        assessment = {"checks": checks}
        screening = screen_token(assessment, thresholds)
        risk = (
            "high"
            if screening["verdict"] == "reject"
            else "unknown"
            if screening["verdict"] == "quarantine"
            else "screened"
        )
        report = await self.store.upsert_report(
            token,
            verdict=screening["verdict"],
            market_cap_usd=_decimal(market.get("market_cap_usd")),
            fdv_usd=_decimal(market.get("fdv_usd")),
            liquidity_usd=_decimal(market.get("liquidity_usd")),
            volume_60m_usd=_decimal(market.get("volume_60m_usd")),
            holder_distribution=holder_check.get("evidence") or {},
            security_assessment=assessment,
            developer_reputation=developer,
            screening=screening,
            discovery=discovery,
            wallet_activity={
                "holders_observed": len(holder_rows),
                "early": bundled.get("evidence"),
            },
            risk_classification=risk,
        )
        await self.publisher.publish(
            "mcie.token.assessed",
            {
                "chain": "solana",
                "address": token.address,
                "verdict": screening["verdict"],
                "risk_classification": risk,
            },
            idempotency_key=f"mcie:assess:{token.address}:{report.assessed_at.strftime('%Y%m%d%H%M')}",
            correlation_id=correlation_id,
        )
        if screening["verdict"] != "pass":
            await self.publisher.publish(
                "mcie.screening.blocked",
                {
                    "chain": "solana",
                    "address": token.address,
                    "verdict": screening["verdict"],
                    "reasons": screening["reasons"][:8],
                },
                idempotency_key=(
                    f"mcie:screen:{token.address}:{screening['verdict']}:"
                    f"{report.assessed_at.strftime('%Y%m%d%H')}"
                ),
                correlation_id=correlation_id,
            )
        return report

    async def _holder_check(
        self,
        token: Token,
        mint_meta: dict[str, Any] | None,
        pump: dict[str, Any] | None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        supply = _decimal((mint_meta or {}).get("supply"))
        if supply is None:
            supply_row = await self._safe(lambda: self.adapter.get_token_supply(token.address))
            supply = _decimal((supply_row or {}).get("amount"))
        if supply is None:
            return unverified("solana-rpc", "Token supply could not be read on-chain."), []

        holders: list[dict[str, Any]] = []
        source = "solana-rpc"
        largest = await self.adapter.get_token_largest_accounts(token.address)
        if largest:
            for row in largest:
                pubkey = row.get("address")
                amount = row.get("amount")
                owner = None
                if isinstance(pubkey, str):
                    parsed = await self.adapter.get_parsed_account(pubkey)
                    data = parsed.get("data") if isinstance(parsed, dict) else None
                    info = (
                        data.get("parsed", {}).get("info")
                        if isinstance(data, dict) and isinstance(data.get("parsed"), dict)
                        else None
                    )
                    if isinstance(info, dict):
                        owner = info.get("owner")
                holders.append({"owner": owner, "amount": amount, "account": pubkey})
        else:
            program = (
                TOKEN_2022_PROGRAM
                if (mint_meta or {}).get("token_standard") == "spl-token-2022"
                else TOKEN_PROGRAM
            )
            scanned = await self.adapter.get_token_accounts_by_mint(
                token.address, program_id=program
            )
            if scanned is None:
                return (
                    unverified(
                        "solana-rpc",
                        "On-chain holder scan was refused or incomplete; "
                        "concentration is unverified.",
                    ),
                    [],
                )
            holders = scanned
            source = "solana-rpc-program-accounts"

        infra = set(INFRA_OWNERS)
        if isinstance(pump, dict):
            for key in ("bonding_curve", "associated_bonding_curve", "pool_address"):
                value = pump.get(key)
                if isinstance(value, str):
                    infra.add(value)
        pools = (
            await self.session.scalars(
                select(LiquidityPool).where(
                    (LiquidityPool.token_a_id == token.id) | (LiquidityPool.token_b_id == token.id)
                )
            )
        ).all()
        for pool in pools:
            infra.add(pool.pool_address)

        result = concentration_from_holders(
            holders, supply=supply, infra_owners=infra, source=source
        )
        if result.get("status") != VERIFIED:
            return result, []
        for row in holders:
            owner = row.get("owner")
            amount = _decimal(row.get("amount"))
            if not isinstance(owner, str) or amount is None:
                continue
            wallet = await self.ingest.upsert_wallet(
                "solana",
                owner,
                label="infrastructure" if owner in infra else None,
            )
            if owner in infra:
                wallet.is_infrastructure = True
            await self.store.upsert_holder(
                token,
                wallet,
                balance=amount,
                share=(amount / supply) if supply else None,
                is_infrastructure=owner in infra,
            )
        return result, holders

    async def _sellability(self, token: Token) -> dict[str, Any]:
        decimals = token.decimals if isinstance(token.decimals, int) else 6
        amount = 10 ** max(decimals - 2, 0)
        try:
            quote = await self.jupiter.quote(
                input_mint=token.address,
                output_mint=WRAPPED_SOL,
                amount=amount,
            )
        except ProviderError as exc:
            return inspect_sellability(None, error=str(exc))
        return inspect_sellability(quote)

    def _market_snapshot(
        self,
        pairs: list[dict[str, Any]],
        pump: dict[str, Any] | None,
        jupiter_row: dict[str, Any] | None,
    ) -> tuple[object, str, dict[str, Any]]:
        market: dict[str, Any] = {}
        volume = None
        source = "unavailable"
        if pairs:
            pair = pairs[0]
            raw_volume = pair.get("volume")
            volume_obj = raw_volume if isinstance(raw_volume, dict) else {}
            volume = volume_obj.get("h1")
            source = "dexscreener"
            raw_liquidity = pair.get("liquidity")
            liquidity = raw_liquidity if isinstance(raw_liquidity, dict) else {}
            market = {
                "market_cap_usd": pair.get("marketCap"),
                "fdv_usd": pair.get("fdv"),
                "liquidity_usd": liquidity.get("usd"),
                "volume_60m_usd": volume,
                "pair_created_at": pair.get("pairCreatedAt"),
                "txns_h1": (pair.get("txns") or {}).get("h1")
                if isinstance(pair.get("txns"), dict)
                else None,
            }
        if volume is None and isinstance(pump, dict) and pump.get("volume_1h_usd") is not None:
            volume = pump.get("volume_1h_usd")
            source = "pumpfun"
            market.setdefault(
                "market_cap_usd", pump.get("usd_market_cap") or pump.get("market_cap_usd")
            )
            market.setdefault("fdv_usd", pump.get("fdv_usd"))
            market["volume_60m_usd"] = volume
            market.setdefault(
                "liquidity_usd",
                pump.get("canonical_pool_liquidity_usd") or pump.get("liquidity_usd"),
            )
        if volume is None and isinstance(jupiter_row, dict):
            raw_stats = jupiter_row.get("stats1h")
            stats = raw_stats if isinstance(raw_stats, dict) else {}
            buy = _decimal(stats.get("buyVolume"))
            sell = _decimal(stats.get("sellVolume"))
            if buy is not None or sell is not None:
                volume = (buy or Decimal("0")) + (sell or Decimal("0"))
                source = "jupiter"
                market["volume_60m_usd"] = str(volume)
            market.setdefault("market_cap_usd", jupiter_row.get("mcap"))
            market.setdefault("fdv_usd", jupiter_row.get("fdv"))
            market.setdefault("liquidity_usd", jupiter_row.get("liquidity"))
        if isinstance(pump, dict):
            if market.get("market_cap_usd") is None:
                market["market_cap_usd"] = pump.get("usd_market_cap") or pump.get("market_cap_usd")
            if market.get("fdv_usd") is None:
                market["fdv_usd"] = pump.get("fdv_usd")
            if market.get("liquidity_usd") is None:
                market["liquidity_usd"] = pump.get("canonical_pool_liquidity_usd") or pump.get(
                    "liquidity_usd"
                )
        return volume, source, market

    async def _lp_accounts(self, lp_mint: str) -> list[dict[str, Any]] | None:
        largest = await self.adapter.get_token_largest_accounts(lp_mint)
        if largest:
            holders: list[dict[str, Any]] = []
            for row in largest:
                address = row.get("address")
                owner = None
                if isinstance(address, str):
                    parsed = await self.adapter.get_parsed_account(address)
                    data = parsed.get("data") if isinstance(parsed, dict) else None
                    info = (
                        data.get("parsed", {}).get("info")
                        if isinstance(data, dict) and isinstance(data.get("parsed"), dict)
                        else None
                    )
                    owner = info.get("owner") if isinstance(info, dict) else None
                holders.append({"owner": owner, "amount": row.get("amount"), "account": address})
            return holders
        meta = await self._safe(lambda: self.adapter.get_token_metadata(lp_mint))
        program = (
            TOKEN_2022_PROGRAM
            if isinstance(meta, dict) and meta.get("token_standard") == "spl-token-2022"
            else TOKEN_PROGRAM
        )
        return await self.adapter.get_token_accounts_by_mint(lp_mint, program_id=program)

    async def _lp_check(
        self,
        token: Token,
        pump: dict[str, Any] | None,
        rug: dict[str, Any] | None,
    ) -> dict[str, Any]:
        if isinstance(pump, dict) and pump.get("complete") is False:
            curve = pump.get("bonding_curve")
            if isinstance(curve, str):
                account = await self.adapter.get_parsed_account(curve)
                if account is not None:
                    return check(
                        status=NOT_APPLICABLE,
                        passed=True,
                        source="solana-rpc+pumpfun",
                        evidence={
                            "bonding_curve": curve,
                            "complete": False,
                            "owner_program": account.get("owner"),
                        },
                        reason=(
                            "Token is still on the Pump.fun bonding curve; "
                            "LP lock is not applicable."
                        ),
                    )
            return unverified(
                "pumpfun",
                "Pump.fun reports an incomplete launch, but the bonding-curve "
                "account was not verified.",
            )

        pools = (
            await self.session.scalars(
                select(LiquidityPool).where(
                    (LiquidityPool.token_a_id == token.id) | (LiquidityPool.token_b_id == token.id)
                )
            )
        ).all()
        lp_mints = [pool.lp_mint for pool in pools if pool.lp_mint]
        if not lp_mints and isinstance(rug, dict):
            raw_markets = rug.get("markets")
            markets = raw_markets if isinstance(raw_markets, list) else []
            for market in markets:
                if isinstance(market, dict) and isinstance(market.get("mintLP"), str):
                    if market["mintLP"] != SYSTEM_PROGRAM:
                        lp_mints.append(market["mintLP"])
        if not lp_mints:
            return unverified(
                "solana-rpc",
                "No LP mint was available for independent lock or burn verification.",
            )
        lp_mint = lp_mints[0]
        lp_meta_raw = await self._safe(lambda: self.adapter.get_token_metadata(lp_mint))
        lp_meta = lp_meta_raw if isinstance(lp_meta_raw, dict) else None
        holders = await self._lp_accounts(lp_mint)
        if lp_meta is None or holders is None:
            return unverified(
                "solana-rpc",
                "LP mint state or LP holder accounts could not be read on-chain.",
                evidence={"lp_mint": lp_mint},
            )
        if any(not isinstance(row.get("owner"), str) for row in holders):
            return unverified(
                "solana-rpc",
                "LP holder owners could not be fully resolved on-chain.",
                evidence={"lp_mint": lp_mint},
            )
        burned = False
        locked = False
        owners = [str(row.get("owner")) for row in holders if isinstance(row.get("owner"), str)]
        if INCINERATOR in owners:
            burned = True
        supply = _decimal(lp_meta.get("supply"))
        if supply == 0:
            burned = True
        locker_candidates: list[str] = []
        if isinstance(rug, dict):
            raw_lockers = rug.get("lockers")
            lockers = raw_lockers if isinstance(raw_lockers, dict) else {}
            raw_locker_owners = rug.get("lockerOwners")
            locker_owners = raw_locker_owners if isinstance(raw_locker_owners, dict) else {}
            locker_candidates.extend(str(key) for key in lockers)
            locker_candidates.extend(str(key) for key in locker_owners)
        verified_lockers: list[str] = []
        for locker in locker_candidates:
            if locker in owners:
                account = await self.adapter.get_parsed_account(locker)
                if account is not None:
                    verified_lockers.append(locker)
                    locked = True
        passed = burned or locked
        for pool in pools:
            if pool.lp_mint == lp_mint and (burned or locked):
                pool.lp_burned = burned
                pool.lp_locked = locked
                pool.lock_verified_at = utcnow()
        return check(
            status=VERIFIED,
            passed=passed,
            source="solana-rpc",
            evidence={
                "lp_mint": lp_mint,
                "lp_supply": str(supply) if supply is not None else None,
                "lp_owners": owners,
                "burned": burned,
                "verified_lockers": verified_lockers,
                "rugcheck_lockers_claimed": locker_candidates,
            },
            reason=None
            if passed
            else "LP tokens were observed and neither burn nor an independent lock was verified.",
        )

    async def _developer_check(
        self,
        token: Token,
        pump: dict[str, Any] | None,
        rug: dict[str, Any] | None,
        goplus: dict[str, Any] | None,
        jupiter_row: dict[str, Any] | None,
    ) -> dict[str, Any]:
        creator = None
        if isinstance(pump, dict) and isinstance(pump.get("creator"), str):
            creator = pump["creator"]
        elif isinstance(rug, dict) and isinstance(rug.get("creator"), str):
            creator = rug["creator"]
        elif isinstance(jupiter_row, dict) and isinstance(jupiter_row.get("dev"), str):
            creator = jupiter_row["dev"]
        if not creator:
            launch = await self.session.scalar(
                select(TokenLaunch).where(TokenLaunch.token_id == token.id)
            )
            if launch and launch.deployer_wallet_id:
                wallet = await self.session.get(Wallet, launch.deployer_wallet_id)
                creator = wallet.address if wallet else None
        if not creator:
            return unverified("mcie", "Developer wallet could not be identified.")
        try:
            signatures = await self.adapter.get_signatures_for_address(creator, limit=20)
        except ProviderError as exc:
            return unverified("solana-rpc", f"Developer history lookup failed: {exc}")
        prior = (
            await self.session.scalars(
                select(TokenLaunch).where(TokenLaunch.deployer_wallet_id.is_not(None))
            )
        ).all()
        prior_count = 0
        wallet = await self.ingest.upsert_wallet("solana", creator, label="deployer")
        for launch in prior:
            if launch.deployer_wallet_id == wallet.id and launch.token_id != token.id:
                prior_count += 1
        return developer_history_from_providers(
            creator=creator,
            signature_sample=len(signatures),
            prior_launches=prior_count,
            rug=rug,
            goplus=goplus,
            jupiter_row=jupiter_row,
        )

    async def _signatures_with_wallets(
        self, signatures: list[dict[str, Any]]
    ) -> list[dict[str, Any]] | None:
        resolved: list[dict[str, Any]] = []
        for row in signatures[:12]:
            signature = row.get("signature")
            if not isinstance(signature, str):
                return None
            try:
                transaction = await self.adapter.get_transaction(signature)
            except ProviderError:
                return None
            wallet = _fee_payer(transaction)
            if wallet is None:
                return None
            resolved.append({**row, "wallet": wallet})
        return resolved

    async def _launch_signatures(
        self, token: Token, pump: dict[str, Any] | None
    ) -> list[dict[str, Any]] | None:
        address = token.address
        if isinstance(pump, dict) and isinstance(pump.get("bonding_curve"), str):
            address = pump["bonding_curve"]
        try:
            return await self.adapter.get_oldest_signatures_for_address(address)
        except ProviderError as exc:
            logger.warning("mcie_launch_signatures_failed", mint=token.address, error=str(exc))
            return None

    async def _bundled_check(self, token: Token, pump: dict[str, Any] | None) -> dict[str, Any]:
        signatures = await self._launch_signatures(token, pump)
        if signatures is None:
            return unverified(
                "solana-rpc",
                "Launch transaction history could not be fully walked for bundle analysis.",
            )
        if not signatures:
            return unverified(
                "solana-rpc", "No launch signatures were returned for bundle analysis."
            )
        signatures = await self._signatures_with_wallets(signatures)
        if signatures is None:
            return unverified(
                "solana-rpc",
                "Launch transaction signers could not be read for bundle analysis.",
            )
        wallets = _signature_wallets(signatures)
        if wallets is None:
            return unverified(
                "solana-rpc",
                "Launch signatures did not include distinct wallet identities.",
            )
        slots = _int_slots(signatures)
        first_slot = min(slots) if slots else None
        same_slot_wallets = {
            wallet
            for signature, wallet in zip(signatures, wallets, strict=False)
            if first_slot is not None and signature.get("slot") == first_slot
        }
        bundled = len(same_slot_wallets) >= 3
        return check(
            status=VERIFIED,
            passed=not bundled,
            source="solana-rpc",
            evidence={
                "sampled_signatures": len(signatures),
                "first_slot": first_slot,
                "same_slot_wallets": len(same_slot_wallets),
                "bundled": bundled,
            },
            reason=None
            if not bundled
            else "Multiple launch-window wallets landed in the same slot.",
        )

    async def _sniper_check(self, token: Token, pump: dict[str, Any] | None) -> dict[str, Any]:
        signatures = await self._launch_signatures(token, pump)
        if signatures is None:
            return unverified("solana-rpc", "Early trade history could not be fully walked.")
        if len(signatures) < 2:
            return unverified("solana-rpc", "Not enough early signatures to evaluate snipers.")
        slots = _int_slots(signatures)
        if not slots:
            return unverified("solana-rpc", "Early signatures did not include slots.")
        signatures = await self._signatures_with_wallets(signatures)
        if signatures is None:
            return unverified(
                "solana-rpc",
                "Early transaction signers could not be read for sniper analysis.",
            )
        wallets = _signature_wallets(signatures)
        if wallets is None:
            return unverified(
                "solana-rpc",
                "Early signatures did not include distinct wallet identities.",
            )
        first = min(slots)
        sniper_wallets = {
            wallet
            for signature, wallet in zip(signatures, wallets, strict=False)
            if isinstance(signature.get("slot"), int) and int(signature["slot"]) <= first + 2
        }
        snipers = len(sniper_wallets)
        return check(
            status=VERIFIED,
            passed=snipers < 5,
            source="solana-rpc",
            evidence={
                "early_slot_window": 2,
                "early_wallet_count": snipers,
                "sampled": len(signatures),
            },
            reason=None if snipers < 5 else "Multiple wallets clustered in the first slots.",
        )

    def _wash_check(self, pairs: list[dict[str, Any]]) -> dict[str, Any]:
        if not pairs:
            return unverified("dexscreener", "No pair tape is available for wash-trading analysis.")
        raw_txns = pairs[0].get("txns")
        txns = raw_txns if isinstance(raw_txns, dict) else {}
        raw_h1 = txns.get("h1")
        h1 = raw_h1 if isinstance(raw_h1, dict) else {}
        buys = h1.get("buys")
        sells = h1.get("sells")
        if not isinstance(buys, int) or not isinstance(sells, int):
            return unverified("dexscreener", "Pair buy/sell counts were not present.")
        total = buys + sells
        if total < 20:
            return unverified(
                "dexscreener",
                "Pair buy/sell sample is too small for wash-trading analysis.",
            )
        balanced = abs(buys - sells) <= max(1, total // 10)
        return check(
            status=VERIFIED,
            passed=not balanced,
            source="dexscreener",
            evidence={"buys_h1": buys, "sells_h1": sells, "balanced_flow": balanced},
            reason=None
            if not balanced
            else "Buy and sell counts are unusually balanced at elevated frequency.",
        )

    def _insider_check(
        self,
        rug: dict[str, Any] | None,
        jupiter_row: dict[str, Any] | None,
        holder_check: dict[str, Any],
    ) -> dict[str, Any]:
        evidence: dict[str, Any] = {}
        if isinstance(rug, dict):
            evidence["graph_insiders_detected"] = rug.get("graphInsidersDetected")
            evidence["creator_balance"] = rug.get("creatorBalance")
        if isinstance(jupiter_row, dict) and isinstance(jupiter_row.get("audit"), dict):
            evidence["dev_balance_percentage"] = jupiter_row["audit"].get("devBalancePercentage")
        if holder_check.get("status") == VERIFIED:
            evidence["top_holders"] = (holder_check.get("evidence") or {}).get("top_holders")
        if rug is None and jupiter_row is None:
            return unverified("mcie", "No insider allocation evidence was available.")
        insiders = evidence.get("graph_insiders_detected")
        dev_pct = _decimal(evidence.get("dev_balance_percentage"))
        if not isinstance(insiders, int) and dev_pct is None:
            return unverified("mcie", "Insider count and developer allocation were not present.")
        failed = (isinstance(insiders, int) and insiders > 0) or (
            dev_pct is not None and dev_pct >= Decimal("10")
        )
        return check(
            status=VERIFIED,
            passed=not failed,
            source="rugcheck+jupiter",
            evidence=evidence,
            reason=None
            if not failed
            else "Insider or developer allocation exceeded the review bound.",
        )

    def _provider_check(
        self,
        rug: dict[str, Any] | None,
        goplus: dict[str, Any] | None,
        solscan: dict[str, Any] | None,
        bubble: dict[str, Any] | None,
    ) -> dict[str, Any]:
        sources = {
            "rugcheck": rug is not None,
            "goplus": goplus is not None,
            "solscan": solscan is not None,
            "bubblemaps": bubble is not None,
        }
        if not any(sources.values()):
            return unverified("providers", "No security provider returned a report.")
        return check(
            status=VERIFIED,
            passed=True,
            source="providers",
            evidence={
                "sources": sources,
                "rugcheck_score": rug.get("score_normalised") if isinstance(rug, dict) else None,
                "goplus_mintable": (goplus or {}).get("mintable")
                if isinstance(goplus, dict)
                else None,
            },
        )

    async def _venues(self, token: Token) -> list[str]:
        pairs = (
            await self.session.scalars(
                select(TradingPair).where(
                    (TradingPair.base_token_id == token.id)
                    | (TradingPair.quote_token_id == token.id)
                )
            )
        ).all()
        return [pair.venue for pair in pairs]

    async def _discovery(
        self,
        token: Token,
        launch: TokenLaunch | None,
        pairs: list[dict[str, Any]],
        pump: dict[str, Any] | None,
        venues: list[str],
        market: dict[str, Any],
        correlation_id: uuid.UUID,
    ) -> dict[str, Any]:
        chain = await self.store.chain("solana")
        signals: list[dict[str, Any]] = []

        async def _emit(
            signal_type: str, key: str, source: str, detail: dict[str, Any], severity: int = 1
        ) -> None:
            row = await self.store.record_signal(
                chain_id=chain.id,
                token_id=token.id,
                signal_type=signal_type,
                idempotency_key=key,
                source=source,
                detail=detail,
                severity=severity,
            )
            if row is not None:
                await self.publisher.publish(
                    "mcie.discovery.signal",
                    {"signal_type": signal_type, "address": token.address, "detail": detail},
                    idempotency_key=f"mcie:{key}"[:128],
                    correlation_id=correlation_id,
                )

        narratives = tag_narratives(token.symbol, token.name)
        if narratives:
            signals.append({"type": "narrative", "tags": narratives})
            await _emit(
                "narrative",
                f"narrative:{token.address}:{'-'.join(narratives)}",
                "mcie",
                {"tags": narratives},
            )
        if launch is not None:
            signals.append({"type": "launch", "launchpad": launch.launchpad})
            await _emit(
                "token_launch",
                f"launch:{token.address}",
                launch.launchpad,
                {"launchpad": launch.launchpad},
            )
        migration = migration_status(
            launchpad=launch.launchpad if launch else None,
            pump_complete=pump.get("complete") if isinstance(pump, dict) else None,
            venues=venues,
        )
        signals.append({"type": "migration", **migration})
        if migration.get("migrated"):
            await _emit("launchpad_migration", f"migration:{token.address}", "mcie", migration)
        previous = await self.session.scalar(
            select(TokenPerformance)
            .where(TokenPerformance.token_id == token.id)
            .order_by(TokenPerformance.observed_at.desc())
            .offset(1)
            .limit(1)
        )
        accel = volume_acceleration(
            market.get("volume_60m_usd"),
            previous.volume_60m_usd if previous is not None else None,
        )
        if accel:
            signals.append({"type": "volume_acceleration", **accel})
            await _emit(
                "volume_acceleration",
                f"volaccel:{token.address}:{utcnow().strftime('%Y%m%d%H')}",
                "mcie",
                accel,
                2,
            )
        liq = liquidity_change(
            market.get("liquidity_usd"),
            previous.liquidity_usd if previous is not None else None,
        )
        if liq:
            signals.append({"type": f"liquidity_{liq['direction']}", **liq})
            await _emit(
                f"liquidity_{liq['direction']}",
                f"liq:{token.address}:{liq['direction']}:{utcnow().strftime('%Y%m%d%H')}",
                "mcie",
                liq,
                2,
            )
        raw_txns = market.get("txns_h1")
        txns = raw_txns if isinstance(raw_txns, dict) else {}
        flow = unusual_flow(txns.get("buys"), txns.get("sells"))
        if flow:
            signals.append({"type": "unusual_flow", **flow})
            await _emit(
                "unusual_flow",
                f"flow:{token.address}:{flow['side']}:{utcnow().strftime('%Y%m%d%H')}",
                "dexscreener",
                flow,
                2,
            )
        early = early_activity(market.get("pair_created_at"))
        if early:
            signals.append({"type": "early_activity", **early})
        await _emit(
            "token_seen",
            f"seen:{token.address}",
            "ingestion",
            {"address": token.address, "venues": venues, "pairs_observed": len(pairs)},
        )
        return {
            "signals": signals,
            "narratives": narratives,
            "migration": migration,
            "venues": venues,
        }

    async def _safe(self, factory: Any) -> Any:
        try:
            return await factory()
        except Exception as exc:  # noqa: BLE001
            logger.warning("mcie_provider_call_failed", error=str(exc))
            return None

    async def _safe_list(self, factory: Any) -> list[dict[str, Any]]:
        payload = await self._safe(factory)
        if isinstance(payload, list):
            return [row for row in payload if isinstance(row, dict)]
        return []
