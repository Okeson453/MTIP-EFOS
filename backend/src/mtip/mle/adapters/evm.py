"""Independent EVM execution adapter. Each chain supplies its own router and fees."""

from __future__ import annotations

from typing import Any

from mtip.chains.evm.codec import hex_to_int
from mtip.core.time import utcnow
from mtip.providers.errors import ProviderError
from mtip.providers.rpc import JsonRpcClient

# Chain-specific routers. Instances never share a quote path across networks.
EVM_EXECUTION: dict[str, dict[str, str]] = {
    "ethereum": {
        "wrapped_native": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2",
        "quote_target": "0x7a250d5630B4cF539739dF2C5dAcb4c659F2488D",
        "swap_router": "0x7a250d5630B4cF539739dF2C5dAcb4c659F2488D",
        "quote_kind": "v2",
        "venue": "uniswap-v2",
        "stablecoin": "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
        "stable_decimals": "6",
    },
    "bnb": {
        "wrapped_native": "0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c",
        "quote_target": "0x10ED43C718714eb63d5aA57B78B54704E256024E",
        "swap_router": "0x10ED43C718714eb63d5aA57B78B54704E256024E",
        "quote_kind": "v2",
        "venue": "pancakeswap-v2",
        "stablecoin": "0x55d398326f99059fF775485246999027B3197955",
        "stable_decimals": "18",
    },
    "base": {
        "wrapped_native": "0x4200000000000000000000000000000000000006",
        "quote_target": "0x3d4e44Eb1374240CE5F1B871ab261CD16335B76a",
        "swap_router": "0x2626664c2603336E57B271c5C0b26F421741e481",
        "quote_kind": "v3",
        "venue": "uniswap-v3",
        "stablecoin": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
        "stable_decimals": "6",
    },
    "arbitrum": {
        "wrapped_native": "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1",
        "quote_target": "0x61fFE014bA17989E743c5F6cB21bF9697530B21e",
        "swap_router": "0x68b3465833fb72A70ecDF485E0e4C7bD8665Fc45",
        "quote_kind": "v3",
        "venue": "uniswap-v3",
        "stablecoin": "0xaf88d065e77c8cC2239327C5EDb3A432268e5831",
        "stable_decimals": "6",
    },
    "polygon": {
        "wrapped_native": "0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270",
        "quote_target": "0xa5E0829CaCEd8fFDD4De3c43696c57F7D7A678ff",
        "swap_router": "0xa5E0829CaCEd8fFDD4De3c43696c57F7D7A678ff",
        "quote_kind": "v2",
        "venue": "quickswap-v2",
        "stablecoin": "0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359",
        "stable_decimals": "6",
    },
    "avalanche": {
        "wrapped_native": "0xB31f66AA3C1e785363F0875A1B74E27b85FD66c7",
        "quote_target": "0x60aE616a2155Ee3d9A68541Ba4544862310933d4",
        "swap_router": "0x60aE616a2155Ee3d9A68541Ba4544862310933d4",
        "quote_kind": "v2",
        "venue": "traderjoe-v2",
        "stablecoin": "0xB97EF9Ef8734C71904D8002F8b6Bc66Dd9c48a6E",
        "stable_decimals": "6",
    },
    "optimism": {
        "wrapped_native": "0x4200000000000000000000000000000000000006",
        "quote_target": "0x61fFE014bA17989E743c5F6cB21bF9697530B21e",
        "swap_router": "0x68b3465833fb72A70ecDF485E0e4C7bD8665Fc45",
        "quote_kind": "v3",
        "venue": "uniswap-v3",
        "stablecoin": "0x0b2C639c533813f4Aa9D7837CAf62653d097Ff85",
        "stable_decimals": "6",
    },
}

ALLOWANCE_SELECTOR = "dd62ed3e"
BALANCE_OF_SELECTOR = "70a08231"
GET_AMOUNTS_OUT = "d06ca61f"
QUOTE_EXACT_INPUT_SINGLE = "c6a5026a"
# Approve and wrap only. WETH withdraw moves value and must consume authorization.
PREPARATORY_SELECTORS = ("095ea7b3", "d0e30db0")


