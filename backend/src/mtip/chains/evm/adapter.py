"""Shared EVM JSON-RPC adapter parameterized per chain. Instances stay independent."""

from __future__ import annotations

from typing import Any

from mtip.chains.base import ChainFamily
from mtip.chains.evm.codec import decode_abi_string, decode_abi_uint, hex_to_int
from mtip.providers.errors import ProviderError
from mtip.providers.rpc import JsonRpcClient

ERC20_NAME = "0x06fdde03"
ERC20_SYMBOL = "0x95d89b41"
ERC20_DECIMALS = "0x313ce567"


class EvmAdapter:
    family = ChainFamily.EVM

    def __init__(
        self,
        slug: str,
        rpc: JsonRpcClient,
        *,
        chain_id_numeric: int,
        native_symbol: str,
        dexscreener_chain_id: str,
    ) -> None:
        self.slug = slug
        self._rpc = rpc
        self.chain_id_numeric = chain_id_numeric
        self.native_symbol = native_symbol
        self.dexscreener_chain_id = dexscreener_chain_id

    async def ping(self) -> bool:
        try:
            block = await self._rpc.call("eth_blockNumber")
            chain_id = await self._rpc.call("eth_chainId")
            observed = hex_to_int(chain_id) if isinstance(chain_id, str) else None
            return hex_to_int(block) is not None and observed == self.chain_id_numeric
        except ProviderError:
            return False

    async def get_latest_block(self) -> dict[str, Any]:
        number_hex = await self._rpc.call("eth_blockNumber")
        number = hex_to_int(number_hex) if isinstance(number_hex, str) else None
        block = None
        if isinstance(number_hex, str):
            block = await self._rpc.call("eth_getBlockByNumber", [number_hex, False])
        timestamp = None
        block_hash = None
        if isinstance(block, dict):
            timestamp = hex_to_int(block.get("timestamp"))
            block_hash = block.get("hash")
        return {
            "chain": self.slug,
            "block_number": number,
            "block_hash": block_hash,
            "timestamp": timestamp,
            "chain_id_numeric": self.chain_id_numeric,
            "endpoint": self._rpc.last_endpoint,
        }

    async def get_transaction(self, tx_hash: str) -> dict[str, Any] | None:
        tx = await self._rpc.call("eth_getTransactionByHash", [tx_hash])
        if not isinstance(tx, dict):
            return None
        receipt = await self._rpc.call("eth_getTransactionReceipt", [tx_hash])
        status = "pending"
        block_number = hex_to_int(tx.get("blockNumber"))
        if isinstance(receipt, dict):
            receipt_status = receipt.get("status")
            if receipt_status == "0x1":
                status = "confirmed"
            elif receipt_status == "0x0":
                status = "failed"
            block_number = hex_to_int(receipt.get("blockNumber")) or block_number
        return {
            "tx_hash": tx_hash,
            "block_number": block_number,
            "from": tx.get("from"),
            "to": tx.get("to"),
            "status": status,
            "raw": {"transaction": tx, "receipt": receipt},
        }

    async def _eth_call(self, to: str, data: str) -> str | None:
        result = await self._rpc.call("eth_call", [{"to": to, "data": data}, "latest"])
        return result if isinstance(result, str) else None

    async def get_token_metadata(self, address: str) -> dict[str, Any] | None:
        code = await self._rpc.call("eth_getCode", [address, "latest"])
        if not isinstance(code, str) or code in {"0x", "0x0"}:
            return None
        name = decode_abi_string(await self._eth_call(address, ERC20_NAME))
        symbol = decode_abi_string(await self._eth_call(address, ERC20_SYMBOL))
        decimals = decode_abi_uint(await self._eth_call(address, ERC20_DECIMALS))
        if name is None and symbol is None and decimals is None:
            return None
        return {
            "address": address,
            "name": name,
            "symbol": symbol,
            "decimals": decimals,
            "token_standard": "erc-20",
            # EVM mint/freeze controls are contract-specific and stay unverified here.
            "mint_authority_revoked": None,
            "freeze_authority_revoked": None,
        }

    async def get_native_balance(self, address: str) -> dict[str, Any] | None:
        result = await self._rpc.call("eth_getBalance", [address, "latest"])
        wei = hex_to_int(result) if isinstance(result, str) else None
        if wei is None:
            return None
        return {"address": address, "wei": str(wei), "symbol": self.native_symbol}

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
            "endpoint": self._rpc.last_endpoint,
            "notes": [
                "ERC-20 metadata is read from chain state.",
                "Mint/freeze and LP-lock semantics are not assumed from Solana.",
            ],
        }
