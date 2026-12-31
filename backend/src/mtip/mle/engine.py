"""MLE cycle: readiness, gated execution, confirmation, stops, and reconciliation."""

from __future__ import annotations

import time
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.cache.redis import RedisClient
from mtip.config import Settings
from mtip.core.time import utcnow
from mtip.db.models.trading import TradeProposal
from mtip.ingestion.publisher import IngestionPublisher
from mtip.logging import get_logger
from mtip.metrics import EXECUTION_LATENCY
from mtip.mle.adapters.evm import (
    EvmExecutionAdapter,
    approve_data,
    exact_input_single_data,
    swap_exact_eth_for_tokens_data,
    swap_exact_tokens_for_eth_data,
    weth_deposit_data,
)
from mtip.mle.adapters.registry import build_execution_adapters
from mtip.mle.adapters.solana import SolanaExecutionAdapter
from mtip.mle.evm_tx import signed_eip1559, unsigned_eip1559
from mtip.mle.freshness import proposal_is_expired, quote_is_stale
from mtip.mle.gates import LiveGate, evaluate_live_gate
from mtip.mle.persist import MleStore
from mtip.mle.reconcile import reconcile_ledger
from mtip.mle.solana_tx import (
    b58encode,
    decode_transaction,
    encode_transaction,
    insert_signature,
)
from mtip.mle.types import EVM_CHAINS, RESULT_BLOCKED, RESULT_LIVE, RESULT_PAPER
from mtip.mle.venues import probe_solana_venues
from mtip.providers.http import HttpProvider
from mtip.providers.integrity import IntegrityStore
from mtip.providers.market import JupiterClient
from mtip.rme.checks import evaluate_during_execution
from mtip.rme.persist import RmeStore
from mtip.signer.keccak import keccak256

logger = get_logger(__name__)

RECONCILE_KEY = "mtip:mle:reconciliation"
VENUES_KEY = "mtip:mle:venues"