class EvmExecutionAdapter:
    family = "evm"
    execution_supported = True

    def __init__(self, slug: str, rpc: JsonRpcClient, *, chain_id_numeric: int) -> None:
        if slug not in EVM_EXECUTION:
            raise ValueError(f"no independent EVM execution config for {slug}")
        self.slug = slug
        self._rpc = rpc
        self.chain_id_numeric = chain_id_numeric
        self.config = EVM_EXECUTION[slug]

    async def readiness(self) -> dict[str, Any]:
        rpc_ok = False
        reason = None
        router_code = None
        fees = None
        try:
            block = await self._rpc.call("eth_blockNumber")
            chain_id = await self._rpc.call("eth_chainId")
            observed = hex_to_int(chain_id) if isinstance(chain_id, str) else None
            rpc_ok = hex_to_int(block) is not None and observed == self.chain_id_numeric
            router_code = await self._rpc.call(
                "eth_getCode", [self.config["quote_target"], "latest"]
            )
            fees = await self.priority_fees()
        except ProviderError as exc:
            reason = str(exc)
        router_present = isinstance(router_code, str) and router_code not in {"0x", "0x0"}
        quote = {"available": False, "reason": "evm_quote_not_probed"}
        if rpc_ok and router_present:
            quote = await self.quote(
                {
                    "token_in": self.config["wrapped_native"],
                    "token_out": self.config["wrapped_native"],
                    "amount": 10**15,
                }
            )
            # A same-token probe only proves the router answers. It is not a trade quote.
            if quote.get("available"):
                quote = {
                    "available": True,
                    "reason": "router_responded",
                    "probe": "wrapped_native_identity",
                }
        return {
            "chain": self.slug,
            "family": self.family,
            "rpc_ok": rpc_ok,
            "quote_ready": bool(rpc_ok and router_present),
            "simulation_ready": rpc_ok,
            "execution_supported": True,
            "router_present": router_present,
            "venue": self.config["venue"],
            "priority_fees": fees,
            "preview_quote": quote,
            "reason": reason
            if reason
            else (None if rpc_ok and router_present else "evm_router_or_rpc_unavailable"),
        }

    async def quote(self, request: dict[str, Any]) -> dict[str, Any]:
        token_in = str(request.get("token_in") or "")
        token_out = str(request.get("token_out") or "")
        amount = request.get("amount")
        if not token_in or not token_out or not isinstance(amount, int) or amount <= 0:
            return {"available": False, "reason": "quote_request_incomplete", "chain": self.slug}
        try:
            if self.config["quote_kind"] == "v2":
                amount_out = await self._quote_v2(token_in, token_out, amount)
            else:
                amount_out = await self._quote_v3(token_in, token_out, amount)
        except (ProviderError, ValueError) as exc:
            return {"available": False, "reason": str(exc), "chain": self.slug}
        if amount_out is None or amount_out <= 0:
            return {
                "available": False,
                "reason": "evm_quote_unavailable",
                "chain": self.slug,
                "venue": self.config["venue"],
            }
        return {
            "available": True,
            "chain": self.slug,
            "venue": self.config["venue"],
            "token_in": token_in,
            "token_out": token_out,
            "amount_in": str(amount),
            "amount_out": str(amount_out),
            "quoted_at": utcnow().isoformat(),
            "result_label": "quote_preview",
            "broadcast": False,
        }

    async def simulate(self, unsigned_payload: str) -> dict[str, Any]:
        call = _call_object(unsigned_payload)
        if call is None:
            return {"ok": False, "reason": "evm_simulation_payload_required"}
        try:
            result = await self._rpc.call("eth_call", [call, "latest"])
            gas = await self._rpc.call("eth_estimateGas", [call])
        except ProviderError as exc:
            return {"ok": False, "reason": str(exc)}
        if not isinstance(result, str):
            return {"ok": False, "reason": "evm_call_unavailable"}
        return {
            "ok": True,
            "reason": "evm_simulation_ok",
            "result": result,
            "gas_estimate": hex_to_int(gas) if isinstance(gas, str) else None,
        }

    async def allowance(self, *, token: str, owner: str, spender: str) -> int | None:
        data = "0x" + ALLOWANCE_SELECTOR + _pad_address(owner) + _pad_address(spender)
        try:
            result = await self._rpc.call("eth_call", [{"to": token, "data": data}, "latest"])
        except ProviderError:
            return None
        return hex_to_int(result) if isinstance(result, str) else None

    async def token_balance(self, *, token: str, owner: str) -> int | None:
        data = "0x" + BALANCE_OF_SELECTOR + _pad_address(owner)
        try:
            result = await self._rpc.call("eth_call", [{"to": token, "data": data}, "latest"])
        except ProviderError:
            return None
        return hex_to_int(result) if isinstance(result, str) else None

    async def native_usd_price(self) -> dict[str, Any]:
        quote = await self.quote(
            {
                "token_in": self.config["wrapped_native"],
                "token_out": self.config["stablecoin"],
                "amount": 10**18,
            }
        )
        if not quote.get("available"):
            return {
                "available": False,
                "reason": str(quote.get("reason") or "native_price_unavailable"),
            }
        try:
            stable_out = int(str(quote.get("amount_out") or "0"))
            decimals = int(self.config["stable_decimals"])
        except ValueError:
            return {"available": False, "reason": "native_price_unparsed"}
        if stable_out <= 0 or decimals < 0:
            return {"available": False, "reason": "native_price_unavailable"}
        price = stable_out / (10**decimals)
        if price <= 0:
            return {"available": False, "reason": "native_price_unavailable"}
        return {
            "available": True,
            "price_usd": str(price),
            "stablecoin": self.config["stablecoin"],
            "venue": self.config["venue"],
        }

    async def pending_nonce(self, address: str) -> int | None:
        try:
            result = await self._rpc.call("eth_getTransactionCount", [address, "pending"])
        except ProviderError:
            return None
        return hex_to_int(result) if isinstance(result, str) else None

    async def priority_fees(self) -> dict[str, int | None]:
        priority = None
        base = None
        try:
            raw_priority = await self._rpc.call("eth_maxPriorityFeePerGas")
            priority = hex_to_int(raw_priority) if isinstance(raw_priority, str) else None
        except ProviderError:
            priority = None
        try:
            block = await self._rpc.call("eth_getBlockByNumber", ["latest", False])
            if isinstance(block, dict) and isinstance(block.get("baseFeePerGas"), str):
                base = hex_to_int(block.get("baseFeePerGas"))
        except ProviderError:
            base = None
        max_fee = None
        if priority is not None and base is not None:
            max_fee = base * 2 + priority
        return {
            "max_priority_fee_per_gas": priority,
            "base_fee_per_gas": base,
            "max_fee_per_gas": max_fee,
        }

    async def broadcast(self, signed_transaction: str) -> dict[str, Any]:
        tx_hash = await self._rpc.call("eth_sendRawTransaction", [signed_transaction])
        if not isinstance(tx_hash, str) or not tx_hash:
            return {"ok": False, "reason": "evm_broadcast_rejected"}
        return {"ok": True, "tx_hash": tx_hash}

    async def confirm(self, tx_hash: str) -> dict[str, Any]:
        receipt = await self._rpc.call("eth_getTransactionReceipt", [tx_hash])
        if not isinstance(receipt, dict):
            return {"status": "pending", "tx_hash": tx_hash}
        status = receipt.get("status")
        block = hex_to_int(receipt.get("blockNumber"))
        if status == "0x1":
            return {"status": "confirmed", "tx_hash": tx_hash, "block": block, "raw": receipt}
        if status == "0x0":
            return {"status": "failed", "tx_hash": tx_hash, "block": block, "raw": receipt}
        return {"status": "pending", "tx_hash": tx_hash}

    async def native_balance(self, address: str) -> dict[str, Any] | None:
        result = await self._rpc.call("eth_getBalance", [address, "latest"])
        wei = hex_to_int(result) if isinstance(result, str) else None
        if wei is None:
            return None
        return {"address": address, "wei": str(wei)}

    async def _quote_v2(self, token_in: str, token_out: str, amount: int) -> int | None:
        data = (
            "0x"
            + GET_AMOUNTS_OUT
            + _pad_uint(amount)
            + _pad_uint(64)
            + _pad_uint(2)
            + _pad_address(token_in)
            + _pad_address(token_out)
        )
        result = await self._rpc.call(
            "eth_call",
            [{"to": self.config["quote_target"], "data": data}, "latest"],
        )
        return _second_amount(result)

    async def _quote_v3(self, token_in: str, token_out: str, amount: int) -> int | None:
        # quoteExactInputSingle((address,address,uint256,uint24,uint160))
        data = (
            "0x"
            + QUOTE_EXACT_INPUT_SINGLE
            + _pad_address(token_in)
            + _pad_address(token_out)
            + _pad_uint(amount)
            + _pad_uint(3000)
            + _pad_uint(0)
        )
        result = await self._rpc.call(
            "eth_call",
            [{"to": self.config["quote_target"], "data": data}, "latest"],
        )
        if not isinstance(result, str) or result in {"0x", "0x0"}:
            return None
        raw = result[2:] if result.startswith("0x") else result
        if len(raw) < 64:
            return None
        return int(raw[:64], 16)


