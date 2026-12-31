"""Solana production-priority adapter using JSON-RPC and optional WebSocket."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from mtip.chains.base import ChainFamily
from mtip.logging import get_logger
from mtip.providers.errors import ProviderError
from mtip.providers.rpc import JsonRpcClient

logger = get_logger(__name__)

TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"  # noqa: S105
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"  # noqa: S105
WRAPPED_SOL = "So11111111111111111111111111111111111111112"


class SolanaAdapter:
    slug = "solana"
    family = ChainFamily.SOLANA

    def __init__(self, rpc: JsonRpcClient, ws_url: str) -> None:
        self._rpc = rpc
        self._ws_url = ws_url

    async def ping(self) -> bool:
        try:
            health = await self._rpc.call("getHealth")
            slot = await self._rpc.call("getSlot")
            return health == "ok" and isinstance(slot, int)
        except ProviderError:
            return False

    async def get_latest_block(self) -> dict[str, Any]:
        slot = await self._rpc.call("getSlot", [{"commitment": "confirmed"}])
        blockhash = await self._rpc.call("getLatestBlockhash", [{"commitment": "confirmed"}])
        value = blockhash.get("value") if isinstance(blockhash, dict) else None
        return {
            "chain": self.slug,
            "slot": slot,
            "blockhash": value.get("blockhash") if isinstance(value, dict) else None,
            "source": "rpc",
            "endpoint": self._rpc.last_endpoint,
        }

    async def observe_slot_ws(self, *, timeout_seconds: float = 8.0) -> dict[str, Any] | None:
        """Subscribe to slot updates. Returns None when the public WS is unavailable."""
        try:
            import websockets
        except ImportError:
            return None
        try:
            async with websockets.connect(self._ws_url, open_timeout=timeout_seconds) as ws:
                await ws.send(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "slotSubscribe"}))
                raw = await asyncio.wait_for(ws.recv(), timeout=timeout_seconds)
                message = json.loads(raw)
                if isinstance(message, dict) and "result" in message and "params" not in message:
                    raw = await asyncio.wait_for(ws.recv(), timeout=timeout_seconds)
                    message = json.loads(raw)
        except Exception as exc:  # noqa: BLE001
            logger.warning("solana_ws_unavailable", error=str(exc))
            return None
        params = message.get("params") if isinstance(message, dict) else None
        result = params.get("result") if isinstance(params, dict) else None
        if isinstance(result, dict):
            return {
                "source": "websocket",
                "slot": result.get("slot"),
                "parent": result.get("parent"),
                "root": result.get("root"),
            }
        if isinstance(message, dict) and "result" in message:
            return {"source": "websocket", "subscription": message.get("result")}
        return None

    async def get_transaction(self, tx_hash: str) -> dict[str, Any] | None:
        result = await self._rpc.call(
            "getTransaction",
            [
                tx_hash,
                {
                    "encoding": "jsonParsed",
                    "maxSupportedTransactionVersion": 1,
                    "commitment": "confirmed",
                },
            ],
        )
        if not isinstance(result, dict):
            return None
        meta = result.get("meta") if isinstance(result.get("meta"), dict) else {}
        err = meta.get("err") if isinstance(meta, dict) else None
        return {
            "tx_hash": tx_hash,
            "slot": result.get("slot"),
            "block_time": result.get("blockTime"),
            "status": "failed" if err else "confirmed",
            "fee_lamports": meta.get("fee") if isinstance(meta, dict) else None,
            "raw": result,
        }

    async def get_signatures_for_address(
        self, address: str, *, limit: int = 5, before: str | None = None
    ) -> list[dict[str, Any]]:
        options: dict[str, Any] = {"limit": limit}
        if before:
            options["before"] = before
        result = await self._rpc.call(
            "getSignaturesForAddress",
            [address, options],
        )
        if not isinstance(result, list):
            return []
        return [row for row in result if isinstance(row, dict)]

    async def walk_signatures_until(
        self,
        address: str,
        *,
        cutoff_unix: int,
        page_limit: int = 100,
        max_pages: int = 5,
    ) -> tuple[list[dict[str, Any]], bool]:
        """Walk recent signatures toward cutoff. complete is False when the walk is truncated."""
        collected: list[dict[str, Any]] = []
        before: str | None = None
        complete = False
        for _ in range(max_pages):
            page = await self.get_signatures_for_address(address, limit=page_limit, before=before)
            if not page:
                complete = True
                break
            collected.extend(page)
            oldest = page[-1]
            block_time = oldest.get("blockTime")
            if isinstance(block_time, int) and block_time < cutoff_unix:
                complete = True
                break
            if len(page) < page_limit:
                complete = True
                break
            signature = oldest.get("signature")
            if not isinstance(signature, str):
                break
            before = signature
        return collected, complete

    async def get_oldest_signatures_for_address(
        self,
        address: str,
        *,
        page_limit: int = 100,
        max_pages: int = 5,
    ) -> list[dict[str, Any]] | None:
        """Return the oldest signature page, or None when history cannot be fully walked."""
        before: str | None = None
        last_page: list[dict[str, Any]] = []
        for _ in range(max_pages):
            page = await self.get_signatures_for_address(address, limit=page_limit, before=before)
            if not page:
                return last_page
            last_page = page
            if len(page) < page_limit:
                return page
            signature = page[-1].get("signature")
            if not isinstance(signature, str):
                return None
            before = signature
        return None

    async def get_token_metadata(self, address: str) -> dict[str, Any] | None:
        result = await self._rpc.call(
            "getAccountInfo",
            [address, {"encoding": "jsonParsed", "commitment": "confirmed"}],
        )
        value = result.get("value") if isinstance(result, dict) else None
        if not isinstance(value, dict):
            return None
        data = value.get("data")
        parsed = data.get("parsed") if isinstance(data, dict) else None
        if not isinstance(parsed, dict):
            return None
        info = parsed.get("info")
        if not isinstance(info, dict) or parsed.get("type") != "mint":
            return None
        owner = value.get("owner")
        mint_authority = info.get("mintAuthority")
        freeze_authority = info.get("freezeAuthority")
        standard = "spl-token-2022" if owner == TOKEN_2022_PROGRAM else "spl-token"
        return {
            "address": address,
            "decimals": info.get("decimals"),
            "supply": info.get("supply"),
            "mint_authority": mint_authority,
            "freeze_authority": freeze_authority,
            "mint_authority_revoked": mint_authority is None,
            "freeze_authority_revoked": freeze_authority is None,
            "token_standard": standard,
            "is_initialized": info.get("isInitialized"),
            "owner_program": owner,
            "extensions": info.get("extensions")
            if isinstance(info.get("extensions"), list)
            else [],
        }

    async def get_native_balance(self, address: str) -> dict[str, Any] | None:
        result = await self._rpc.call("getBalance", [address, {"commitment": "confirmed"}])
        if not isinstance(result, dict) or "value" not in result:
            return None
        return {
            "address": address,
            "lamports": result.get("value"),
            "slot": (result.get("context") or {}).get("slot")
            if isinstance(result.get("context"), dict)
            else None,
        }

    async def get_token_supply(self, mint: str) -> dict[str, Any] | None:
        result = await self._rpc.call("getTokenSupply", [mint, {"commitment": "confirmed"}])
        value = result.get("value") if isinstance(result, dict) else None
        if not isinstance(value, dict):
            return None
        return {
            "mint": mint,
            "amount": value.get("amount"),
            "decimals": value.get("decimals"),
            "ui_amount": value.get("uiAmountString") or value.get("uiAmount"),
        }

    async def get_parsed_account(self, address: str) -> dict[str, Any] | None:
        result = await self._rpc.call(
            "getAccountInfo",
            [address, {"encoding": "jsonParsed", "commitment": "confirmed"}],
        )
        value = result.get("value") if isinstance(result, dict) else None
        return value if isinstance(value, dict) else None

    async def get_parsed_account_raw(self, address: str) -> dict[str, Any] | None:
        """Return a base64 account payload for program-owned accounts."""
        result = await self._rpc.call(
            "getAccountInfo",
            [address, {"encoding": "base64", "commitment": "confirmed"}],
        )
        value = result.get("value") if isinstance(result, dict) else None
        return value if isinstance(value, dict) else None

    async def get_token_largest_accounts(self, mint: str) -> list[dict[str, Any]] | None:
        """Return largest token accounts, or None when the RPC refuses the indexed call."""
        try:
            result = await self._rpc.call(
                "getTokenLargestAccounts",
                [mint, {"commitment": "confirmed"}],
            )
        except ProviderError as exc:
            logger.warning("solana_largest_accounts_unavailable", mint=mint, error=str(exc))
            return None
        value = result.get("value") if isinstance(result, dict) else None
        if not isinstance(value, list):
            return None
        rows: list[dict[str, Any]] = []
        for row in value:
            if isinstance(row, dict):
                rows.append(row)
        return rows

    async def get_token_accounts_by_mint(
        self, mint: str, *, program_id: str, limit: int = 250
    ) -> list[dict[str, Any]] | None:
        """Scan token accounts for a mint. Returns None when the RPC cannot complete the scan."""
        try:
            result = await self._rpc.call(
                "getProgramAccounts",
                [
                    program_id,
                    {
                        "encoding": "jsonParsed",
                        "commitment": "confirmed",
                        "filters": [{"memcmp": {"offset": 0, "bytes": mint}}],
                    },
                ],
            )
        except ProviderError as exc:
            logger.warning("solana_mint_account_scan_unavailable", mint=mint, error=str(exc))
            return None
        if not isinstance(result, list):
            return None
        if len(result) > limit:
            logger.warning(
                "solana_mint_account_scan_truncated",
                mint=mint,
                accounts=len(result),
                limit=limit,
            )
            return None
        accounts: list[dict[str, Any]] = []
        for row in result:
            if not isinstance(row, dict):
                continue
            account = row.get("account")
            data = account.get("data") if isinstance(account, dict) else None
            parsed = data.get("parsed") if isinstance(data, dict) else None
            info = parsed.get("info") if isinstance(parsed, dict) else None
            if not isinstance(info, dict):
                continue
            token_amount = info.get("tokenAmount")
            accounts.append(
                {
                    "pubkey": row.get("pubkey"),
                    "owner": info.get("owner"),
                    "mint": info.get("mint"),
                    "amount": token_amount.get("amount")
                    if isinstance(token_amount, dict)
                    else None,
                    "decimals": token_amount.get("decimals")
                    if isinstance(token_amount, dict)
                    else None,
                }
            )
        return accounts

    async def get_token_accounts(self, owner: str) -> list[dict[str, Any]]:
        result = await self._rpc.call(
            "getTokenAccountsByOwner",
            [
                owner,
                {"programId": TOKEN_PROGRAM},
                {"encoding": "jsonParsed", "commitment": "confirmed"},
            ],
        )
        value = result.get("value") if isinstance(result, dict) else None
        if not isinstance(value, list):
            return []
        accounts: list[dict[str, Any]] = []
        for row in value:
            if not isinstance(row, dict):
                continue
            account = row.get("account")
            data = account.get("data") if isinstance(account, dict) else None
            parsed = data.get("parsed") if isinstance(data, dict) else None
            info = parsed.get("info") if isinstance(parsed, dict) else None
            if not isinstance(info, dict):
                continue
            token_amount = info.get("tokenAmount")
            accounts.append(
                {
                    "mint": info.get("mint"),
                    "owner": info.get("owner"),
                    "amount": token_amount.get("amount")
                    if isinstance(token_amount, dict)
                    else None,
                    "decimals": token_amount.get("decimals")
                    if isinstance(token_amount, dict)
                    else None,
                    "pubkey": row.get("pubkey"),
                }
            )
        return accounts

    async def health(self) -> dict[str, Any]:
        ok = await self.ping()
        latest: dict[str, Any] | None = None
        if ok:
            try:
                latest = await self.get_latest_block()
            except ProviderError:
                ok = False
        ws = await self.observe_slot_ws() if ok else None
        return {
            "slug": self.slug,
            "family": self.family.value,
            "status": "up" if ok else "down",
            "latest": latest,
            "websocket": ws,
            "endpoint": self._rpc.last_endpoint,
        }
