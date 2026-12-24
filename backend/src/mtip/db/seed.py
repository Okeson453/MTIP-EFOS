"""Reference data for supported chains and RBAC roles."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.db.models.chains import Chain
from mtip.db.models.identity import Role
from mtip.security.rbac import RoleName

CHAIN_SEEDS: tuple[dict[str, object], ...] = (
    {
        "slug": "solana",
        "name": "Solana",
        "family": "solana",
        "chain_id_numeric": None,
        "native_symbol": "SOL",
        "native_decimals": 9,
        "explorer_base_url": "https://solscan.io",
        "is_enabled": True,
        "is_production_priority": True,
        "confirmation_requirement": 1,
    },
    {
        "slug": "ethereum",
        "name": "Ethereum",
        "family": "evm",
        "chain_id_numeric": 1,
        "native_symbol": "ETH",
        "native_decimals": 18,
        "explorer_base_url": "https://etherscan.io",
        "is_enabled": False,
        "is_production_priority": False,
        "confirmation_requirement": 12,
    },
    {
        "slug": "bnb",
        "name": "BNB Chain",
        "family": "evm",
        "chain_id_numeric": 56,
        "native_symbol": "BNB",
        "native_decimals": 18,
        "explorer_base_url": "https://bscscan.com",
        "is_enabled": False,
        "is_production_priority": False,
        "confirmation_requirement": 15,
    },
    {
        "slug": "base",
        "name": "Base",
        "family": "evm",
        "chain_id_numeric": 8453,
        "native_symbol": "ETH",
        "native_decimals": 18,
        "explorer_base_url": "https://basescan.org",
        "is_enabled": False,
        "is_production_priority": False,
        "confirmation_requirement": 12,
    },
    {
        "slug": "arbitrum",
        "name": "Arbitrum",
        "family": "evm",
        "chain_id_numeric": 42161,
        "native_symbol": "ETH",
        "native_decimals": 18,
        "explorer_base_url": "https://arbiscan.io",
        "is_enabled": False,
        "is_production_priority": False,
        "confirmation_requirement": 12,
    },
    {
        "slug": "polygon",
        "name": "Polygon",
        "family": "evm",
        "chain_id_numeric": 137,
        "native_symbol": "POL",
        "native_decimals": 18,
        "explorer_base_url": "https://polygonscan.com",
        "is_enabled": False,
        "is_production_priority": False,
        "confirmation_requirement": 128,
    },
    {
        "slug": "avalanche",
        "name": "Avalanche",
        "family": "evm",
        "chain_id_numeric": 43114,
        "native_symbol": "AVAX",
        "native_decimals": 18,
        "explorer_base_url": "https://snowtrace.io",
        "is_enabled": False,
        "is_production_priority": False,
        "confirmation_requirement": 12,
    },
    {
        "slug": "optimism",
        "name": "Optimism",
        "family": "evm",
        "chain_id_numeric": 10,
        "native_symbol": "ETH",
        "native_decimals": 18,
        "explorer_base_url": "https://optimistic.etherscan.io",
        "is_enabled": False,
        "is_production_priority": False,
        "confirmation_requirement": 12,
    },
    {
        "slug": "sui",
        "name": "Sui",
        "family": "move",
        "chain_id_numeric": None,
        "native_symbol": "SUI",
        "native_decimals": 9,
        "explorer_base_url": "https://suiscan.xyz",
        "is_enabled": False,
        "is_production_priority": False,
        "confirmation_requirement": 1,
    },
    {
        "slug": "aptos",
        "name": "Aptos",
        "family": "move",
        "chain_id_numeric": None,
        "native_symbol": "APT",
        "native_decimals": 8,
        "explorer_base_url": "https://explorer.aptoslabs.com",
        "is_enabled": False,
        "is_production_priority": False,
        "confirmation_requirement": 1,
    },
    {
        "slug": "ton",
        "name": "TON",
        "family": "ton",
        "chain_id_numeric": None,
        "native_symbol": "TON",
        "native_decimals": 9,
        "explorer_base_url": "https://tonscan.org",
        "is_enabled": False,
        "is_production_priority": False,
        "confirmation_requirement": 1,
    },
    {
        "slug": "tron",
        "name": "Tron",
        "family": "tron",
        "chain_id_numeric": None,
        "native_symbol": "TRX",
        "native_decimals": 6,
        "explorer_base_url": "https://tronscan.org",
        "is_enabled": False,
        "is_production_priority": False,
        "confirmation_requirement": 19,
    },
)

ROLE_SEEDS: tuple[tuple[RoleName, str], ...] = (
    (RoleName.OWNER, "Account owner with full platform control."),
    (RoleName.OPERATOR, "Operations role for configuration and monitoring."),
    (RoleName.VIEWER, "Read-only terminal access."),
    (RoleName.AGENT, "AI agent role without signing or treasury rights."),
    (RoleName.SIGNER, "Isolated signer role. Never assigned to AI agents."),
)


async def seed_reference_data(session: AsyncSession) -> None:
    for row in CHAIN_SEEDS:
        existing = await session.scalar(select(Chain).where(Chain.slug == row["slug"]))
        if existing is None:
            session.add(Chain(**row))
    for name, description in ROLE_SEEDS:
        existing_role = await session.scalar(select(Role).where(Role.name == name.value))
        if existing_role is None:
            session.add(Role(name=name.value, description=description))
    await session.commit()