def _pad_uint(value: int) -> str:
    return format(value, "064x")


def _pad_address(address: str) -> str:
    text = address[2:] if address.startswith("0x") else address
    return text.lower().rjust(64, "0")


def _second_amount(result: object) -> int | None:
    if not isinstance(result, str) or result in {"0x", "0x0"}:
        return None
    raw = result[2:] if result.startswith("0x") else result
    if len(raw) < 64 * 4:
        return None
    return int(raw[64 * 3 : 64 * 4], 16)


def swap_exact_eth_for_tokens_data(
    *,
    amount_out_min: int,
    path: list[str],
    recipient: str,
    deadline: int,
) -> str:
    encoded_path = _pad_uint(len(path)) + "".join(_pad_address(item) for item in path)
    return (
        "0xb6f9de95"
        + _pad_uint(amount_out_min)
        + _pad_uint(128)
        + _pad_address(recipient)
        + _pad_uint(deadline)
        + encoded_path
    )


def swap_exact_tokens_for_eth_data(
    *,
    amount_in: int,
    amount_out_min: int,
    path: list[str],
    recipient: str,
    deadline: int,
) -> str:
    encoded_path = _pad_uint(len(path)) + "".join(_pad_address(item) for item in path)
    return (
        "0x791ac947"
        + _pad_uint(amount_in)
        + _pad_uint(amount_out_min)
        + _pad_uint(160)
        + _pad_address(recipient)
        + _pad_uint(deadline)
        + encoded_path
    )


