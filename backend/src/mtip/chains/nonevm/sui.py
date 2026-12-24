"""Sui adapter over GraphQL. Public JSON-RPC is deprecated and is not used."""

from __future__ import annotations

from typing import Any

from mtip.chains.base import ChainFamily
from mtip.providers.errors import ProviderError
from mtip.providers.http import HttpProvider

SUI_COIN_TYPE = "0x2::sui::SUI"


class SuiAdapter:
    slug = "sui"
    family = ChainFamily.MOVE

    def __init__(self, graphql_url: str, http: HttpProvider) -> None:
        self._url = graphql_url
        self._http = http

    async def _query(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"query": query}
        if variables:
            payload["variables"] = variables
        body = await self._http.post_json("sui-graphql", self._url, payload, use_cache=False)
        if not isinstance(body, dict):
            raise ProviderError("sui graphql returned a non-object", provider="sui-graphql")
        if body.get("errors"):
            raise ProviderError(str(body["errors"]), provider="sui-graphql")
        data = body.get("data")
        return data if isinstance(data, dict) else {}

    async def ping(self) -> bool:
        try:
            data = await self._query("{ checkpoint { sequenceNumber } }")
            checkpoint = data.get("checkpoint")
            return isinstance(checkpoint, dict) and checkpoint.get("sequenceNumber") is not None
        except ProviderError:
            return False

    async def get_latest_block(self) -> dict[str, Any]:
        data = await self._query("{ checkpoint { sequenceNumber timestamp } }")
        raw_checkpoint = data.get("checkpoint")
        checkpoint = raw_checkpoint if isinstance(raw_checkpoint, dict) else {}
        return {
            "chain": self.slug,
            "checkpoint": checkpoint.get("sequenceNumber"),
            "timestamp": checkpoint.get("timestamp"),
            "transport": "graphql",
            "json_rpc": "deprecated",
        }

    async def get_transaction(self, tx_hash: str) -> dict[str, Any] | None:
        data = await self._query(
            """
            query($digest: String!) {
              transactionBlock(digest: $digest) {
                digest
              }
            }
            """,
            {"digest": tx_hash},
        )
        block = data.get("transactionBlock")
        if not isinstance(block, dict):
            # Schema names have moved; try the newer transaction field.
            data = await self._query(
                """
                query($digest: String!) {
                  transaction(digest: $digest) {
                    digest
                  }
                }
                """,
                {"digest": tx_hash},
            )
            block = data.get("transaction")
        if not isinstance(block, dict):
            return None
        return {"tx_hash": tx_hash, "status": "confirmed", "raw": block}

    async def get_token_metadata(self, address: str) -> dict[str, Any] | None:
        if "::" in address:
            coin_type = address
        elif address in {"0x2", "0x2::sui::SUI"}:
            coin_type = SUI_COIN_TYPE
        else:
            coin_type = address
        data = await self._query(
            """
            query($coinType: String!) {
              coinMetadata(coinType: $coinType) {
                decimals
                name
                symbol
              }
            }
            """,
            {"coinType": coin_type},
        )
        meta = data.get("coinMetadata")
        if not isinstance(meta, dict):
            return None
        return {
            "address": coin_type,
            "name": meta.get("name"),
            "symbol": meta.get("symbol"),
            "decimals": meta.get("decimals"),
            "token_standard": "sui-coin",
            "mint_authority_revoked": None,
            "freeze_authority_revoked": None,
        }

    async def get_native_balance(self, address: str) -> dict[str, Any] | None:
        data = await self._query(
            """
            query($owner: SuiAddress!) {
              address(address: $owner) {
                balance(coinType: "0x2::sui::SUI") {
                  totalBalance
                }
              }
            }
            """,
            {"owner": address},
        )
        owner = data.get("address")
        balance = owner.get("balance") if isinstance(owner, dict) else None
        if not isinstance(balance, dict):
            return None
        return {"address": address, "total_balance": balance.get("totalBalance"), "symbol": "SUI"}

    async def health(self) -> dict[str, Any]:
        ok = await self.ping()
        latest = None
        if ok:
            try:
                latest = await self.get_latest_block()
            except ProviderError:
                ok = False
        return {
            "slug": self.slug,
            "family": self.family.value,
            "status": "up" if ok else "down",
            "latest": latest,
            "notes": [
                "Sui public JSON-RPC is deprecated; this adapter uses GraphQL.",
                "Coin metadata is queried by coin type, not by EVM-style contract address.",
            ],
        }
