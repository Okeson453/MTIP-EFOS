"""Chain registry endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import db_session
from mtip.chains.registry import CHAIN_ADAPTER_FAMILIES
from mtip.db.models.chains import Chain

router = APIRouter(prefix="/api/v1/chains", tags=["chains"])


@router.get("")
async def list_chains(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    rows = (await session.scalars(select(Chain).order_by(Chain.slug))).all()
    return {
        "chains": [
            {
                "id": str(chain.id),
                "slug": chain.slug,
                "name": chain.name,
                "family": chain.family,
                "chain_id_numeric": chain.chain_id_numeric,
                "native_symbol": chain.native_symbol,
                "native_decimals": chain.native_decimals,
                "explorer_base_url": chain.explorer_base_url,
                "is_enabled": chain.is_enabled,
                "is_production_priority": chain.is_production_priority,
                "adapter_family": CHAIN_ADAPTER_FAMILIES.get(chain.slug),
                "adapter_status": "interface_only",
            }
            for chain in rows
        ]
    }
