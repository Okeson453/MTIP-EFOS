"""Persist Pump.fun intelligence without inventing missing fields."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.core.time import utcnow
from mtip.db.models.ingestion import IngestionCheckpoint
from mtip.db.models.pumpfun import (
    PumpfunBondingCurve,
    PumpfunCreator,
    PumpfunEvent,
    PumpfunGraduation,
    PumpfunPool,
    PumpfunToken,
    PumpfunTrade,
)
from mtip.pumpfun.constants import WORKER_NAME


def _ts(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, int):
        number = value // 1000 if value > 10_000_000_000 else value
        return datetime.fromtimestamp(number, tz=UTC)
    return None


def _dec(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    return Decimal(str(value))


class PumpfunStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def event_seen(self, key: str) -> bool:
        row = await self.session.scalar(
            select(PumpfunEvent.id).where(PumpfunEvent.idempotency_key == key)
        )
        return row is not None

    async def record_event(
        self,
        *,
        idempotency_key: str,
        event_type: str,
        signature: str | None,
        mint: str | None,
        slot: int | None,
        payload: dict[str, Any],
        status: str = "processed",
        error: str | None = None,
    ) -> bool:
        if await self.event_seen(idempotency_key):
            return False
        self.session.add(
            PumpfunEvent(
                idempotency_key=idempotency_key[:191],
                event_type=event_type,
                signature=signature,
                mint=mint,
                slot=slot,
                status=status,
                payload=payload,
                observed_at=utcnow(),
                error=error,
            )
        )
        await self.session.flush()
        return True

    async def upsert_token(self, payload: dict[str, Any]) -> PumpfunToken:
        mint = str(payload["mint"])
        row = await self.session.scalar(select(PumpfunToken).where(PumpfunToken.mint == mint))
        if row is None:
            row = PumpfunToken(mint=mint, lifecycle=str(payload.get("lifecycle") or "discovered"))
            self.session.add(row)
        for field in (
            "creator_wallet",
            "name",
            "symbol",
            "metadata_uri",
            "create_signature",
            "bonding_curve",
            "associated_bonding_curve",
            "pumpswap_pool",
            "processing_status",
            "lifecycle",
        ):
            value = payload.get(field)
            if value not in {None, ""}:
                setattr(row, field, value)
        if payload.get("create_slot") is not None:
            row.create_slot = int(payload["create_slot"])
        created = _ts(payload.get("created_at_chain") or payload.get("timestamp"))
        if created is not None:
            row.created_at_chain = created
        if payload.get("complete") is not None:
            row.complete = bool(payload["complete"])
        row.last_observed_at = utcnow()
        provenance = dict(row.provenance or {})
        provenance.update(payload.get("provenance") or {})
        row.provenance = provenance
        await self.session.flush()
        return row

    async def upsert_curve(self, payload: dict[str, Any]) -> PumpfunBondingCurve:
        address = str(payload["bonding_curve"])
        row = await self.session.scalar(
            select(PumpfunBondingCurve).where(PumpfunBondingCurve.bonding_curve == address)
        )
        if row is None:
            row = PumpfunBondingCurve(
                mint=str(payload["mint"]),
                bonding_curve=address,
                observed_at=utcnow(),
            )
            self.session.add(row)
        row.mint = str(payload["mint"])
        for field in (
            "virtual_token_reserves",
            "virtual_sol_reserves",
            "real_token_reserves",
            "real_sol_reserves",
            "token_total_supply",
            "progress",
            "price_sol",
        ):
            if payload.get(field) is not None:
                setattr(row, field, _dec(payload[field]))
        if payload.get("complete") is not None:
            row.complete = bool(payload["complete"])
        if payload.get("creator_wallet"):
            row.creator_wallet = str(payload["creator_wallet"])
        if payload.get("observed_slot") is not None:
            row.observed_slot = int(payload["observed_slot"])
        row.observed_at = utcnow()
        row.stale = bool(payload.get("stale"))
        row.provenance = dict(payload.get("provenance") or {})
        await self.session.flush()
        return row

    async def insert_trade(self, payload: dict[str, Any]) -> bool:
        existing = await self.session.scalar(
            select(PumpfunTrade.id).where(
                PumpfunTrade.signature == payload["signature"],
                PumpfunTrade.mint == payload["mint"],
                PumpfunTrade.wallet == payload.get("wallet"),
                PumpfunTrade.side == payload["side"],
            )
        )
        if existing is not None:
            return False
        self.session.add(
            PumpfunTrade(
                signature=str(payload["signature"]),
                mint=str(payload["mint"]),
                wallet=payload.get("wallet"),
                side=str(payload["side"]),
                token_amount=_dec(payload.get("token_amount")),
                sol_amount_lamports=_dec(payload.get("sol_amount_lamports")),
                slot=payload.get("slot"),
                block_time=_ts(payload.get("block_time") or payload.get("timestamp")),
                status=str(payload.get("status") or "confirmed"),
                fee_lamports=payload.get("fee_lamports"),
                creator_trade=payload.get("creator_trade"),
                large_trade=payload.get("large_trade"),
                provenance=dict(payload.get("provenance") or {}),
            )
        )
        await self.session.flush()
        return True

    async def upsert_creator(self, payload: dict[str, Any]) -> PumpfunCreator:
        wallet = str(payload["wallet"])
        row = await self.session.scalar(
            select(PumpfunCreator).where(PumpfunCreator.wallet == wallet)
        )
        if row is None:
            row = PumpfunCreator(wallet=wallet, observed_at=utcnow())
            self.session.add(row)
        row.launch_count = int(payload.get("launch_count") or 0)
        row.graduated_count = int(payload.get("graduated_count") or 0)
        row.related_wallet_count = int(payload.get("related_wallet_count") or 0)
        row.confidence = _dec(payload.get("confidence"))
        row.assessment = str(payload.get("assessment") or "observed")
        row.evidence = dict(payload.get("evidence") or {})
        row.observed_at = utcnow()
        await self.session.flush()
        return row

    async def upsert_graduation(self, payload: dict[str, Any]) -> PumpfunGraduation:
        mint = str(payload["mint"])
        row = await self.session.scalar(
            select(PumpfunGraduation).where(PumpfunGraduation.mint == mint)
        )
        if row is None:
            row = PumpfunGraduation(mint=mint, status=str(payload["status"]), observed_at=utcnow())
            self.session.add(row)
        row.status = str(payload["status"])
        row.signature = payload.get("signature")
        row.graduated_at = _ts(payload.get("graduated_at"))
        row.destination_pool = payload.get("destination_pool")
        row.pumpswap_available = payload.get("pumpswap_available")
        row.evidence = dict(payload.get("evidence") or {})
        row.observed_at = utcnow()
        await self.session.flush()
        return row

    async def upsert_pool(self, payload: dict[str, Any]) -> PumpfunPool:
        address = str(payload["pool_address"])
        row = await self.session.scalar(
            select(PumpfunPool).where(PumpfunPool.pool_address == address)
        )
        if row is None:
            row = PumpfunPool(
                mint=str(payload["mint"]),
                pool_address=address,
                observed_at=utcnow(),
            )
            self.session.add(row)
        row.mint = str(payload["mint"])
        row.quote_mint = payload.get("quote_mint")
        row.owner_program = payload.get("owner_program")
        row.base_reserve = _dec(payload.get("base_reserve"))
        row.quote_reserve = _dec(payload.get("quote_reserve"))
        row.liquidity_note = payload.get("liquidity_note")
        row.verified = bool(payload.get("verified"))
        row.observed_at = utcnow()
        row.provenance = dict(payload.get("provenance") or {})
        await self.session.flush()
        return row

    async def load_checkpoint(self) -> IngestionCheckpoint | None:
        return await self.session.scalar(
            select(IngestionCheckpoint).where(
                IngestionCheckpoint.worker_name == WORKER_NAME,
                IngestionCheckpoint.chain_slug == "solana",
            )
        )

    async def save_checkpoint(self, cursor: str, detail: dict[str, Any]) -> None:
        row = await self.load_checkpoint()
        if row is None:
            row = IngestionCheckpoint(
                worker_name=WORKER_NAME,
                chain_slug="solana",
                cursor=cursor[:128],
                detail=detail,
                heartbeat_at=utcnow(),
            )
            self.session.add(row)
        else:
            row.cursor = cursor[:128]
            row.detail = detail
            row.heartbeat_at = utcnow()
        await self.session.flush()
