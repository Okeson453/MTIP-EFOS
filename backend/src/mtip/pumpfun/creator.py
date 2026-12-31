"""Creator-wallet intelligence from persisted Pump.fun launches."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.db.models.pumpfun import PumpfunToken
from mtip.db.models.wallets import Wallet, WalletRelationship


async def assess_creator(session: AsyncSession, wallet: str) -> dict[str, Any]:
    launches = (
        await session.scalars(select(PumpfunToken).where(PumpfunToken.creator_wallet == wallet))
    ).all()
    graduated = [
        row
        for row in launches
        if row.complete is True or row.lifecycle in {"graduated", "pumpswap"}
    ]
    related = 0
    wallet_row = await session.scalar(select(Wallet).where(Wallet.address == wallet))
    if wallet_row is not None:
        related = int(
            await session.scalar(
                select(func.count())
                .select_from(WalletRelationship)
                .where(
                    (WalletRelationship.source_wallet_id == wallet_row.id)
                    | (WalletRelationship.target_wallet_id == wallet_row.id)
                )
            )
            or 0
        )
    launch_count = len(launches)
    if launch_count == 0:
        confidence = None
        assessment = "unverified"
    else:
        confidence = min(
            Decimal("0.9000"), Decimal("0.2500") + (Decimal(launch_count) * Decimal("0.1000"))
        )
        assessment = "observed"
    return {
        "wallet": wallet,
        "launch_count": launch_count,
        "graduated_count": len(graduated),
        "related_wallet_count": related,
        "confidence": str(confidence) if confidence is not None else None,
        "assessment": assessment,
        "evidence": {
            "mints": [row.mint for row in launches[:20]],
            "related_wallets_are_not_malice": True,
            "note": (
                "Creator classification uses launch history and observed relationships. "
                "Related wallets alone do not classify a creator as malicious."
            ),
        },
    }
