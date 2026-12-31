"""Pump.fun intelligence cycle. Discovers and persists; never submits trades."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.config import Settings
from mtip.db.models.pumpfun import PumpfunToken
from mtip.ingestion.persist import IngestionStore
from mtip.ingestion.publisher import IngestionPublisher
from mtip.logging import get_logger
from mtip.pumpfun.codec import is_solana_address
from mtip.pumpfun.creator import assess_creator
from mtip.pumpfun.curve import curve_price_sol, curve_progress
from mtip.pumpfun.decoder import decode_transaction
from mtip.pumpfun.graduation import detect_graduation
from mtip.pumpfun.listener import PumpFunLaunchListener
from mtip.pumpfun.persist import PumpfunStore
from mtip.pumpfun.provider import PumpFunProvider
from mtip.pumpfun.pumpswap import inspect_pumpswap_pool

logger = get_logger(__name__)

LARGE_TRADE_LAMPORTS = 1_000_000_000  # 1 SOL, observation threshold only


class PumpFunEngine:
    def __init__(
        self,
        settings: Settings,
        session: AsyncSession,
        provider: PumpFunProvider,
        publisher: IngestionPublisher,
    ) -> None:
        self.settings = settings
        self.session = session
        self.provider = provider
        self.publisher = publisher
        self.store = PumpfunStore(session)
        self.ingest = IngestionStore(session)
        self.listener = PumpFunLaunchListener(provider)

    async def run_cycle(self) -> dict[str, Any]:
        correlation_id = uuid.uuid4()
        checkpoint = await self.store.load_checkpoint()
        before = None
        first_run = checkpoint is None
        discovered = await self.listener.discover(
            http_limit=self.settings.pumpfun_http_limit,
            signature_limit=self.settings.pumpfun_backfill_limit
            if first_run
            else self.settings.pumpfun_signature_limit,
            before=before,
        )
        created = 0
        trades = 0
        duplicates = 0
        failures = 0
        for coin in discovered["http_coins"]:
            fresh = await self._persist_http_coin(coin, correlation_id)
            created += int(fresh)

        newest_signature = None
        stop_signature = checkpoint.cursor if checkpoint is not None else None
        for row in discovered["signatures"]:
            signature = row.get("signature")
            if not isinstance(signature, str):
                continue
            if newest_signature is None:
                newest_signature = signature
            if stop_signature and signature == stop_signature:
                break
            processed = await self._process_signature(signature, row, correlation_id)
            if processed == "duplicate":
                duplicates += 1
            elif processed == "failed":
                failures += 1
            elif processed == "trade":
                trades += 1
            elif processed == "create":
                created += 1

        monitored = await self._monitor_curves(correlation_id)
        creators = await self._refresh_creators()
        if newest_signature:
            await self.store.save_checkpoint(
                newest_signature,
                {
                    "created": created,
                    "trades": trades,
                    "duplicates": duplicates,
                    "failures": failures,
                    "http_error": discovered.get("http_error"),
                    "monitored": monitored,
                },
            )
        health = await self.provider.health()
        summary = {
            "created": created,
            "trades": trades,
            "duplicates": duplicates,
            "failures": failures,
            "monitored": monitored,
            "creators": creators,
            "http_error": discovered.get("http_error"),
            "health": health,
            "direct_execution": False,
            "correlation_id": str(correlation_id),
        }
        await self.publisher.publish(
            "pumpfun.cycle.completed",
            summary,
            idempotency_key=f"pumpfun.cycle:{correlation_id}",
            correlation_id=correlation_id,
        )
        return summary

    async def _persist_http_coin(self, coin: dict[str, Any], correlation_id: uuid.UUID) -> bool:
        mint = str(coin["mint"])
        key = f"pumpfun.http.launch:{mint}"
        fresh = await self.store.record_event(
            idempotency_key=key,
            event_type="pumpfun.launch.observed",
            signature=coin.get("create_signature"),
            mint=mint,
            slot=None,
            payload=coin,
        )
        token = await self.ingest.upsert_token(
            "solana",
            mint,
            symbol=coin.get("symbol"),
            name=coin.get("name"),
            metadata_uri=coin.get("metadata_uri"),
        )
        row = await self.store.upsert_token({**coin, "processing_status": "observed"})
        row.token_id = token.id
        creator = coin.get("creator_wallet")
        if isinstance(creator, str):
            wallet = await self.ingest.upsert_wallet("solana", creator, label="pumpfun_creator")
            await self.ingest.upsert_launch(
                "solana",
                token,
                launchpad="pump.fun",
                deployer=wallet,
                launched_at=_unix(coin.get("timestamp")),
            )
        if fresh:
            await self.publisher.publish(
                "pumpfun.launch.observed",
                {
                    "mint": mint,
                    "creator": creator,
                    "token_id": str(token.id),
                    "direct_execution": False,
                },
                idempotency_key=key,
                correlation_id=correlation_id,
            )
        return fresh

    async def _process_signature(
        self, signature: str, row: dict[str, Any], correlation_id: uuid.UUID
    ) -> str:
        key = f"pumpfun.tx:{signature}"
        if await self.store.event_seen(key):
            return "duplicate"
        tx = await self.provider.transaction(signature)
        if tx is None:
            await self.store.record_event(
                idempotency_key=key,
                event_type="pumpfun.tx.unavailable",
                signature=signature,
                mint=None,
                slot=row.get("slot") if isinstance(row.get("slot"), int) else None,
                payload={"signature": signature},
                status="failed",
                error="transaction_unavailable",
            )
            return "failed"
        decoded = decode_transaction(tx)
        status = "failed" if decoded["status"] == "failed" else "processed"
        await self.store.record_event(
            idempotency_key=key,
            event_type="pumpfun.tx.decoded",
            signature=signature,
            mint=decoded.get("mint"),
            slot=decoded.get("slot") if isinstance(decoded.get("slot"), int) else None,
            payload=decoded,
            status=status,
            error=None if status == "processed" else "transaction_failed",
        )
        kind = "observed"
        for created in decoded["creates"]:
            await self._persist_create(created, decoded, correlation_id)
            kind = "create"
        for trade in [*decoded["buys"], *decoded["sells"]]:
            await self._persist_trade(trade, decoded, correlation_id)
            kind = "trade"
        if decoded["status"] == "failed":
            return "failed"
        return kind

    async def _persist_create(
        self, created: dict[str, Any], decoded: dict[str, Any], correlation_id: uuid.UUID
    ) -> None:
        mint = created.get("mint")
        if not is_solana_address(mint):
            return
        token = await self.ingest.upsert_token(
            "solana",
            str(mint),
            symbol=created.get("symbol"),
            name=created.get("name"),
            metadata_uri=created.get("metadata_uri"),
        )
        creator = created.get("creator") if is_solana_address(created.get("creator")) else None
        await self.store.upsert_token(
            {
                "mint": mint,
                "creator_wallet": creator,
                "name": created.get("name"),
                "symbol": created.get("symbol"),
                "metadata_uri": created.get("metadata_uri"),
                "create_signature": decoded.get("signature"),
                "create_slot": decoded.get("slot"),
                "timestamp": created.get("timestamp"),
                "bonding_curve": created.get("bonding_curve"),
                "lifecycle": "bonding_curve",
                "complete": False,
                "processing_status": "decoded",
                "provenance": {"source": "pumpfun-create-event"},
            }
        )
        if creator:
            wallet = await self.ingest.upsert_wallet("solana", creator, label="pumpfun_creator")
            await self.ingest.upsert_launch(
                "solana",
                token,
                launchpad="pump.fun",
                deployer=wallet,
                launched_at=_unix(created.get("timestamp") or decoded.get("block_time")),
            )
        await self.publisher.publish(
            "pumpfun.launch.decoded",
            {
                "mint": mint,
                "creator": creator,
                "signature": decoded.get("signature"),
                "token_id": str(token.id),
                "direct_execution": False,
            },
            idempotency_key=f"pumpfun.launch.decoded:{mint}:{decoded.get('signature')}",
            correlation_id=correlation_id,
        )

    async def _persist_trade(
        self, trade: dict[str, Any], decoded: dict[str, Any], correlation_id: uuid.UUID
    ) -> None:
        mint = trade.get("mint")
        if not is_solana_address(mint) or not decoded.get("signature"):
            return
        token_row = await self.session.scalar(select(PumpfunToken).where(PumpfunToken.mint == mint))
        creator = token_row.creator_wallet if token_row is not None else None
        wallet = trade.get("wallet")
        sol_amount = trade.get("sol_amount_lamports")
        inserted = await self.store.insert_trade(
            {
                "signature": decoded["signature"],
                "mint": mint,
                "wallet": wallet,
                "side": trade["event"],
                "token_amount": trade.get("token_amount"),
                "sol_amount_lamports": sol_amount,
                "slot": decoded.get("slot"),
                "block_time": decoded.get("block_time") or trade.get("timestamp"),
                "status": decoded.get("status"),
                "fee_lamports": decoded.get("fee_lamports"),
                "creator_trade": bool(creator and wallet == creator),
                "large_trade": isinstance(sol_amount, int) and sol_amount >= LARGE_TRADE_LAMPORTS,
                "provenance": {"source": "pumpfun-trade-event"},
            }
        )
        if inserted:
            await self.publisher.publish(
                "pumpfun.trade.decoded",
                {
                    "mint": mint,
                    "side": trade["event"],
                    "wallet": wallet,
                    "signature": decoded["signature"],
                    "direct_execution": False,
                },
                idempotency_key=f"pumpfun.trade:{decoded['signature']}:{trade['event']}:{wallet}",
                correlation_id=correlation_id,
            )

    async def _monitor_curves(self, correlation_id: uuid.UUID) -> int:
        rows = (
            await self.session.scalars(
                select(PumpfunToken)
                .where(PumpfunToken.bonding_curve.is_not(None))
                .order_by(PumpfunToken.last_observed_at.desc())
                .limit(self.settings.pumpfun_curve_limit)
            )
        ).all()
        monitored = 0
        for token in rows:
            if not token.bonding_curve:
                continue
            try:
                state = await self.provider.curve_state(token.bonding_curve)
            except Exception as exc:  # noqa: BLE001
                logger.warning("pumpfun_curve_unavailable", mint=token.mint, error=str(exc))
                continue
            if state is None:
                continue
            progress = curve_progress(state)
            price = curve_price_sol(state)
            await self.store.upsert_curve(
                {
                    "mint": token.mint,
                    "bonding_curve": token.bonding_curve,
                    **state,
                    "progress": progress.get("progress"),
                    "price_sol": price.get("price_sol"),
                    "creator_wallet": state.get("creator") or token.creator_wallet,
                    "provenance": {
                        "progress": progress,
                        "price": price,
                        "source": "solana-rpc",
                    },
                }
            )
            token.complete = bool(state.get("complete"))
            if state.get("creator") and not token.creator_wallet:
                token.creator_wallet = str(state["creator"])
            pool_address = token.pumpswap_pool
            pool_account = None
            if pool_address:
                pool_account = await self.provider.account(pool_address)
            graduation = detect_graduation(
                mint=token.mint,
                curve=state,
                pool_account=pool_account,
                pool_address=pool_address,
            )
            if graduation["status"] != "not_graduated":
                token.lifecycle = str(graduation["status"])
                await self.store.upsert_graduation(graduation)
                if pool_address:
                    inspected = inspect_pumpswap_pool(
                        mint=token.mint, pool_address=pool_address, account=pool_account
                    )
                    await self.store.upsert_pool(
                        {
                            "mint": token.mint,
                            "pool_address": pool_address,
                            "quote_mint": inspected.get("quote_mint"),
                            "owner_program": inspected.get("owner_program"),
                            "verified": inspected.get("verified"),
                            "liquidity_note": inspected.get("liquidity_note"),
                            "provenance": inspected,
                        }
                    )
                await self.publisher.publish(
                    "pumpfun.graduation.observed",
                    {**graduation, "direct_execution": False},
                    idempotency_key=f"pumpfun.graduation:{token.mint}:{graduation['status']}",
                    correlation_id=correlation_id,
                )
            elif token.lifecycle == "discovered":
                token.lifecycle = "bonding_curve"
            monitored += 1
        return monitored

    async def _refresh_creators(self) -> int:
        wallets = (
            await self.session.scalars(
                select(PumpfunToken.creator_wallet)
                .where(PumpfunToken.creator_wallet.is_not(None))
                .distinct()
                .limit(50)
            )
        ).all()
        count = 0
        for wallet in wallets:
            if not wallet:
                continue
            assessment = await assess_creator(self.session, wallet)
            await self.store.upsert_creator(assessment)
            count += 1
        return count


def _unix(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, int):
        number = value // 1000 if value > 10_000_000_000 else value
        return datetime.fromtimestamp(number, tz=UTC)
    return None


def reject_direct_execution() -> dict[str, Any]:
    return {
        "allowed": False,
        "reason": "pumpfun_listener_cannot_submit_trades",
        "risk_authorization_required": True,
    }
