"""Chain registry endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import db_session
from mtip.chains.capabilities import capabilities_for
from mtip.chains.registry import CHAIN_ADAPTER_FAMILIES
from mtip.dashboard.chains import collect_chain_analytics
from mtip.db.models.chains import Chain
from mtip.db.models.ingestion import AdapterHealthSnapshot

router = APIRouter(prefix="/api/v1/chains", tags=["chains"])


@router.get("/analytics")
async def chain_analytics(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    return await collect_chain_analytics(session)


@router.get("")
async def list_chains(session: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    rows = (await session.scalars(select(Chain).order_by(Chain.slug))).all()
    snapshots = {
        row.chain_slug: row for row in (await session.scalars(select(AdapterHealthSnapshot))).all()
    }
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
                "capabilities": capabilities_for(chain.slug).as_dict(),
                "adapter_status": snapshots[chain.slug].status
                if chain.slug in snapshots
                else "pending",
                "latest_ref": snapshots[chain.slug].latest_ref if chain.slug in snapshots else None,
                "checked_at": snapshots[chain.slug].checked_at.isoformat()
                if chain.slug in snapshots
                else None,
            }
            for chain in rows
        ]
    }
