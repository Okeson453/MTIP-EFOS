"""Solana production-priority execution adapter."""

from __future__ import annotations

from typing import Any

from mtip.core.time import utcnow
from mtip.providers.errors import ProviderError
from mtip.providers.market import JupiterClient
from mtip.providers.rpc import JsonRpcClient


class SolanaExecutionAdapter:
    slug = "solana"
    family = "solana"
    execution_supported = True

    def __init__(self, rpc: JsonRpcClient, jupiter: JupiterClient) -> None:
        self._rpc = rpc
        self._jupiter = jupiter

    async def readiness(self) -> dict[str, Any]:
        rpc_ok = False
        blockhash = None
        block_height = None
        last_valid = None
        priority_fee = None
        reason = None
        try:
            health = await self._rpc.call("getHealth")
            latest = await self._rpc.call("getLatestBlockhash", [{"commitment": "confirmed"}])
            block_height = await self._rpc.call("getBlockHeight", [{"commitment": "confirmed"}])
            value = latest.get("value") if isinstance(latest, dict) else None
            if isinstance(value, dict):
                blockhash = value.get("blockhash")
                last_valid = value.get("lastValidBlockHeight")
            rpc_ok = health == "ok" and isinstance(blockhash, str)
            priority_fee = await self.priority_fee_lamports()
        except ProviderError as exc:
            reason = str(exc)
        fresh = (
            isinstance(block_height, int)
            and isinstance(last_valid, int)
            and block_height <= last_valid
        )
        quote = await self.quote(
            {
                "input_mint": "So11111111111111111111111111111111111111112",
                "output_mint": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
                "amount": 1_000_000,
                "slippage_bps": 50,
            }
        )
        return {
            "chain": self.slug,
            "family": self.family,
            "rpc_ok": rpc_ok,
            "quote_ready": bool(quote.get("available")),
            "simulation_ready": rpc_ok,
            "execution_supported": True,
            "blockhash": blockhash,
            "block_height": block_height,
            "last_valid_block_height": last_valid,
            "blockhash_fresh": fresh,
            "priority_fee_lamports": priority_fee,
            "preview_quote": quote,
            "reason": reason
            if reason
            else (None if rpc_ok and quote.get("available") else "solana_route_or_rpc_unavailable"),
        }

    async def quote(self, request: dict[str, Any]) -> dict[str, Any]:
        input_mint = str(request.get("input_mint") or "")
        output_mint = str(request.get("output_mint") or "")
        amount = request.get("amount")
        slippage_bps = int(request.get("slippage_bps") or 50)
        if not input_mint or not output_mint or not isinstance(amount, int) or amount <= 0:
            return {
                "available": False,
                "reason": "quote_request_incomplete",
                "chain": self.slug,
            }
        try:
            payload = await self._jupiter.quote(
                input_mint=input_mint,
                output_mint=output_mint,
                amount=amount,
                slippage_bps=slippage_bps,
            )
        except ProviderError as exc:
            return {"available": False, "reason": str(exc), "chain": self.slug}
        if not isinstance(payload, dict) or payload.get("outAmount") in {None, ""}:
            return {
                "available": False,
                "reason": "jupiter_quote_unavailable",
                "chain": self.slug,
                "raw": payload,
            }
        route_plan = payload.get("routePlan")
        venues = []
        if isinstance(route_plan, list):
            for step in route_plan:
                if isinstance(step, dict):
                    info = step.get("swapInfo")
                    if isinstance(info, dict) and info.get("label"):
                        venues.append(str(info["label"]))
        return {
            "available": True,
            "chain": self.slug,
            "venue": "jupiter",
            "input_mint": payload.get("inputMint"),
            "output_mint": payload.get("outputMint"),
            "in_amount": payload.get("inAmount"),
            "out_amount": payload.get("outAmount"),
            "other_amount_threshold": payload.get("otherAmountThreshold"),
            "price_impact_pct": payload.get("priceImpactPct"),
            "slippage_bps": payload.get("slippageBps", slippage_bps),
            "route_venues": venues,
            "raw": payload,
            "quoted_at": utcnow().isoformat(),
            "result_label": "quote_preview",
            "broadcast": False,
        }

    async def build_swap(
        self,
        *,
        quote_response: dict[str, Any],
        user_public_key: str,
        priority_fee_lamports: int,
    ) -> dict[str, Any]:
        try:
            payload = await self._jupiter.swap(
                quote_response=quote_response,
                user_public_key=user_public_key,
                priority_fee_lamports=priority_fee_lamports,
            )
        except ProviderError as exc:
            return {"available": False, "reason": str(exc)}
        tx = payload.get("swapTransaction") if isinstance(payload, dict) else None
        if not isinstance(tx, str) or not tx:
            return {"available": False, "reason": "jupiter_swap_transaction_unavailable"}
        return {"available": True, "swap_transaction": tx, "raw": payload}

    async def simulate(self, unsigned_payload: str) -> dict[str, Any]:
        try:
            result = await self._rpc.call(
                "simulateTransaction",
                [
                    unsigned_payload,
                    {
                        "encoding": "base64",
                        "sigVerify": False,
                        "replaceRecentBlockhash": False,
                        "commitment": "confirmed",
                    },
                ],
            )
        except ProviderError as exc:
            return {"ok": False, "reason": str(exc)}
        value = result.get("value") if isinstance(result, dict) else None
        if not isinstance(value, dict):
            return {"ok": False, "reason": "solana_simulation_unavailable"}
        if value.get("err") is not None:
            return {"ok": False, "reason": "solana_simulation_failed", "err": value.get("err")}
        return {
            "ok": True,
            "reason": "solana_simulation_ok",
            "units": value.get("unitsConsumed"),
        }

    async def priority_fee_lamports(self) -> int | None:
        try:
            rows = await self._rpc.call("getRecentPrioritizationFees", [[]])
        except ProviderError:
            return None
        if not isinstance(rows, list) or not rows:
            return None
        fees = [
            int(row["prioritizationFee"])
            for row in rows
            if isinstance(row, dict) and isinstance(row.get("prioritizationFee"), int)
        ]
        if not fees:
            return None
        fees.sort()
        return fees[len(fees) // 2]

    async def blockhash_fresh(self) -> dict[str, Any]:
        latest = await self._rpc.call("getLatestBlockhash", [{"commitment": "confirmed"}])
        height = await self._rpc.call("getBlockHeight", [{"commitment": "confirmed"}])
        value = latest.get("value") if isinstance(latest, dict) else {}
        last_valid = value.get("lastValidBlockHeight") if isinstance(value, dict) else None
        fresh = isinstance(height, int) and isinstance(last_valid, int) and height <= last_valid
        return {
            "fresh": fresh,
            "blockhash": value.get("blockhash") if isinstance(value, dict) else None,
            "block_height": height,
            "last_valid_block_height": last_valid,
        }

    async def broadcast(self, signed_transaction: str) -> dict[str, Any]:
        signature = await self._rpc.call(
            "sendTransaction",
            [
                signed_transaction,
                {
                    "encoding": "base64",
                    "skipPreflight": False,
                    "preflightCommitment": "confirmed",
                },
            ],
        )
        if not isinstance(signature, str) or not signature:
            return {"ok": False, "reason": "solana_broadcast_rejected"}
        return {"ok": True, "tx_hash": signature}

    async def confirm(self, tx_hash: str) -> dict[str, Any]:
        result = await self._rpc.call(
            "getSignatureStatuses",
            [[tx_hash], {"searchTransactionHistory": True}],
        )
        values = result.get("value") if isinstance(result, dict) else None
        status = values[0] if isinstance(values, list) and values else None
        if not isinstance(status, dict):
            return {"status": "pending", "tx_hash": tx_hash}
        if status.get("err") is not None:
            return {"status": "failed", "tx_hash": tx_hash, "err": status.get("err")}
        confirmation = status.get("confirmationStatus")
        if confirmation in {"confirmed", "finalized"}:
            return {
                "status": "confirmed",
                "tx_hash": tx_hash,
                "slot": status.get("slot"),
                "confirmation": confirmation,
            }
        return {"status": "pending", "tx_hash": tx_hash, "confirmation": confirmation}

    async def token_balance(self, *, owner: str, mint: str) -> int | None:
        try:
            result = await self._rpc.call(
                "getTokenAccountsByOwner",
                [owner, {"mint": mint}, {"encoding": "jsonParsed", "commitment": "confirmed"}],
            )
        except ProviderError:
            return None
        rows = result.get("value") if isinstance(result, dict) else None
        if not isinstance(rows, list):
            return None
        total = 0
        found = False
        for row in rows:
            if not isinstance(row, dict):
                continue
            account = row.get("account")
            data = account.get("data") if isinstance(account, dict) else None
            parsed = data.get("parsed") if isinstance(data, dict) else None
            info = parsed.get("info") if isinstance(parsed, dict) else None
            amount = info.get("tokenAmount") if isinstance(info, dict) else None
            raw = amount.get("amount") if isinstance(amount, dict) else None
            if isinstance(raw, str) and raw.isdigit():
                total += int(raw)
                found = True
        return total if found else 0

    async def native_balance(self, address: str) -> dict[str, Any] | None:
        result = await self._rpc.call("getBalance", [address, {"commitment": "confirmed"}])
        value = result.get("value") if isinstance(result, dict) else None
        if not isinstance(value, int):
            return None
        return {"address": address, "lamports": value, "symbol": "SOL"}
