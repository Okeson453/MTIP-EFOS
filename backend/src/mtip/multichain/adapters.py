"""Provider-independent Phase 8 facade over existing chain adapters."""

from __future__ import annotations

from typing import Any

from mtip.chains.capabilities import capabilities_for
from mtip.chains.factory import EVM_CHAINS
from mtip.chains.solana.adapter import SolanaAdapter
from mtip.multichain.engines import PHASE8_CHAINS, validate_token_id
from mtip.providers.errors import ProviderError


class UnifiedChainAdapter:
    """Delegates to an existing adapter and reports unsupported work explicitly."""

    def __init__(
        self,
        slug: str,
        inner: Any,
        *,
        native_symbol: str,
        chain_id_numeric: int | None,
        confirmation_requirement: int,
    ) -> None:
        self.slug = slug
        self.inner = inner
        self.native_symbol = native_symbol
        self.chain_id_numeric = chain_id_numeric
        self.confirmation_requirement = confirmation_requirement
        self.capabilities = capabilities_for(slug)

    def chain_metadata(self) -> dict[str, Any]:
        family = getattr(self.inner, "family", None)
        family_value = str(getattr(family, "value", family) or "unknown")
        return {
            "slug": self.slug,
            "family": family_value,
            "chain_id_numeric": self.chain_id_numeric,
            "phase8_scope": self.slug in PHASE8_CHAINS,
            "confirmation_requirement": self.confirmation_requirement,
            "capabilities": self.capabilities.as_dict(),
        }

    def native_asset(self) -> dict[str, Any]:
        return {"symbol": self.native_symbol, "chain": self.slug}

    async def validate_token(self, address: str) -> dict[str, Any]:
        format_check = validate_token_id(chain=self.slug, address=address)
        if not format_check["valid"]:
            return {**format_check, "on_chain": False, "metadata": None}
        try:
            metadata = await self.inner.get_token_metadata(address)
        except ProviderError as exc:
            return {
                **format_check,
                "on_chain": False,
                "metadata": None,
                "reason": str(exc),
            }
        return {
            **format_check,
            "on_chain": metadata is not None,
            "metadata": metadata,
        }

    async def wallet_activity(self, address: str, *, limit: int = 5) -> dict[str, Any]:
        if isinstance(self.inner, SolanaAdapter):
            try:
                signatures = await self.inner.get_signatures_for_address(address, limit=limit)
            except ProviderError as exc:
                return {"available": False, "reason": str(exc), "events": []}
            return {
                "available": True,
                "source": "solana_signatures",
                "events": signatures,
            }
        return {
            "available": False,
            "reason": "wallet_history_unsupported",
            "events": [],
        }

    async def transaction(self, tx_id: str) -> dict[str, Any] | None:
        try:
            result = await self.inner.get_transaction(tx_id)
        except ProviderError:
            return None
        return result if isinstance(result, dict) else None

    async def network_health(self) -> dict[str, Any]:
        try:
            health = await self.inner.health()
        except Exception as exc:  # noqa: BLE001
            return {
                "slug": self.slug,
                "status": "down",
                "error": str(exc),
                "latest": None,
            }
        return health if isinstance(health, dict) else {"slug": self.slug, "status": "down"}

    async def latest_block(self) -> dict[str, Any] | None:
        try:
            latest = await self.inner.get_latest_block()
        except ProviderError:
            return None
        return latest if isinstance(latest, dict) else None


def build_unified_adapters(adapters: dict[str, Any]) -> dict[str, UnifiedChainAdapter]:
    unified: dict[str, UnifiedChainAdapter] = {}
    native = {
        "solana": "SOL",
        **{slug: str(cfg["native_symbol"]) for slug, cfg in EVM_CHAINS.items()},
    }
    numeric = {
        "solana": None,
        **{slug: int(cfg["chain_id_numeric"]) for slug, cfg in EVM_CHAINS.items()},
    }
    confirmations = {
        "solana": 1,
        "ethereum": 12,
        "bnb": 15,
        "base": 12,
        "arbitrum": 12,
        "polygon": 128,
    }
    for slug in PHASE8_CHAINS:
        inner = adapters.get(slug)
        if inner is None:
            continue
        unified[slug] = UnifiedChainAdapter(
            slug,
            inner,
            native_symbol=native.get(slug, "UNKNOWN"),
            chain_id_numeric=numeric.get(slug),
            confirmation_requirement=confirmations.get(slug, 1),
        )
    return unified