class MleEngine:
    def __init__(
        self,
        settings: Settings,
        session: AsyncSession,
        publisher: IngestionPublisher,
        redis: RedisClient,
        http: HttpProvider,
    ) -> None:
        self.settings = settings
        self.session = session
        self.publisher = publisher
        self.redis = redis
        self.http = http
        self.store = MleStore(session)
        self.rme = RmeStore(session)
        self.adapters = build_execution_adapters(settings, http)

    async def run_cycle(self) -> dict[str, Any]:
        correlation_id = uuid.uuid4()
        mode_row, _config = await self.rme.ensure_defaults(self.settings)
        limits = await self.rme.load_limits(self.settings)
        signer = await self._signer_status()
        gate = evaluate_live_gate(
            mode=mode_row.mode,
            live_trading_enabled=self.settings.live_trading_enabled,
            signer_enabled=self.settings.signer_enabled,
            signer_ready=bool(signer.get("ready")),
        )
        venues = await probe_solana_venues(self.settings, self.http)
        await self.redis.set(VENUES_KEY, _json(venues), ttl_seconds=300)
        readiness = await self._refresh_readiness(gate, signer)
        blocked = await self._process_proposals(
            gate, limits, correlation_id, mode=mode_row.mode, signer_ready=bool(signer.get("ready"))
        )
        confirmed = await self._confirm_submitted(correlation_id)
        exits = await self._manage_exits(
            gate,
            correlation_id,
            mode=mode_row.mode,
            signer_ready=bool(signer.get("ready")),
        )
        reconciliation = await reconcile_ledger(self.session)
        chain_balances = await self._observe_chain_balances(signer)
        reconciliation["mode"] = mode_row.mode
        reconciliation["broadcast_allowed"] = gate.allowed
        reconciliation["chain_balances"] = chain_balances
        reconciliation["chain_balances_available"] = bool(chain_balances)
        await self.redis.set(RECONCILE_KEY, _json(reconciliation), ttl_seconds=300)
        summary = {
            "status": "running",
            "mode": mode_row.mode,
            "broadcast_allowed": gate.allowed,
            "gate_reasons": list(gate.reasons),
            "chains": len(readiness),
            "blocked_proposals": blocked,
            "confirmed": confirmed,
            "exit_attempts": exits,
            "reconciliation_balanced": reconciliation["balanced"],
            "correlation_id": str(correlation_id),
        }
        await self.publisher.publish(
            "mle.cycle.completed",
            summary,
            idempotency_key=f"mle.cycle.completed:{utcnow().strftime('%Y%m%d%H%M%S')}",
            correlation_id=correlation_id,
        )
        await self.session.commit()
        return summary

    async def preview_quote(self, chain: str, request: dict[str, Any]) -> dict[str, Any]:
        adapter = self.adapters.get(chain)
        if adapter is None:
            return {"available": False, "reason": "unknown_chain", "broadcast": False}
        from mtip.chains.capabilities import capabilities_for

        if not capabilities_for(chain).quote:
            return {
                "available": False,
                "reason": f"quote_unsupported_for_{chain}",
                "broadcast": False,
                "chain": chain,
            }
        quote = await adapter.quote(request)
        if not isinstance(quote, dict):
            return {"available": False, "reason": "invalid_quote", "broadcast": False}
        quote["broadcast"] = False
        quote["result_label"] = "quote_preview"
        return quote

    async def _refresh_readiness(
        self, gate: LiveGate, signer: dict[str, Any]
    ) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for slug, adapter in self.adapters.items():
            try:
                payload = await adapter.readiness()
            except Exception as exc:  # noqa: BLE001
                payload = {
                    "chain": slug,
                    "family": getattr(adapter, "family", "unknown"),
                    "rpc_ok": False,
                    "quote_ready": False,
                    "simulation_ready": False,
                    "execution_supported": bool(getattr(adapter, "execution_supported", False)),
                    "reason": str(exc),
                }
            payload["signing_ready"] = bool(signer.get("ready")) and bool(
                payload.get("execution_supported")
            )
            payload["broadcast_allowed"] = gate.allowed and bool(payload.get("execution_supported"))
            if not gate.allowed and payload.get("execution_supported"):
                payload["reason"] = payload.get("reason") or "; ".join(gate.reasons)
            await self.store.upsert_chain_status(payload)
            rows.append(payload)
            await self.publisher.publish(
                "mle.readiness.updated",
                {
                    "chain": slug,
                    "rpc_ok": payload.get("rpc_ok"),
                    "broadcast_allowed": payload.get("broadcast_allowed"),
                },
                idempotency_key=f"mle.readiness.updated:{slug}:{utcnow().strftime('%Y%m%d%H%M')}",
                correlation_id=uuid.uuid4(),
            )
        return rows

    async def _process_proposals(
        self,
        gate: LiveGate,
        limits: Any,
        correlation_id: uuid.UUID,
        *,
        mode: str,
        signer_ready: bool,
    ) -> int:
        blocked = 0
        integrity = await self._integrity()
        emergency_exit_allowed = (
            mode == "emergency_suspension"
            and self.settings.live_trading_enabled
            and self.settings.signer_enabled
            and signer_ready
        )
        for proposal in await self.store.approved_proposals():
            token = await self.store.load_token(proposal.token_id)
            chain = await self.store.load_chain(token.chain_id) if token is not None else None
            chain_slug = chain.slug if chain is not None else "unknown"
            existing = await self.store.order_by_idempotency(f"mle.order:{proposal.id}")
            if existing is not None and (
                existing.status
                in {
                    "submitted",
                    "partial",
                    "filled",
                    "failed",
                    "cancelled",
                }
                or (existing.status == "pending" and existing.tx_hash)
                or existing.failure_reason == "broadcast_status_uncertain"
            ):
                continue
            signed_attempt = await self.store.attempt_by_idempotency(
                f"mle.sign.attempt:{proposal.id}"
            )
            evm_signed = await self.store.attempt_by_idempotency(
                f"mle.sign.attempt:{proposal.id}:swap"
            )
            if (signed_attempt is not None and signed_attempt.status == "succeeded") or (
                evm_signed is not None and evm_signed.status == "succeeded"
            ):
                if existing is not None and not existing.tx_hash:
                    existing.failure_reason = "broadcast_status_uncertain"
                continue
            emergency_sell = proposal.side == "sell" and emergency_exit_allowed
            if not emergency_sell and proposal_is_expired(
                proposal.created_at,
                max_age_seconds=self.settings.proposal_max_age_seconds,
            ):
                proposal.status = "expired"
                from mtip.rme.reservations import release_reservation

                await release_reservation(
                    self.session, proposal_id=proposal.id, reason="proposal_expired"
                )
                await self._block(
                    proposal, "proposal_expired", chain.id if chain is not None else None
                )
                blocked += 1
                continue
            if not gate.allowed and not emergency_sell:
                await self.store.record_attempt(
                    idempotency_key=f"mle.gate:{proposal.id}",
                    stage="gate",
                    status="blocked",
                    result_label=RESULT_BLOCKED,
                    reason="; ".join(gate.reasons),
                    proposal_id=proposal.id,
                    chain_id=chain.id if chain is not None else None,
                    detail={"mode_gate": gate.as_dict(), "chain": chain_slug},
                )
                blocked += 1
                continue
            await self._execute_live(
                proposal,
                chain_slug=chain_slug,
                limits=limits,
                integrity_reliable=bool(integrity.get("market_data_reliable")),
                correlation_id=correlation_id,
                emergency_exit=emergency_sell,
            )
        return blocked

    async def _execute_live(
        self,
        proposal: Any,
        *,
        chain_slug: str,
        limits: Any,
        integrity_reliable: bool,
        correlation_id: uuid.UUID,
        emergency_exit: bool = False,
    ) -> None:
        adapter = self.adapters.get(chain_slug)
        token = await self.store.load_token(proposal.token_id)
        chain = await self.store.chain_by_slug(chain_slug)
        if adapter is None or token is None or chain is None:
            chain_id = chain.id if chain is not None else None
            await self._block(proposal, "execution_adapter_unavailable", chain_id)
            return
        from mtip.chains.capabilities import capabilities_for

        flags = capabilities_for(chain_slug)
        for capability in ("quote", "simulation", "signing", "broadcast"):
            if not flags.supports(capability):
                await self._block(proposal, f"{capability}_unsupported_for_{chain_slug}", chain.id)
                return
        if not getattr(adapter, "execution_supported", False):
            await self._block(proposal, "chain_execution_unsupported", chain.id)
            return
        authorization = await self.store.authorization_for(proposal.id)
        if authorization is None or authorization.status != "issued":
            await self._block(proposal, "rme_authorization_missing", chain.id)
            return
        from mtip.security.authorization_tokens import reveal_authorization_token

        authorization_secret = reveal_authorization_token(self.settings, authorization)
        during = evaluate_during_execution(
            mode="emergency_suspension" if emergency_exit else "live",
            order_status="pending",
            observed_slippage_bps=None,
            limits=limits,
            integrity_reliable=integrity_reliable,
            side=proposal.side,
        )
        if during.decision != "approve":
            await self._block(proposal, "; ".join(during.reasons), chain.id)
            return
        if chain_slug == "solana" and isinstance(adapter, SolanaExecutionAdapter):
            await self._execute_solana(
                proposal,
                adapter=adapter,
                token_address=token.address,
                chain_id=chain.id,
                authorization_token=authorization_secret,
                limits=limits,
                correlation_id=correlation_id,
                emergency_exit=emergency_exit,
            )
            return
        if chain_slug in EVM_CHAINS and isinstance(adapter, EvmExecutionAdapter):
            await self._execute_evm(
                proposal,
                adapter=adapter,
                token_address=token.address,
                chain_id=chain.id,
                authorization_token=authorization_secret,
                correlation_id=correlation_id,
                emergency_exit=emergency_exit,
            )
            return
        await self._block(proposal, "chain_execution_unsupported", chain.id)

    async def _execute_solana(
        self,
        proposal: Any,
        *,
        adapter: SolanaExecutionAdapter,
        token_address: str,
        chain_id: uuid.UUID,
        authorization_token: str,
        limits: Any,
        correlation_id: uuid.UUID,
        emergency_exit: bool = False,
    ) -> None:
        signer = await self._signer_status()
        public_hex = signer.get("solana_public_key")
        if not isinstance(public_hex, str) or not public_hex:
            await self._block(proposal, "solana_trading_wallet_unavailable", chain_id)
            return
        public_key = b58encode(bytes.fromhex(public_hex))
        input_mint = "So11111111111111111111111111111111111111112"
        output_mint = token_address
        token = await self.store.load_token(proposal.token_id)
        if proposal.side == "sell":
            observed = await adapter.token_balance(owner=public_key, mint=token_address)
            if observed is None or observed <= 0:
                await self._block(proposal, "solana_token_balance_unavailable", chain_id)
                return
            amount = await self._capped_sell_raw(proposal, token, observed)
            if amount is None:
                await self._block(proposal, "live_position_quantity_unavailable", chain_id)
                return
            input_mint, output_mint = token_address, input_mint
        else:
            sized = await self._lamports_from_usd(proposal.size_usd)
            if sized is None:
                await self._block(proposal, "sol_price_or_order_size_unavailable", chain_id)
                return
            amount = sized
        quote_started = time.perf_counter()
        quote = await adapter.quote(
            {
                "input_mint": input_mint,
                "output_mint": output_mint,
                "amount": amount,
                "slippage_bps": min(int(limits.max_slippage_bps), 150),
            }
        )
        EXECUTION_LATENCY.labels(stage="quote", chain="solana").observe(
            time.perf_counter() - quote_started
        )
        await self.store.record_attempt(
            idempotency_key=f"mle.quote:{proposal.id}",
            stage="quote",
            status="succeeded" if quote.get("available") else "failed",
            result_label=RESULT_LIVE,
            reason=None if quote.get("available") else str(quote.get("reason")),
            proposal_id=proposal.id,
            chain_id=chain_id,
            detail={"out_amount": quote.get("out_amount"), "venues": quote.get("route_venues")},
        )
        if not quote.get("available"):
            await self._block(proposal, str(quote.get("reason") or "quote_unavailable"), chain_id)
            return
        if quote_is_stale(quote, max_age_seconds=self.settings.max_quote_age_seconds):
            await self._block(proposal, "quote_stale", chain_id)
            return
        impact_bps = _impact_bps(quote.get("price_impact_pct"))
        if impact_bps is None or impact_bps > int(limits.max_slippage_bps):
            await self._block(proposal, "slippage_exceeds_limit_or_unverified", chain_id)
            return
        freshness = await adapter.blockhash_fresh()
        if not freshness.get("fresh"):
            await self._block(proposal, "solana_blockhash_stale", chain_id)
            return
        priority = await adapter.priority_fee_lamports()
        if priority is None:
            await self._block(proposal, "solana_priority_fee_unavailable", chain_id)
            return
        if priority > int(self.settings.solana_max_priority_fee_lamports):
            await self._block(proposal, "priority_fee_exceeds_limit", chain_id)
            return
        built = await adapter.build_swap(
            quote_response=quote["raw"],
            user_public_key=public_key,
            priority_fee_lamports=priority,
        )
        if not built.get("available"):
            await self._block(proposal, str(built.get("reason")), chain_id)
            return
        unsigned = str(built["swap_transaction"])
        simulate_started = time.perf_counter()
        simulation = await adapter.simulate(unsigned)
        EXECUTION_LATENCY.labels(stage="simulation", chain="solana").observe(
            time.perf_counter() - simulate_started
        )
        await self.store.record_attempt(
            idempotency_key=f"mle.simulate:{proposal.id}",
            stage="simulate",
            status="succeeded" if simulation.get("ok") else "failed",
            result_label=RESULT_LIVE,
            reason=str(simulation.get("reason")),
            proposal_id=proposal.id,
            chain_id=chain_id,
            detail={"units": simulation.get("units")},
        )
        from mtip.intel.adversarial import MevGuardian

        report = await self.rme.latest_report(proposal.token_id)
        mev = await MevGuardian(self.session).assess(
            proposal_id=proposal.id,
            chain_slug="solana",
            simulation_ok=bool(simulation.get("ok")),
            slippage_bps=impact_bps,
            max_slippage_bps=int(limits.max_slippage_bps),
            liquidity_usd=report.liquidity_usd if report is not None else None,
            priority_fee=priority,
            max_priority_fee=int(self.settings.solana_max_priority_fee_lamports),
        )
        if not mev["allowed"]:
            reason = (
                str(simulation.get("reason"))
                if not simulation.get("ok")
                else ";".join(mev["reasons"])[:120]
            )
            await self._block(proposal, reason, chain_id)
            return
        filled_raw = quote.get("out_amount") if proposal.side == "buy" else str(amount)
        order, duplicate = await self.store.create_order(
            proposal=proposal,
            chain_id=chain_id,
            idempotency_key=f"mle.order:{proposal.id}",
            requested_qty=Decimal(amount),
            venue="jupiter",
            slippage_bps=int(limits.max_slippage_bps),
            route={
                "venues": quote.get("route_venues"),
                "out_amount": quote.get("out_amount"),
                "filled_token_qty": _token_qty(token, filled_raw),
                "size_usd": str(proposal.size_usd) if proposal.size_usd is not None else None,
            },
        )
        if duplicate and (order.status in {"submitted", "filled"} or order.tx_hash):
            return
        signed = await self._sign(
            chain_slug="solana",
            key_id="solana-trading",
            unsigned_payload=unsigned,
            authorization_token=authorization_token,
            idempotency_key=f"mle.sign:{proposal.id}",
            nonce=f"solana:{proposal.id}",
            purpose="emergency_exit" if emergency_exit else "trading",
        )
        await self.store.record_attempt(
            idempotency_key=f"mle.sign.attempt:{proposal.id}",
            stage="sign",
            status="succeeded" if signed.get("status") == "signed" else "failed",
            result_label=RESULT_LIVE,
            reason=str(signed.get("reason")),
            order_id=order.id,
            proposal_id=proposal.id,
            chain_id=chain_id,
        )
        if signed.get("status") != "signed" or not signed.get("signature"):
            order.status = "failed"
            order.failure_reason = str(signed.get("reason") or "signing_failed")
            from mtip.rme.reservations import release_reservation

            await release_reservation(
                self.session, proposal_id=proposal.id, reason="signing_failed"
            )
            return
        signature = bytes.fromhex(str(signed["signature"]))
        assembled = encode_transaction(insert_signature(decode_transaction(unsigned), signature))
        try:
            broadcast = await adapter.broadcast(assembled)
        except Exception as exc:  # noqa: BLE001
            order.status = "pending"
            order.failure_reason = "broadcast_status_uncertain"
            await self.store.record_attempt(
                idempotency_key=f"mle.broadcast:{proposal.id}",
                stage="broadcast",
                status="failed",
                result_label=RESULT_LIVE,
                reason="broadcast_status_uncertain",
                order_id=order.id,
                proposal_id=proposal.id,
                chain_id=chain_id,
                broadcast=False,
                detail={"error": str(exc)[:200]},
            )
            return
        await self.store.record_attempt(
            idempotency_key=f"mle.broadcast:{proposal.id}",
            stage="broadcast",
            status="succeeded" if broadcast.get("ok") else "failed",
            result_label=RESULT_LIVE,
            reason=None if broadcast.get("ok") else str(broadcast.get("reason")),
            order_id=order.id,
            proposal_id=proposal.id,
            chain_id=chain_id,
            broadcast=bool(broadcast.get("ok")),
            detail={"tx_hash": broadcast.get("tx_hash")},
        )
        if not broadcast.get("ok"):
            order.status = "failed"
            order.failure_reason = str(broadcast.get("reason") or "broadcast_failed")
            from mtip.rme.reservations import release_reservation

            await release_reservation(
                self.session, proposal_id=proposal.id, reason="broadcast_failed"
            )
            return
        order.status = "submitted"
        order.tx_hash = str(broadcast["tx_hash"])
        await self.rme.record_broadcast_hash(proposal_id=proposal.id, tx_hash=order.tx_hash)
        order.submitted_at = utcnow()
        order.priority_fee_native = (
            Decimal(priority) / Decimal(1_000_000_000) if priority is not None else None
        )
        await self.store.upsert_receipt(
            order=order,
            tx_hash=order.tx_hash,
            status="pending",
            slot_or_block=None,
            fee_native=order.priority_fee_native,
            raw={"broadcast": True},
        )
        await self.publisher.publish(
            "mle.order.submitted",
            {"order_id": str(order.id), "tx_hash": order.tx_hash, "result_label": RESULT_LIVE},
            idempotency_key=f"mle.order.submitted:{order.id}",
            correlation_id=correlation_id,
        )

    async def _execute_evm(
        self,
        proposal: Any,
        *,
        adapter: EvmExecutionAdapter,
        token_address: str,
        chain_id: uuid.UUID,
        authorization_token: str,
        correlation_id: uuid.UUID,
        emergency_exit: bool = False,
    ) -> None:
        signer = await self._signer_status()
        public_hex = signer.get("evm_public_key")
        if not isinstance(public_hex, str) or not public_hex:
            await self._block(proposal, "evm_trading_wallet_unavailable", chain_id)
            return
        owner = _evm_address(public_hex)
        limits = await self.rme.load_limits(self.settings)
        slippage_bps = int(limits.max_slippage_bps)
        native_price = await adapter.native_usd_price()
        if not native_price.get("available"):
            await self._block(proposal, "evm_native_price_unavailable", chain_id)
            return
        amount_in, amount_reason = await self._evm_amount_in(
            proposal=proposal,
            adapter=adapter,
            owner=owner,
            token_address=token_address,
            native_price_usd=Decimal(str(native_price["price_usd"])),
        )
        if amount_in is None:
            await self._block(proposal, amount_reason, chain_id)
            return
        token_in = adapter.config["wrapped_native"] if proposal.side == "buy" else token_address
        token_out = token_address if proposal.side == "buy" else adapter.config["wrapped_native"]
        quote_started = time.perf_counter()
        quote = await adapter.quote(
            {"token_in": token_in, "token_out": token_out, "amount": amount_in}
        )
        EXECUTION_LATENCY.labels(stage="quote", chain=adapter.slug).observe(
            time.perf_counter() - quote_started
        )
        if not quote.get("available"):
            reason = str(quote.get("reason") or "evm_quote_unavailable")
            await self._block(proposal, reason, chain_id)
            return
        if quote_is_stale(quote, max_age_seconds=self.settings.max_quote_age_seconds):
            await self._block(proposal, "quote_stale", chain_id)
            return
        amount_out = int(str(quote.get("amount_out") or "0"))
        min_out = amount_out * (10_000 - slippage_bps) // 10_000
        if min_out <= 0:
            await self._block(proposal, "evm_slippage_floor_unavailable", chain_id)
            return
        spender = adapter.config["swap_router"]
        if proposal.side == "sell" or adapter.config["quote_kind"] == "v3":
            approval_token = (
                token_address if proposal.side == "sell" else adapter.config["wrapped_native"]
            )
            prepared = await self._ensure_evm_allowance(
                proposal=proposal,
                adapter=adapter,
                owner=owner,
                token=approval_token,
                spender=spender,
                amount=amount_in,
                chain_id=chain_id,
                authorization_token=authorization_token,
                purpose="emergency_exit" if emergency_exit else "trading",
            )
            if not prepared:
                return
        if proposal.side == "buy" and adapter.config["quote_kind"] == "v3":
            wrapped = await adapter.token_balance(
                token=adapter.config["wrapped_native"], owner=owner
            )
            if wrapped is None:
                await self._block(proposal, "wrapped_native_balance_unavailable", chain_id)
                return
            if wrapped < amount_in:
                deposited = await self._submit_evm_call(
                    proposal=proposal,
                    adapter=adapter,
                    owner=owner,
                    chain_id=chain_id,
                    authorization_token=authorization_token,
                    step="wrap",
                    to=adapter.config["wrapped_native"],
                    data=weth_deposit_data(),
                    value=amount_in,
                    consume_order=False,
                    purpose="emergency_exit" if emergency_exit else "trading",
                )
                if not deposited:
                    return
        token = await self.store.load_token(proposal.token_id)
        filled_raw = str(amount_out) if proposal.side == "buy" else str(amount_in)
        order, duplicate = await self.store.create_order(
            proposal=proposal,
            chain_id=chain_id,
            idempotency_key=f"mle.order:{proposal.id}",
            requested_qty=Decimal(amount_in),
            venue=adapter.config["venue"],
            slippage_bps=slippage_bps,
            route={
                "amount_out": str(amount_out),
                "min_out": str(min_out),
                "filled_token_qty": _token_qty(token, filled_raw),
                "size_usd": str(proposal.size_usd) if proposal.size_usd is not None else None,
                "native_price_usd": native_price.get("price_usd"),
            },
        )
        if duplicate and (order.status in {"submitted", "filled"} or order.tx_hash):
            return
        deadline = int(utcnow().timestamp()) + 120
        if adapter.config["quote_kind"] == "v2" and proposal.side == "buy":
            calldata = swap_exact_eth_for_tokens_data(
                amount_out_min=min_out,
                path=[adapter.config["wrapped_native"], token_address],
                recipient=owner,
                deadline=deadline,
            )
            value = amount_in
        elif adapter.config["quote_kind"] == "v2":
            calldata = swap_exact_tokens_for_eth_data(
                amount_in=amount_in,
                amount_out_min=min_out,
                path=[token_address, adapter.config["wrapped_native"]],
                recipient=owner,
                deadline=deadline,
            )
            value = 0
        else:
            calldata = exact_input_single_data(
                token_in=token_in,
                token_out=token_out,
                fee=3000,
                recipient=owner,
                amount_in=amount_in,
                amount_out_min=min_out,
            )
            value = 0
        submitted = await self._submit_evm_call(
            proposal=proposal,
            adapter=adapter,
            owner=owner,
            chain_id=chain_id,
            authorization_token=authorization_token,
            step="swap",
            to=spender,
            data=calldata,
            value=value,
            consume_order=True,
            order=order,
            purpose="emergency_exit" if emergency_exit else "trading",
        )
        if not submitted:
            return
        await self.publisher.publish(
            "mle.order.submitted",
            {"order_id": str(order.id), "tx_hash": order.tx_hash, "result_label": RESULT_LIVE},
            idempotency_key=f"mle.order.submitted:{order.id}",
            correlation_id=correlation_id,
        )

    async def _evm_amount_in(
        self,
        *,
        proposal: Any,
        adapter: EvmExecutionAdapter,
        owner: str,
        token_address: str,
        native_price_usd: Decimal,
    ) -> tuple[int | None, str]:
        if proposal.side == "sell":
            balance = await adapter.token_balance(token=token_address, owner=owner)
            if balance is None or balance <= 0:
                return None, "evm_token_balance_unavailable"
            token = await self.store.load_token(proposal.token_id)
            capped = await self._capped_sell_raw(proposal, token, balance)
            if capped is None:
                return None, "live_position_quantity_unavailable"
            return capped, ""
        if proposal.size_usd is None:
            return None, "evm_order_size_unavailable"
        try:
            size = Decimal(str(proposal.size_usd))
        except (InvalidOperation, ValueError):
            return None, "evm_order_size_unavailable"
        if size <= 0 or native_price_usd <= 0:
            return None, "evm_native_price_unavailable"
        wei = int((size / native_price_usd) * Decimal(10**18))
        if wei <= 0:
            return None, "evm_order_size_unavailable"
        return wei, ""

    async def _ensure_evm_allowance(
        self,
        *,
        proposal: Any,
        adapter: EvmExecutionAdapter,
        owner: str,
        token: str,
        spender: str,
        amount: int,
        chain_id: uuid.UUID,
        authorization_token: str,
        purpose: str = "trading",
    ) -> bool:
        allowance = await adapter.allowance(token=token, owner=owner, spender=spender)
        if allowance is None:
            await self._block(proposal, "erc20_allowance_unverified", chain_id)
            return False
        if allowance >= amount:
            return True
        return await self._submit_evm_call(
            proposal=proposal,
            adapter=adapter,
            owner=owner,
            chain_id=chain_id,
            authorization_token=authorization_token,
            step="approve",
            to=token,
            data=approve_data(spender=spender, amount=amount),
            value=0,
            consume_order=False,
            purpose=purpose,
        )

    async def _submit_evm_call(
        self,
        *,
        proposal: Any,
        adapter: EvmExecutionAdapter,
        owner: str,
        chain_id: uuid.UUID,
        authorization_token: str,
        step: str,
        to: str,
        data: str,
        value: int,
        consume_order: bool,
        order: Any | None = None,
        purpose: str = "trading",
    ) -> bool:
        nonce = await adapter.pending_nonce(owner)
        if nonce is None:
            await self._block(proposal, "evm_nonce_unavailable", chain_id)
            return False
        await self.store.reconcile_nonces(chain_id=chain_id, address=owner, observed_pending=nonce)
        reserved = await self.store.reserve_nonce(
            chain_id=chain_id,
            address=owner,
            observed_pending=nonce,
            proposal_key=f"mle.nonce:{proposal.id}:{step}",
        )
        fees = await adapter.priority_fees()
        max_fee = fees.get("max_fee_per_gas")
        max_priority = fees.get("max_priority_fee_per_gas")
        if max_fee is None or max_priority is None:
            await self.store.release_nonce(
                chain_id=chain_id,
                address=owner,
                reserved=reserved,
                proposal_key=f"mle.nonce:{proposal.id}:{step}",
            )
            await self._block(proposal, "eip1559_fee_unavailable", chain_id)
            return False
        if int(max_priority) > int(self.settings.evm_max_priority_fee_wei):
            await self.store.release_nonce(
                chain_id=chain_id,
                address=owner,
                reserved=reserved,
                proposal_key=f"mle.nonce:{proposal.id}:{step}",
            )
            await self._block(proposal, "priority_fee_exceeds_limit", chain_id)
            return False
        simulate_started = time.perf_counter()
        simulation = await adapter.simulate(json_call(to, data, owner, value))
        EXECUTION_LATENCY.labels(stage="simulation", chain=adapter.slug).observe(
            time.perf_counter() - simulate_started
        )
        gas_estimate = simulation.get("gas_estimate")
        await self.store.record_attempt(
            idempotency_key=f"mle.evm.{step}.simulate:{proposal.id}",
            stage="simulate",
            status="succeeded" if simulation.get("ok") else "failed",
            result_label=RESULT_LIVE,
            reason=str(simulation.get("reason")),
            proposal_id=proposal.id,
            chain_id=chain_id,
            order_id=order.id if order is not None else None,
            detail={
                "nonce": reserved,
                "fees": fees,
                "gas_estimate": gas_estimate,
                "step": step,
            },
        )
        from mtip.intel.adversarial import MevGuardian

        limits = await self.rme.load_limits(self.settings)
        report = await self.rme.latest_report(proposal.token_id)
        mev = await MevGuardian(self.session).assess(
            proposal_id=proposal.id,
            chain_slug=adapter.slug,
            simulation_ok=bool(simulation.get("ok")),
            slippage_bps=None,
            max_slippage_bps=int(limits.max_slippage_bps),
            configured_slippage_bps=int(limits.max_slippage_bps),
            liquidity_usd=report.liquidity_usd if report is not None else None,
            priority_fee=int(max_priority) if max_priority is not None else None,
            max_priority_fee=int(self.settings.evm_max_priority_fee_wei),
        )
        if not mev["allowed"]:
            await self.store.release_nonce(
                chain_id=chain_id,
                address=owner,
                reserved=reserved,
                proposal_key=f"mle.nonce:{proposal.id}:{step}",
            )
            await self._block(proposal, ";".join(mev["reasons"])[:120], chain_id)
            return False
        if not simulation.get("ok") or not isinstance(gas_estimate, int) or gas_estimate <= 0:
            await self.store.release_nonce(
                chain_id=chain_id,
                address=owner,
                reserved=reserved,
                proposal_key=f"mle.nonce:{proposal.id}:{step}",
            )
            reason = str(simulation.get("reason") or "evm_gas_estimate_unavailable")
            await self._block(proposal, reason, chain_id)
            return False
        unsigned = unsigned_eip1559(
            chain_id=adapter.chain_id_numeric,
            nonce=reserved,
            max_priority_fee=int(max_priority),
            max_fee=int(max_fee),
            gas_limit=max(gas_estimate * 12 // 10, gas_estimate + 10_000),
            to=to,
            value=value,
            data=bytes.fromhex(data[2:] if data.startswith("0x") else data),
        )
        unsigned_hex = "0x" + unsigned.hex()
        signed = await self._sign(
            chain_slug=adapter.slug,
            key_id=f"{adapter.slug}-trading",
            unsigned_payload=unsigned_hex,
            authorization_token=authorization_token,
            idempotency_key=f"mle.sign:{proposal.id}:{step}",
            nonce=f"evm:{proposal.id}:{step}:{reserved}",
            purpose=purpose,
        )
        await self.store.record_attempt(
            idempotency_key=f"mle.sign.attempt:{proposal.id}:{step}",
            stage="sign",
            status="succeeded" if signed.get("status") == "signed" else "failed",
            result_label=RESULT_LIVE,
            reason=str(signed.get("reason")),
            order_id=order.id if order is not None else None,
            proposal_id=proposal.id,
            chain_id=chain_id,
        )
        if signed.get("status") != "signed" or not signed.get("signature"):
            await self.store.release_nonce(
                chain_id=chain_id,
                address=owner,
                reserved=reserved,
                proposal_key=f"mle.nonce:{proposal.id}:{step}",
            )
            from mtip.rme.reservations import release_reservation

            await release_reservation(
                self.session, proposal_id=proposal.id, reason="signing_failed"
            )
            if order is not None and consume_order:
                order.status = "failed"
                order.failure_reason = str(signed.get("reason") or "signing_failed")
            else:
                await self._block(
                    proposal,
                    str(signed.get("reason") or "signing_failed"),
                    chain_id,
                )
            return False
        raw = bytes.fromhex(str(signed["signature"]))
        assembled = "0x" + signed_eip1559(unsigned, raw).hex()
        try:
            broadcast = await adapter.broadcast(assembled)
        except Exception as exc:  # noqa: BLE001
            if order is not None and consume_order:
                order.status = "pending"
                order.failure_reason = "broadcast_status_uncertain"
            await self.store.record_attempt(
                idempotency_key=f"mle.broadcast:{proposal.id}:{step}",
                stage="broadcast",
                status="failed",
                result_label=RESULT_LIVE,
                reason="broadcast_status_uncertain",
                order_id=order.id if order is not None else None,
                proposal_id=proposal.id,
                chain_id=chain_id,
                broadcast=False,
                detail={"error": str(exc)[:200], "step": step},
            )
            return False
        await self.store.record_attempt(
            idempotency_key=f"mle.broadcast:{proposal.id}:{step}",
            stage="broadcast",
            status="succeeded" if broadcast.get("ok") else "failed",
            result_label=RESULT_LIVE,
            reason=None if broadcast.get("ok") else str(broadcast.get("reason")),
            order_id=order.id if order is not None else None,
            proposal_id=proposal.id,
            chain_id=chain_id,
            broadcast=bool(broadcast.get("ok")),
            detail={"tx_hash": broadcast.get("tx_hash"), "step": step},
        )
        if not broadcast.get("ok"):
            from mtip.rme.reservations import release_reservation

            await release_reservation(
                self.session, proposal_id=proposal.id, reason="broadcast_failed"
            )
            if order is not None and consume_order:
                order.status = "failed"
                order.failure_reason = str(broadcast.get("reason") or "broadcast_failed")
            else:
                await self._block(
                    proposal,
                    str(broadcast.get("reason") or "broadcast_failed"),
                    chain_id,
                )
            return False
        tx_hash = str(broadcast["tx_hash"])
        await self.rme.record_broadcast_hash(proposal_id=proposal.id, tx_hash=tx_hash)
        await self.store.mark_nonce_submitted(
            proposal_key=f"mle.nonce:{proposal.id}:{step}",
            tx_hash=tx_hash,
        )
        if order is not None and consume_order:
            order.status = "submitted"
            order.tx_hash = tx_hash
            order.submitted_at = utcnow()
            order.priority_fee_native = Decimal(int(max_priority)) / Decimal(10**18)
            await self.store.upsert_receipt(
                order=order,
                tx_hash=tx_hash,
                status="pending",
                slot_or_block=None,
                fee_native=order.priority_fee_native,
                raw={"broadcast": True, "step": step},
            )
        elif step != "swap":
            confirmed = await self._wait_for_evm_confirmation(adapter, tx_hash)
            if not confirmed:
                await self._block(proposal, f"evm_{step}_confirmation_pending", chain_id)
                return False
        return True

    async def _wait_for_evm_confirmation(self, adapter: EvmExecutionAdapter, tx_hash: str) -> bool:
        import asyncio

        started = time.perf_counter()
        try:
            for _ in range(8):
                status = await adapter.confirm(tx_hash)
                if status.get("status") == "confirmed":
                    return True
                if status.get("status") == "failed":
                    return False
                await asyncio.sleep(1.5)
            return False
        finally:
            EXECUTION_LATENCY.labels(stage="confirmation", chain=adapter.slug).observe(
                time.perf_counter() - started
            )

    async def _live_exit_authorized(self, token_id: uuid.UUID) -> bool:
        from sqlalchemy import select

        from mtip.db.models.trading import TradeProposal

        proposal = await self.session.scalar(
            select(TradeProposal).where(
                TradeProposal.token_id == token_id,
                TradeProposal.side == "sell",
                TradeProposal.mode == "live",
                TradeProposal.status == "approved",
            )
        )
        if proposal is None:
            return False
        authorization = await self.store.authorization_for(proposal.id)
        return authorization is not None and authorization.status == "issued"

    async def _observe_chain_balances(self, signer: dict[str, Any]) -> list[dict[str, Any]]:
        observed: list[dict[str, Any]] = []
        solana_hex = signer.get("solana_public_key")
        if isinstance(solana_hex, str) and solana_hex:
            adapter = self.adapters.get("solana")
            chain = await self.store.chain_by_slug("solana")
            if isinstance(adapter, SolanaExecutionAdapter) and chain is not None:
                address = b58encode(bytes.fromhex(solana_hex))
                balance = await adapter.native_balance(address)
                if balance is not None:
                    amount = Decimal(int(balance["lamports"])) / Decimal(1_000_000_000)
                    await self.store.record_chain_balance(
                        chain_id=chain.id, asset_symbol="SOL", balance=amount
                    )
                    observed.append(
                        {
                            "chain": "solana",
                            "asset_symbol": "SOL",
                            "balance": str(amount),
                            "source": "chain",
                        }
                    )
        evm_hex = signer.get("evm_public_key")
        if isinstance(evm_hex, str) and evm_hex:
            owner = _evm_address(evm_hex)
            for slug in EVM_CHAINS:
                adapter = self.adapters.get(slug)
                chain = await self.store.chain_by_slug(slug)
                if not isinstance(adapter, EvmExecutionAdapter) or chain is None:
                    continue
                try:
                    balance = await adapter.native_balance(owner)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("mle_chain_balance_unavailable", chain=slug, error=str(exc))
                    continue
                if balance is None:
                    continue
                amount = Decimal(str(balance["wei"])) / Decimal(10**18)
                symbol = "ETH" if slug != "bnb" else "BNB"
                if slug == "polygon":
                    symbol = "POL"
                elif slug == "avalanche":
                    symbol = "AVAX"
                await self.store.record_chain_balance(
                    chain_id=chain.id, asset_symbol=symbol, balance=amount
                )
                observed.append(
                    {
                        "chain": slug,
                        "asset_symbol": symbol,
                        "balance": str(amount),
                        "source": "chain",
                    }
                )
        return observed

    async def _confirm_submitted(self, correlation_id: uuid.UUID) -> int:
        confirmed = 0
        for order in await self.store.submitted_orders():
            if not order.tx_hash:
                continue
            chain = await self.store.load_chain(order.chain_id)
            if chain is None:
                continue
            adapter = self.adapters.get(chain.slug)
            if adapter is None or not hasattr(adapter, "confirm"):
                continue
            confirm_started = time.perf_counter()
            try:
                status = await adapter.confirm(order.tx_hash)
            except Exception as exc:  # noqa: BLE001
                await self.store.record_attempt(
                    idempotency_key=f"mle.confirm.error:{order.id}:{utcnow().strftime('%Y%m%d%H%M')}",
                    stage="recover",
                    status="failed",
                    result_label=RESULT_LIVE,
                    reason=str(exc),
                    order_id=order.id,
                    chain_id=order.chain_id,
                )
                continue
            finally:
                EXECUTION_LATENCY.labels(stage="confirmation", chain=chain.slug).observe(
                    time.perf_counter() - confirm_started
                )
            receipt_status = str(status.get("status") or "pending")
            await self.store.upsert_receipt(
                order=order,
                tx_hash=order.tx_hash,
                status=(
                    receipt_status
                    if receipt_status in {"pending", "confirmed", "failed"}
                    else "pending"
                ),
                slot_or_block=status.get("slot") or status.get("block"),
                fee_native=order.priority_fee_native,
                raw=status if isinstance(status, dict) else None,
            )
            if receipt_status == "confirmed":
                route = order.route if isinstance(order.route, dict) else {}
                token_qty = route.get("filled_token_qty")
                if token_qty is None:
                    order.failure_reason = "verified_fill_quantity_unavailable"
                    continue
                order.status = "filled"
                order.filled_qty = Decimal(str(token_qty))
                order.confirmed_at = utcnow()
                await self.store.apply_confirmed_fill(order)
                if order.proposal_id is not None:
                    proposal = await self.session.get(TradeProposal, order.proposal_id)
                    if proposal is not None and proposal.status == "approved":
                        proposal.status = "executed"
                    from mtip.rme.reservations import release_reservation

                    await release_reservation(
                        self.session,
                        proposal_id=order.proposal_id,
                        reason="converted_to_position",
                        status="converted",
                    )
                confirmed += 1
                await self.publisher.publish(
                    "mle.order.confirmed",
                    {
                        "order_id": str(order.id),
                        "tx_hash": order.tx_hash,
                        "result_label": RESULT_LIVE,
                    },
                    idempotency_key=f"mle.order.confirmed:{order.id}",
                    correlation_id=correlation_id,
                )
            elif receipt_status == "failed":
                order.status = "failed"
                order.failure_reason = "on_chain_transaction_failed"
                if order.proposal_id is not None:
                    proposal = await self.session.get(TradeProposal, order.proposal_id)
                    if proposal is not None and proposal.status == "approved":
                        proposal.status = "rejected"
                    from mtip.rme.reservations import release_reservation

                    await release_reservation(
                        self.session,
                        proposal_id=order.proposal_id,
                        reason="execution_failed",
                    )
                await self.store.record_attempt(
                    idempotency_key=f"mle.recover:{order.id}",
                    stage="recover",
                    status="failed",
                    result_label=RESULT_LIVE,
                    reason="failed_transaction_recorded_without_resubmit",
                    order_id=order.id,
                    chain_id=order.chain_id,
                )
        return confirmed

    async def _manage_exits(
        self,
        gate: LiveGate,
        correlation_id: uuid.UUID,
        *,
        mode: str,
        signer_ready: bool,
    ) -> int:
        attempts = 0
        emergency_exit_allowed = (
            mode == "emergency_suspension"
            and self.settings.live_trading_enabled
            and self.settings.signer_enabled
            and signer_ready
        )
        for position in await self.store.open_positions():
            stop = await self.store.latest_stop(position.id)
            trailing = await self.store.latest_trailing(position.id)
            triggered = (stop is not None and stop.status == "triggered") or (
                trailing is not None and trailing.event_type == "triggered"
            )
            if not triggered and position.status != "closing":
                continue
            label = RESULT_LIVE if position.mode == "live" else RESULT_PAPER
            authorized = False
            if (gate.allowed or emergency_exit_allowed) and position.mode == "live":
                authorized = await self._live_exit_authorized(position.token_id)
            reason = (
                "stop_exit_authorized_for_execution"
                if authorized
                else (
                    "stop_exit_waiting_for_rme_authorization"
                    if gate.allowed and position.mode == "live"
                    else "stop_exit_blocked_until_live_execution_is_authorized"
                )
            )
            await self.store.record_attempt(
                idempotency_key=f"mle.exit:{position.id}:{stop.id if stop else 'trail'}",
                stage="gate",
                status="blocked" if not authorized else "skipped",
                result_label=label if position.mode == "paper" else RESULT_BLOCKED,
                reason=reason,
                chain_id=None,
                detail={"position_id": str(position.id), "mode": position.mode},
            )
            attempts += 1
            await self.publisher.publish(
                "mle.position.exit_evaluated",
                {
                    "position_id": str(position.id),
                    "mode": position.mode,
                    "broadcast": False,
                    "reason": reason,
                },
                idempotency_key=f"mle.position.exit_evaluated:{position.id}",
                correlation_id=correlation_id,
            )
        return attempts

    async def _block(self, proposal: Any, reason: str, chain_id: uuid.UUID | None) -> None:
        await self.store.record_attempt(
            idempotency_key=f"mle.block:{proposal.id}:{reason[:40]}",
            stage="gate",
            status="blocked",
            result_label=RESULT_BLOCKED,
            reason=reason,
            proposal_id=proposal.id,
            chain_id=chain_id,
        )

    async def _signer_status(self) -> dict[str, Any]:
        if not self.settings.signer_enabled:
            return {"ready": False, "status": "disabled"}
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(
                    f"{self.settings.signer_url.rstrip('/')}/status",
                    headers={
                        "X-MTIP-Signer-Token": (
                            self.settings.signer_internal_token.get_secret_value()
                        )
                    },
                )
            if response.status_code != 200:
                return {"ready": False, "status": "not_ready"}
            payload = response.json()
            return payload if isinstance(payload, dict) else {"ready": False}
        except httpx.HTTPError:
            return {"ready": False, "status": "unreachable"}

    async def _sign(
        self,
        *,
        chain_slug: str,
        key_id: str,
        unsigned_payload: str,
        authorization_token: str,
        idempotency_key: str,
        nonce: str,
        simulation_payload: str | None = None,
        purpose: str = "trading",
    ) -> dict[str, Any]:
        from mtip.signer.canonical import payload_sha256

        payload_hash = payload_sha256(chain_slug, unsigned_payload)
        authorization = await self.rme.load_authorization(authorization_token)
        if authorization is not None:
            from mtip.signer.intent import classify_payload_step

            await self.rme.bind_authorization_payload(
                authorization,
                payload_hash,
                step=classify_payload_step(chain_slug, unsigned_payload),
            )
            await self.session.commit()
        del simulation_payload
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(
                    f"{self.settings.signer_url.rstrip('/')}/sign",
                    headers={
                        "X-MTIP-Signer-Token": (
                            self.settings.signer_internal_token.get_secret_value()
                        )
                    },
                    json={
                        "chain_slug": chain_slug,
                        "key_id": key_id,
                        "payload_hash": payload_hash,
                        "unsigned_payload": unsigned_payload,
                        "authorization_token": authorization_token,
                        "idempotency_key": idempotency_key,
                        "nonce": nonce,
                        "purpose": purpose,
                        "withdrawal": False,
                        "treasury": False,
                        "proposal_id": str(authorization.proposal_id) if authorization else None,
                    },
                )
            if response.status_code != 200:
                return {
                    "status": "failed",
                    "reason": f"signer_http_{response.status_code}",
                }
            body = response.json()
            if isinstance(body, dict):
                return body
            return {"status": "failed", "reason": "invalid_signer_response"}
        except (httpx.HTTPError, ValueError) as exc:
            return {"status": "failed", "reason": str(exc)}

    async def _lamports_from_usd(self, size_usd: object) -> int | None:
        if size_usd is None:
            return None
        try:
            usd = Decimal(str(size_usd))
        except (InvalidOperation, ValueError):
            return None
        if usd <= 0:
            return None
        try:
            prices = await JupiterClient(self.settings, self.http).prices(
                ["So11111111111111111111111111111111111111112"]
            )
        except Exception:  # noqa: BLE001
            return None
        price = _sol_price(prices)
        if price is None or price <= 0:
            return None
        lamports = int((usd / price) * Decimal(1_000_000_000))
        return lamports if lamports > 0 else None

    async def _integrity(self) -> dict[str, Any]:
        state = await IntegrityStore(self.redis).load()
        if state is None:
            return {"market_data_reliable": False, "reasons": ["integrity status is unavailable"]}
        return state.as_dict()

    async def _capped_sell_raw(self, proposal: Any, token: Any, observed: int) -> int | None:
        position = await self.store.open_live_position(token_id=proposal.token_id)
        if position is None or Decimal(position.quantity) <= 0:
            return None
        quantity = Decimal(position.quantity)
        decimals = getattr(token, "decimals", None) if token is not None else None
        if isinstance(decimals, int) and decimals >= 0:
            tracked = int(quantity * (Decimal(10) ** decimals))
        else:
            tracked = int(quantity)
        if tracked <= 0:
            return None
        return min(observed, tracked)


def _sol_price(payload: dict[str, Any]) -> Decimal | None:
    mint = "So11111111111111111111111111111111111111112"
    row = payload.get(mint)
    if row is None and isinstance(payload.get("data"), dict):
        row = payload["data"].get(mint)
    if not isinstance(row, dict):
        return None
    raw = row.get("usdPrice", row.get("price"))
    if raw is None:
        return None
    try:
        price = Decimal(str(raw))
    except (InvalidOperation, ValueError):
        return None
    return price if price > 0 else None


def _impact_bps(value: object) -> int | None:
    if value is None:
        return None
    try:
        pct = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return int((pct * Decimal(100)).to_integral_value())


def _token_qty(token: Any, raw_amount: object) -> str | None:
    if raw_amount is None:
        return None
    try:
        raw = Decimal(str(raw_amount))
    except (InvalidOperation, ValueError):
        return None
    if raw <= 0:
        return None
    decimals = getattr(token, "decimals", None) if token is not None else None
    if isinstance(decimals, int) and decimals >= 0:
        return str(raw / (Decimal(10) ** decimals))
    return str(raw)


def _evm_address(public_key_hex: str) -> str:
    raw = bytes.fromhex(public_key_hex[2:] if public_key_hex.startswith("0x") else public_key_hex)
    if raw.startswith(b"\x04"):
        raw = raw[1:]
    return "0x" + keccak256(raw)[-20:].hex()


def json_call(to: str, data: str, sender: str, value: int) -> str:
    import json

    return json.dumps({"to": to, "data": data, "from": sender, "value": hex(value)})


def _json(value: object) -> str:
    import meteorjson

    return meteorjson.dumps(value).decode("utf-8")