def exact_input_single_data(
    *,
    token_in: str,
    token_out: str,
    fee: int,
    recipient: str,
    amount_in: int,
    amount_out_min: int,
) -> str:
    return (
        "0x04e45aaf"
        + _pad_address(token_in)
        + _pad_address(token_out)
        + _pad_uint(fee)
        + _pad_address(recipient)
        + _pad_uint(amount_in)
        + _pad_uint(amount_out_min)
        + _pad_uint(0)
    )


def approve_data(*, spender: str, amount: int) -> str:
    return "0x095ea7b3" + _pad_address(spender) + _pad_uint(amount)


def weth_deposit_data() -> str:
    return "0xd0e30db0"


def weth_withdraw_data(amount: int) -> str:
    return "0x2e1a7d4d" + _pad_uint(amount)


def evm_calldata_selector(unsigned_payload: str | None) -> str | None:
    """Return the 4-byte calldata selector from a decoded EVM call, if present."""
    if not unsigned_payload:
        return None
    data: str | None = None
    if unsigned_payload.startswith("{"):
        import json

        try:
            parsed = json.loads(unsigned_payload)
        except json.JSONDecodeError:
            return None
        if isinstance(parsed, dict) and parsed.get("data"):
            data = str(parsed["data"])
    else:
        prefixed = unsigned_payload.startswith(("0x", "0X"))
        raw_hex = unsigned_payload[2:] if prefixed else unsigned_payload
        try:
            raw = bytes.fromhex(raw_hex)
        except ValueError:
            data = unsigned_payload if prefixed else f"0x{unsigned_payload}"
        else:
            from mtip.signer.simulation import _decode_unsigned_eip1559

            decoded = _decode_unsigned_eip1559(raw)
            if decoded and decoded.get("data"):
                data = decoded["data"]
            elif unsigned_payload.startswith(("0x", "0X")) and len(raw_hex) >= 8:
                data = unsigned_payload
    if not data:
        return None
    hex_data = data[2:] if data.startswith(("0x", "0X")) else data
    if len(hex_data) < 8:
        return None
    return hex_data[:8].lower()


def is_preparatory_evm_payload(unsigned_payload: str | None) -> bool:
    selector = evm_calldata_selector(unsigned_payload)
    return selector in PREPARATORY_SELECTORS


def _call_object(unsigned_payload: str) -> dict[str, str] | None:
    if not unsigned_payload:
        return None
    if unsigned_payload.startswith("{"):
        import json

        try:
            parsed = json.loads(unsigned_payload)
        except json.JSONDecodeError:
            return None
        if isinstance(parsed, dict) and parsed.get("to") and parsed.get("data"):
            call = {"to": str(parsed["to"]), "data": str(parsed["data"])}
            if parsed.get("from"):
                call["from"] = str(parsed["from"])
            if parsed.get("value"):
                call["value"] = str(parsed["value"])
            return call
        return None
    if unsigned_payload.startswith("0x") and len(unsigned_payload) > 10:
        return {"data": unsigned_payload}
    return None
