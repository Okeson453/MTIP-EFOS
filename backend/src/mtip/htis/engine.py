"""One HTIS cycle: discover wallets, reconstruct history, classify, persist, publish."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.chains.solana.adapter import WRAPPED_SOL, SolanaAdapter
from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.htis import HtisReconstructionJob
from mtip.db.models.market import Token, TokenLaunch, TokenPerformance
from mtip.db.models.wallets import TokenHolder, Transaction, Wallet, WalletPerformance
from mtip.htis.classify import classify_wallet, is_profitable_label_allowed, matched_classifications
from mtip.htis.lots import closed_trade_payload
from mtip.htis.metrics import compute_metrics
from mtip.htis.persist import HtisStore
from mtip.htis.reconstruct import ObservedTransaction, reconstruct_transactions
from mtip.htis.types import QUOTE_MINTS, WINDOWS
from mtip.ingestion.persist import IngestionStore, _ts_from_unix
from mtip.ingestion.publisher import IngestionPublisher
from mtip.logging import get_logger
from mtip.providers.errors import ProviderError
from mtip.providers.market import JupiterClient

logger = get_logger(__name__)


def _decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


class HtisEngine:
    def __init__(
        self,
        settings: Settings,
        session: AsyncSession,
        adapter: SolanaAdapter,
        publisher: IngestionPublisher,
        jupiter: JupiterClient,
    ) -> None:
        self.settings = settings
        self.session = session
        self.adapter = adapter
        self.publisher = publisher
        self.jupiter = jupiter
        self.store = HtisStore(session)
        self.ingest = IngestionStore(session)
        self._price_cache: dict[tuple[str, str], Decimal | None] = {}
        self._token_cache: dict[str, Token | None] = {}
        self._live_prices: dict[str, Decimal] = {}
        self._launch_times: dict[str, datetime | None] = {}
        self._liquidity_cache: dict[tuple[str, str], Decimal | None] = {}

    async def run_cycle(self) -> dict[str, Any]:
        correlation_id = uuid.uuid4()
        discovered = await self._discover(correlation_id)
        await self.session.execute(
            update(WalletPerformance)
            .where(
                WalletPerformance.profitable.is_(True),
                WalletPerformance.data_complete.is_(False),
            )
            .values(profitable=False)
        )
        await self.session.commit()
        reconstructed = 0
        queued = await self._wallets_for_cycle()
        for wallet_id in queued:
            try:
                wallet = await self.session.get(Wallet, wallet_id)
                if wallet is None:
                    continue
                await self.reconstruct_wallet(wallet, correlation_id)
                await self.session.commit()
                reconstructed += 1
            except Exception as exc:  # noqa: BLE001
                await self.session.rollback()
                self._reset_caches()
                logger.error("htis_reconstruct_failed", wallet_id=str(wallet_id), error=str(exc))
        await self.ingest.save_checkpoint(
            worker_name="mtip-htis",
            chain_slug="platform",
            cursor=utcnow().isoformat(),
            detail={
                "discovered": discovered,
                "reconstructed": reconstructed,
                "queued": len(queued),
            },
        )
        from mtip.intel.predictive import PredictiveIntelligence
        from mtip.intel.smart_money import SmartMoneyMapper

        mapped = await SmartMoneyMapper(self.session).run_cycle()
        reliability = await PredictiveIntelligence(self.session).run_wallet_cycle()
        await self.session.commit()
        logger.info(
            "htis_cycle_complete",
            discovered=discovered,
            reconstructed=reconstructed,
            consensus=mapped.get("consensus_signals"),
        )
        return {
            "discovered": discovered,
            "reconstructed": reconstructed,
            "queued": len(queued),
            "smart_money": mapped,
            "reliability": reliability,
        }

    async def _discover(self, correlation_id: uuid.UUID) -> int:
        chain = await self.store.chain("solana")
        recorded = 0
        launches = (
            await self.session.execute(
                select(TokenLaunch, Wallet)
                .join(Wallet, Wallet.id == TokenLaunch.deployer_wallet_id)
                .where(TokenLaunch.chain_id == chain.id)
                .order_by(TokenLaunch.created_at.desc())
                .limit(40)
            )
        ).all()
        for _launch, wallet in launches:
            created = await self._mark_discovered(wallet, correlation_id, source_detail="launch")
            recorded += int(created)
        holders = (
            await self.session.execute(
                select(TokenHolder, Wallet)
                .join(Wallet, Wallet.id == TokenHolder.wallet_id)
                .where(TokenHolder.is_infrastructure.is_(False))
                .order_by(TokenHolder.as_of.desc())
                .limit(40)
            )
        ).all()
        for _holder, wallet in holders:
            created = await self._mark_discovered(wallet, correlation_id, source_detail="holder")
            recorded += int(created)
        existing = (
            await self.session.scalars(
                select(Wallet)
                .where(Wallet.chain_id == chain.id)
                .order_by(Wallet.last_seen_at.desc().nulls_last())
                .limit(40)
            )
        ).all()
        for wallet in existing:
            created = await self._mark_discovered(wallet, correlation_id, source_detail="ledger")
            recorded += int(created)
        return recorded

    async def _mark_discovered(
        self, wallet: Wallet, correlation_id: uuid.UUID, *, source_detail: str
    ) -> bool:
        if not wallet.source:
            wallet.source = "discovered"
        if not wallet.reconstruction_status:
            wallet.reconstruction_status = "pending"
        published = await self.publisher.publish(
            "htis.discovery.wallet",
            {
                "wallet_id": str(wallet.id),
                "address": wallet.address,
                "source": source_detail,
            },
            idempotency_key=f"htis:discover:{wallet.address}",
            correlation_id=correlation_id,
        )
        return published

    async def _wallets_for_cycle(self) -> list[uuid.UUID]:
        limit = self.settings.htis_wallet_limit
        queued_job = await self.store.next_queued_job()
        selected: list[uuid.UUID] = []
        if queued_job is not None:
            selected.append(queued_job.wallet_id)
        stale_before = utcnow() - timedelta(seconds=self.settings.htis_reassess_seconds)
        rows = (
            await self.session.scalars(
                select(Wallet)
                .where(
                    or_(
                        Wallet.is_monitored.is_(True),
                        Wallet.reconstruction_status.in_(
                            ("pending", "queued", "running", "incomplete")
                        ),
                        Wallet.last_reconstructed_at.is_(None),
                        Wallet.last_reconstructed_at < stale_before,
                    )
                )
                .order_by(
                    Wallet.last_reconstructed_at.asc().nulls_first(),
                    Wallet.is_monitored.desc(),
                )
                .limit(limit)
            )
        ).all()
        for wallet in rows:
            if wallet.id not in selected:
                selected.append(wallet.id)
            if len(selected) >= limit:
                break
        return selected[:limit]

    async def reconstruct_wallet(self, wallet: Wallet, correlation_id: uuid.UUID) -> dict[str, Any]:
        wallet.reconstruction_status = "running"
        jobs = (
            await self.session.scalars(
                select(HtisReconstructionJob)
                .where(
                    HtisReconstructionJob.wallet_id == wallet.id,
                    HtisReconstructionJob.status.in_(("queued", "running")),
                )
                .order_by(HtisReconstructionJob.requested_at.asc())
            )
        ).all()
        started_at = utcnow()
        for queued_job in jobs:
            queued_job.status = "running"
            queued_job.started_at = started_at
        await self.session.flush()

        now = utcnow()
        cutoff = now - timedelta(days=self.settings.htis_history_days)
        cutoff_unix = int(cutoff.timestamp())
        reasons: list[str] = []
        try:
            signatures, walk_complete = await self.adapter.walk_signatures_until(
                wallet.address,
                cutoff_unix=cutoff_unix,
                page_limit=self.settings.htis_signature_page_size,
                max_pages=self.settings.htis_signature_pages,
            )
        except ProviderError as exc:
            wallet.reconstruction_status = "incomplete"
            wallet.data_complete = False
            wallet.last_reconstructed_at = now
            finished_at = utcnow()
            for queued_job in jobs:
                queued_job.status = "failed"
                queued_job.finished_at = finished_at
                queued_job.detail = {"error": str(exc), "complete": False}
            logger.warning("htis_signature_walk_failed", address=wallet.address, error=str(exc))
            return {"complete": False, "reason": "signature walk failed"}

        in_window: list[dict[str, Any]] = []
        for row in signatures:
            block_time = row.get("blockTime")
            if isinstance(block_time, int) and block_time < cutoff_unix:
                continue
            in_window.append(row)
        truncated = len(in_window) > self.settings.htis_tx_limit
        selected = in_window[: self.settings.htis_tx_limit]
        if not walk_complete:
            reasons.append("signature walk stopped before the 90-day cutoff or wallet genesis")
        if truncated:
            reasons.append("transaction fetch was capped below the observed signature count")

        observed: list[ObservedTransaction] = []
        missing = 0
        for row in selected:
            signature = row.get("signature")
            if not isinstance(signature, str):
                missing += 1
                continue
            try:
                fetched = await self.adapter.get_transaction(signature)
            except ProviderError:
                fetched = None
            if fetched is None:
                missing += 1
                observed.append(
                    ObservedTransaction(
                        tx_hash=signature,
                        block_time=_ts_from_unix(row.get("blockTime")) or now,
                        slot=row.get("slot") if isinstance(row.get("slot"), int) else None,
                        raw=None,
                    )
                )
                continue
            raw = fetched.get("raw") if isinstance(fetched.get("raw"), dict) else None
            block_time = _ts_from_unix(fetched.get("block_time")) or _ts_from_unix(
                row.get("blockTime")
            )
            if block_time is None:
                missing += 1
                reasons.append("transaction missing a verified block time")
                continue
            status = str(fetched.get("status") or "confirmed")
            fee_lamports = fetched.get("fee_lamports")
            fee_native = (
                Decimal(fee_lamports) / Decimal(1_000_000_000)
                if isinstance(fee_lamports, int)
                else None
            )
            await self.ingest.record_transaction(
                "solana",
                tx_hash=signature,
                block_time=block_time,
                status=status
                if status in {"pending", "confirmed", "failed", "dropped"}
                else "confirmed",
                block_number=fetched.get("slot") if isinstance(fetched.get("slot"), int) else None,
                fee_native=fee_native,
                from_wallet=wallet,
                raw=raw,
                chain_status=status,
            )
            observed.append(
                ObservedTransaction(
                    tx_hash=signature,
                    block_time=block_time,
                    slot=fetched.get("slot") if isinstance(fetched.get("slot"), int) else None,
                    raw=raw,
                    status_hint=status,
                )
            )

        await self._prime_tokens(observed)
        await self._load_price_maps(observed)
        await self._prime_live_prices()
        deployer_mints = await self._deployer_mints(wallet)
        momentum_mints = await self._momentum_mints()
        coordinated = await self._coordinated_matches(wallet, observed)

        history_meta = {
            "walk_complete": walk_complete,
            "truncated_transactions": truncated,
            "signatures_seen": len(signatures),
            "signatures_in_window": len(in_window),
            "transactions_selected": len(selected),
            "history_days_requested": self.settings.htis_history_days,
            "missing_transactions": missing,
            "reasons": reasons,
        }
        result = reconstruct_transactions(
            wallet.address,
            observed,
            price_at=self._price_at_cached,
            decimals_of=self._decimals_cached,
            launch_at=self._launch_cached,
            liquidity_at=self._liquidity_cached,
            current_marks=self._current_marks(),
            history_meta=history_meta,
            deployer_mints=deployer_mints,
            momentum_mints=momentum_mints,
            coordinated_matches=coordinated,
        )
        await self._record_current_holdings(wallet)
        as_of = utcnow()
        windows = {
            "7d": as_of - timedelta(days=7),
            "30d": as_of - timedelta(days=30),
            "90d": as_of - timedelta(days=90),
            "lifetime": None,
        }
        latest_metrics: dict[str, Any] | None = None
        latest_labels: list[str] = []
        for window in WINDOWS:
            nested = result.activity.get("metrics")
            unrealized = (
                _decimal(nested.get("unrealized_pnl_usd")) if isinstance(nested, dict) else None
            )
            metrics = compute_metrics(
                result.state,
                unrealized_pnl_usd=unrealized,
                window_start=windows[window],
            )
            if not is_profitable_label_allowed(metrics, result.completeness):
                metrics["profitable"] = False
            labels = classify_wallet(
                metrics, activity=result.activity, completeness=result.completeness
            )
            matched = matched_classifications(labels)
            activity = {
                **{key: value for key, value in result.activity.items() if key != "metrics"},
                "closed_trades": [closed_trade_payload(trade) for trade in result.state.closed],
                "classification_detail": labels,
            }
            await self.store.save_performance(
                wallet,
                window=window,
                as_of=as_of,
                metrics=metrics,
                classifications=matched,
                completeness=result.completeness,
                activity=activity,
            )
            if window == "90d":
                latest_metrics = metrics
                latest_labels = matched
        wallet.classifications = latest_labels
        wallet.classification = latest_labels[0] if latest_labels else None
        wallet.data_complete = bool(result.completeness.get("complete"))
        wallet.reconstruction_status = "complete" if wallet.data_complete else "incomplete"
        wallet.last_reconstructed_at = as_of
        await self.store.upsert_trader(wallet, wallet.classification)
        finished_at = utcnow()
        job_status = "complete" if wallet.data_complete else "incomplete"
        job_detail = {
            "complete": wallet.data_complete,
            "classifications": latest_labels,
            "completeness": result.completeness,
        }
        for queued_job in jobs:
            queued_job.status = job_status
            queued_job.finished_at = finished_at
            queued_job.detail = job_detail
        await self.publisher.publish(
            "htis.wallet.reconstructed",
            {
                "wallet_id": str(wallet.id),
                "address": wallet.address,
                "complete": wallet.data_complete,
                "realized_pnl_usd": str(latest_metrics.get("realized_pnl_usd"))
                if latest_metrics and latest_metrics.get("realized_pnl_usd") is not None
                else None,
                "profitable": bool(latest_metrics.get("profitable")) if latest_metrics else False,
            },
            idempotency_key=f"htis:reconstructed:{wallet.address}:{as_of.isoformat()}",
            correlation_id=correlation_id,
        )
        await self.publisher.publish(
            "htis.wallet.classified",
            {
                "wallet_id": str(wallet.id),
                "address": wallet.address,
                "classifications": latest_labels,
                "profitable": bool(latest_metrics.get("profitable")) if latest_metrics else False,
            },
            idempotency_key=f"htis:classified:{wallet.address}:{as_of.isoformat()}",
            correlation_id=correlation_id,
        )
        return {
            "complete": wallet.data_complete,
            "classifications": latest_labels,
            "metrics": latest_metrics,
        }

    def _reset_caches(self) -> None:
        self._price_cache.clear()
        self._token_cache.clear()
        self._live_prices.clear()
        self._launch_times.clear()
        self._liquidity_cache.clear()

    async def _prime_tokens(self, observed: list[ObservedTransaction]) -> None:
        mints: set[str] = set(QUOTE_MINTS)
        for item in observed:
            raw = item.raw if isinstance(item.raw, dict) else {}
            meta_obj = raw.get("meta")
            meta: dict[str, Any] = meta_obj if isinstance(meta_obj, dict) else {}
            for key in ("preTokenBalances", "postTokenBalances"):
                rows = meta.get(key)
                if not isinstance(rows, list):
                    continue
                for row in rows:
                    if isinstance(row, dict) and isinstance(row.get("mint"), str):
                        mints.add(row["mint"])
        for mint in mints:
            token = await self.ingest.upsert_token("solana", mint)
            if token.decimals is None:
                try:
                    metadata = await self.adapter.get_token_metadata(mint)
                except ProviderError:
                    metadata = None
                if isinstance(metadata, dict) and isinstance(metadata.get("decimals"), int):
                    token.decimals = metadata["decimals"]
            self._token_cache[mint] = token

    async def _prime_live_prices(self) -> None:
        mints = [mint for mint, token in self._token_cache.items() if token is not None][:50]
        if WRAPPED_SOL not in mints:
            mints.append(WRAPPED_SOL)
        try:
            payload = await self.jupiter.prices(mints)
        except ProviderError:
            payload = {}
        for mint, row in payload.items():
            price = None
            if isinstance(row, dict):
                price = _decimal(row.get("usdPrice") or row.get("price"))
            elif row is not None:
                price = _decimal(row)
            if isinstance(mint, str) and price is not None:
                self._live_prices[mint] = price
        for mint, token in self._token_cache.items():
            if token is None or mint in self._live_prices:
                continue
            latest = await self.session.scalar(
                select(TokenPerformance.price_usd)
                .where(
                    TokenPerformance.token_id == token.id,
                    TokenPerformance.price_usd.is_not(None),
                )
                .order_by(TokenPerformance.observed_at.desc())
                .limit(1)
            )
            if latest is not None:
                self._live_prices[mint] = latest

    def _price_at_cached(self, mint: str, at: datetime) -> Decimal | None:
        key = (mint, at.isoformat())
        if key in self._price_cache:
            return self._price_cache[key]
        # Filled asynchronously before reconstruction; missing stays missing.
        return None

    def _decimals_cached(self, mint: str) -> int | None:
        token = self._token_cache.get(mint)
        if token is None:
            return 9 if mint == WRAPPED_SOL else None
        if token.decimals is not None:
            return token.decimals
        return 9 if mint == WRAPPED_SOL else None

    def _launch_cached(self, mint: str) -> datetime | None:
        return self._launch_times.get(mint)

    def _liquidity_cached(self, mint: str, at: datetime) -> Decimal | None:
        key = (mint, at.isoformat())
        return self._liquidity_cache.get(key)

    def _current_marks(self) -> dict[str, Decimal | None]:
        marks: dict[str, Decimal | None] = {}
        for mint in self._token_cache:
            marks[mint] = self._live_prices.get(mint)
        return marks

    async def _load_price_maps(self, observed: list[ObservedTransaction]) -> None:
        self._launch_times = {}
        self._liquidity_cache = {}
        times = [item.block_time for item in observed]
        for mint, token in list(self._token_cache.items()):
            if token is None:
                continue
            launch = await self.session.scalar(
                select(TokenLaunch.launched_at).where(TokenLaunch.token_id == token.id)
            )
            self._launch_times[mint] = launch
            for at in times:
                price = await self.session.scalar(
                    select(TokenPerformance.price_usd)
                    .where(
                        TokenPerformance.token_id == token.id,
                        TokenPerformance.price_usd.is_not(None),
                        TokenPerformance.observed_at <= at,
                    )
                    .order_by(TokenPerformance.observed_at.desc())
                    .limit(1)
                )
                self._price_cache[(mint, at.isoformat())] = price
                liquidity = await self.session.scalar(
                    select(TokenPerformance.liquidity_usd)
                    .where(
                        TokenPerformance.token_id == token.id,
                        TokenPerformance.liquidity_usd.is_not(None),
                        TokenPerformance.observed_at <= at,
                    )
                    .order_by(TokenPerformance.observed_at.desc())
                    .limit(1)
                )
                self._liquidity_cache[(mint, at.isoformat())] = liquidity

    async def _deployer_mints(self, wallet: Wallet) -> set[str]:
        rows = (
            await self.session.execute(
                select(Token.address)
                .join(TokenLaunch, TokenLaunch.token_id == Token.id)
                .where(TokenLaunch.deployer_wallet_id == wallet.id)
            )
        ).all()
        return {row[0] for row in rows if isinstance(row[0], str)}

    async def _momentum_mints(self) -> set[str]:
        rows = (
            await self.session.scalars(
                select(Token.address)
                .join(TokenPerformance, TokenPerformance.token_id == Token.id)
                .where(TokenPerformance.volume_60m_usd.is_not(None))
                .order_by(TokenPerformance.observed_at.desc())
                .limit(50)
            )
        ).all()
        # Momentum requires verified volume observations; membership alone is not enough.
        # Engine marks a mint as momentum only when two successive observations accelerate.
        accelerated: set[str] = set()
        for address in rows:
            token = await self.session.scalar(select(Token).where(Token.address == address))
            if token is None:
                continue
            volumes = (
                await self.session.scalars(
                    select(TokenPerformance.volume_60m_usd)
                    .where(
                        TokenPerformance.token_id == token.id,
                        TokenPerformance.volume_60m_usd.is_not(None),
                    )
                    .order_by(TokenPerformance.observed_at.desc())
                    .limit(2)
                )
            ).all()
            if len(volumes) == 2 and volumes[0] is not None and volumes[1] is not None:
                if volumes[1] > 0 and volumes[0] >= volumes[1] * Decimal("1.5"):
                    accelerated.add(address)
        return accelerated

    async def _coordinated_matches(
        self, wallet: Wallet, observed: list[ObservedTransaction]
    ) -> int:
        traded: set[str] = set()
        for item in observed:
            raw = item.raw if isinstance(item.raw, dict) else {}
            meta_obj = raw.get("meta")
            meta: dict[str, Any] = meta_obj if isinstance(meta_obj, dict) else {}
            for key in ("preTokenBalances", "postTokenBalances"):
                rows = meta.get(key)
                if not isinstance(rows, list):
                    continue
                for row in rows:
                    mint = row.get("mint") if isinstance(row, dict) else None
                    if isinstance(mint, str) and mint not in QUOTE_MINTS:
                        traded.add(mint)
        if not traded or not observed:
            return 0
        start = min(item.block_time for item in observed) - timedelta(minutes=5)
        end = max(item.block_time for item in observed) + timedelta(minutes=5)
        others = (
            await self.session.scalars(
                select(Transaction)
                .where(
                    Transaction.from_wallet_id.is_not(None),
                    Transaction.from_wallet_id != wallet.id,
                    Transaction.block_time >= start,
                    Transaction.block_time <= end,
                    Transaction.status == "confirmed",
                )
                .limit(40)
            )
        ).all()
        matched_wallets: set[uuid.UUID] = set()
        for tx in others:
            payload = str(tx.raw or "")
            if any(mint in payload for mint in traded) and tx.from_wallet_id is not None:
                matched_wallets.add(tx.from_wallet_id)
        return len(matched_wallets)

    async def _record_current_holdings(self, wallet: Wallet) -> None:
        try:
            accounts = await self.adapter.get_token_accounts(wallet.address)
        except ProviderError:
            return
        now = utcnow()
        for account in accounts:
            mint = account.get("mint")
            amount = _decimal(account.get("amount"))
            if not isinstance(mint, str) or amount is None:
                continue
            decimals = account.get("decimals")
            token = await self.ingest.upsert_token(
                "solana",
                mint,
                decimals=decimals if isinstance(decimals, int) else None,
            )
            await self.ingest.record_balance(
                wallet, token, balance=amount, source="htis-rpc", as_of=now
            )
        try:
            native = await self.adapter.get_native_balance(wallet.address)
        except ProviderError:
            native = None
        if isinstance(native, dict) and native.get("lamports") is not None:
            token = await self.ingest.upsert_token("solana", WRAPPED_SOL, decimals=9, symbol="SOL")
            lamports = _decimal(native.get("lamports"))
            if lamports is not None:
                await self.ingest.record_balance(
                    wallet, token, balance=lamports, source="htis-rpc", as_of=now
                )
