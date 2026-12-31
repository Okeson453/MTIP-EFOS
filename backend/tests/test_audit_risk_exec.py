"""Deterministic risk reservation, live PnL, drawdown, and nonce helpers."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest

from mtip.core.time import utcnow
from mtip.mle.nonce import next_nonce, release_unsubmitted
from mtip.rme.exposure import _order_fees_usd, _order_fill_price, _realized_from_paper_trades
from mtip.tae.metrics import match_fifo


def test_nonce_reservation_never_reuses_or_skips_backwards() -> None:
    assert next_nonce(stored_next=None, observed_pending=7) == 7
    assert next_nonce(stored_next=9, observed_pending=7) == 9
    assert next_nonce(stored_next=4, observed_pending=7) == 7
    assert release_unsubmitted(reserved=7, next_nonce=8, submitted=False) == 7
    assert release_unsubmitted(reserved=7, next_nonce=8, submitted=True) == 8
    assert release_unsubmitted(reserved=7, next_nonce=10, submitted=False) == 10


def test_live_fill_price_and_fees_fail_closed_when_missing() -> None:
    incomplete = SimpleNamespace(route={}, filled_qty=Decimal("2"))
    assert _order_fill_price(incomplete) is None
    assert _order_fees_usd(incomplete, None) is None
    priced = SimpleNamespace(
        route={"fill_price_usd": "1.25", "fees_usd": "0.02"},
        filled_qty=Decimal("2"),
    )
    assert _order_fill_price(priced) == Decimal("1.25")
    assert _order_fees_usd(priced, None) == Decimal("0.02")
    derived = SimpleNamespace(route={"size_usd": "10"}, filled_qty=Decimal("4"))
    assert _order_fill_price(derived) is None


def test_paper_realized_pnl_ignores_open_lots_and_requires_fees() -> None:
    token = uuid4()
    start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    buy = SimpleNamespace(
        id=uuid4(),
        token_id=token,
        side="buy",
        quantity=Decimal("2"),
        simulated_fill_price_usd=Decimal("10"),
        fees_usd=Decimal("0.1"),
        executed_at=start + timedelta(hours=1),
        strategy_id=None,
    )
    sell = SimpleNamespace(
        id=uuid4(),
        token_id=token,
        side="sell",
        quantity=Decimal("2"),
        simulated_fill_price_usd=Decimal("12"),
        fees_usd=Decimal("0.1"),
        executed_at=start + timedelta(hours=2),
        strategy_id=None,
    )
    realized = _realized_from_paper_trades([buy, sell])  # type: ignore[arg-type]
    assert realized == Decimal("3.8")
    missing_fee = SimpleNamespace(
        id=uuid4(),
        token_id=token,
        side="buy",
        quantity=Decimal("1"),
        simulated_fill_price_usd=Decimal("10"),
        fees_usd=None,
        executed_at=start,
        strategy_id=None,
    )
    assert _realized_from_paper_trades([missing_fee]) is None  # type: ignore[arg-type]


def test_fifo_live_lots_use_utc_day_boundary() -> None:
    token = uuid4()
    yesterday = utcnow().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=2)
    today = utcnow().replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(hours=1)
    fills = [
        {
            "id": uuid4(),
            "token_id": token,
            "side": "buy",
            "quantity": Decimal("1"),
            "price_usd": Decimal("10"),
            "fees_usd": Decimal("0"),
            "executed_at": yesterday,
        },
        {
            "id": uuid4(),
            "token_id": token,
            "side": "sell",
            "quantity": Decimal("1"),
            "price_usd": Decimal("8"),
            "fees_usd": Decimal("0"),
            "executed_at": today,
        },
    ]
    lots, skipped = match_fifo(fills)
    assert skipped == 0
    start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    closed_today = [lot for lot in lots if lot.closed_at >= start]
    assert len(closed_today) == 1
    assert closed_today[0].pnl_usd == Decimal("-2")


class _LiveStore:
    def __init__(self, orders: list[object], receipts: dict[object, object], stale: bool) -> None:
        self._orders = orders
        self._receipts = receipts
        self._stale = stale

    async def live_filled_orders(self) -> list[object]:
        return self._orders

    async def receipt_for_order(self, order_id: object) -> object | None:
        return self._receipts.get(order_id)

    async def live_reconciliation_stale(self) -> bool:
        return self._stale


@pytest.mark.asyncio
async def test_live_realized_pnl_skips_reverted_and_fails_closed() -> None:
    from types import SimpleNamespace

    from mtip.rme.exposure import _realized_live_today

    stale, stale_source = await _realized_live_today(_LiveStore([], {}, True))  # type: ignore[arg-type]
    assert stale is None
    assert stale_source == "realized_pnl_unavailable"

    order_id = uuid4()
    reverted = SimpleNamespace(
        id=order_id,
        status="filled",
        filled_qty=Decimal("1"),
        confirmed_at=utcnow(),
        submitted_at=utcnow(),
        route={"fill_price_usd": "2", "fees_usd": "0.1", "size_usd": "2"},
        side="buy",
        token_id=uuid4(),
    )
    receipt = SimpleNamespace(confirmation_status="dropped", raw={})
    realized, source = await _realized_live_today(
        _LiveStore([reverted], {order_id: receipt}, False)  # type: ignore[arg-type]
    )
    assert realized == Decimal("0")
    assert source == "realized_live_fills"

    partial = SimpleNamespace(
        id=uuid4(),
        status="partial",
        filled_qty=Decimal("0"),
        confirmed_at=utcnow(),
        submitted_at=utcnow(),
        route={"fill_price_usd": "2", "fees_usd": "0.1"},
        side="buy",
        token_id=uuid4(),
    )
    missing, missing_source = await _realized_live_today(
        _LiveStore([partial], {}, False)  # type: ignore[arg-type]
    )
    assert missing is None
    assert missing_source == "realized_pnl_unavailable"


def test_drawdown_from_high_water_mark() -> None:
    peak = Decimal("120")
    equity = Decimal("90")
    drawdown = ((peak - equity) / peak).quantize(Decimal("0.00000001"))
    assert drawdown == Decimal("0.25000000")


@pytest.mark.integration
@pytest.mark.asyncio
async def test_reservations_nonces_and_equity_are_concurrency_safe() -> None:
    import asyncio
    import os

    from sqlalchemy import func, select, text
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    from mtip.cache.redis import close_redis, get_redis, init_redis
    from mtip.config import get_settings, reset_settings_cache
    from mtip.core.time import utcnow
    from mtip.db.models.chains import Chain
    from mtip.db.models.market import Token
    from mtip.db.models.mcie import TokenIntelligenceReport
    from mtip.db.models.risk import RiskConfig, RiskReservation
    from mtip.db.models.trading import Position, TradeProposal
    from mtip.events.bus import InMemoryEventBus
    from mtip.ingestion.publisher import IngestionPublisher
    from mtip.mle.persist import MleStore
    from mtip.providers.integrity import IntegrityState, IntegrityStore
    from mtip.rme.engine import RmeEngine
    from mtip.rme.exposure import _drawdown, _realized_live_today
    from mtip.rme.persist import RmeStore
    from mtip.rme.reservations import active_reservations, release_reservation

    reset_settings_cache()
    settings = get_settings()
    if os.getenv("MTIP_SKIP_INTEGRATION") == "1":
        pytest.skip("integration disabled")
    engine = create_async_engine(settings.database_url)
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception:
        await engine.dispose()
        pytest.skip("database is not available")
    await init_redis(settings)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    bus = InMemoryEventBus()
    await bus.start()
    publisher = IngestionPublisher(bus, get_redis(), producer="audit")

    async with factory() as session:
        store = RmeStore(session)
        realized, source = await _realized_live_today(store)
        assert source in {"empty_live_ledger", "realized_live_fills", "realized_pnl_unavailable"}
        if realized is None:
            assert source == "realized_pnl_unavailable"
        drawdown, drawdown_source = await _drawdown(
            store,
            capital=Decimal("10000"),
            positions=[],
            mode="paper",
            exposure=Decimal("0"),
        )
        assert drawdown_source == "equity_high_water_mark"
        assert drawdown is not None
        await session.commit()

        chain = await session.scalar(select(Chain).where(Chain.slug == "ethereum"))
        if chain is None:
            chain = await session.scalar(select(Chain).where(Chain.slug == "solana"))
        assert chain is not None
        mle = MleStore(session)
        address = f"0xaudit{uuid4().hex[:32]}"
        first = await mle.reserve_nonce(
            chain_id=chain.id,
            address=address,
            observed_pending=3,
            proposal_key=f"nonce-{uuid4().hex}",
        )
        second = await mle.reserve_nonce(
            chain_id=chain.id,
            address=address,
            observed_pending=3,
            proposal_key=f"nonce-{uuid4().hex}",
        )
        assert {first, second} == {3, 4}
        replay_key = f"nonce-replay-{uuid4().hex}"
        reserved = await mle.reserve_nonce(
            chain_id=chain.id,
            address=address,
            observed_pending=3,
            proposal_key=replay_key,
        )
        again = await mle.reserve_nonce(
            chain_id=chain.id,
            address=address,
            observed_pending=3,
            proposal_key=replay_key,
        )
        assert reserved == again
        await mle.release_nonce(
            chain_id=chain.id, address=address, reserved=reserved, proposal_key=replay_key
        )
        reused = await mle.reserve_nonce(
            chain_id=chain.id,
            address=address,
            observed_pending=3,
            proposal_key=replay_key,
        )
        assert reused == reserved
        await session.commit()

        async def _reserve(proposal_key: str) -> int:
            async with factory() as worker:
                nonce = await MleStore(worker).reserve_nonce(
                    chain_id=chain.id,
                    address=address,
                    observed_pending=3,
                    proposal_key=proposal_key,
                )
                await worker.commit()
                return nonce

        raced = await asyncio.gather(*[_reserve(f"nonce-race-{uuid4().hex}") for _ in range(8)])
        assert len(set(raced)) == 8

        solana = await session.scalar(select(Chain).where(Chain.slug == "solana"))
        assert solana is not None
        token = Token(chain_id=solana.id, address=f"RiskMint{uuid4().hex[:24]}", symbol="RSK")
        session.add(token)
        await session.flush()
        session.add(
            TokenIntelligenceReport(
                token_id=token.id,
                chain_id=solana.id,
                assessed_at=utcnow(),
                verdict="pass",
                liquidity_usd=Decimal("250000"),
            )
        )
        config = await session.scalar(select(RiskConfig).where(RiskConfig.profile == "default"))
        assert config is not None
        previous_slots = config.max_concurrent_positions
        previous_capital = config.paper_capital_usd
        open_count = int(
            await session.scalar(
                select(func.count())
                .select_from(Position)
                .where(
                    Position.status.in_(("open", "closing")),
                    Position.mode == "paper",
                )
            )
            or 0
        )
        reserved_count = len(await active_reservations(session, mode="paper"))
        if open_count > 0:
            pytest.skip("open paper positions make correlation unverified for a new entry")
        config.max_concurrent_positions = open_count + reserved_count + 1
        if config.paper_capital_usd is None:
            config.paper_capital_usd = Decimal("10000")
        proposals = []
        for _ in range(2):
            proposal = TradeProposal(
                correlation_id=uuid4(),
                token_id=token.id,
                side="buy",
                size_usd=Decimal("50"),
                status="pending_risk",
                mode="paper",
            )
            session.add(proposal)
            proposals.append(proposal)
        await session.commit()
        await IntegrityStore(get_redis()).save(
            IntegrityState(market_data_reliable=True, new_trades_eligible=True)
        )

        async def _assess(proposal_id: object) -> dict[str, object]:
            async with factory() as db:
                row = await db.get(TradeProposal, proposal_id)
                assert row is not None
                result = await RmeEngine(settings, db, publisher, get_redis()).assess_proposal(row)
                await db.commit()
                return result

        try:
            outcomes = await asyncio.gather(_assess(proposals[0].id), _assess(proposals[1].id))
            decisions = sorted(str(item["decision"]) for item in outcomes)
            active = [
                row
                for row in await active_reservations(session, mode="paper")
                if row.proposal_id in {proposals[0].id, proposals[1].id}
            ]
            assert decisions.count("approve") == 1
            assert len(active) == 1
            for proposal in proposals:
                await release_reservation(session, proposal_id=proposal.id, reason="test_cleanup")
            leftover = await session.scalar(
                select(RiskReservation).where(RiskReservation.proposal_id == proposals[0].id)
            )
            assert leftover is None or leftover.status != "active"
        finally:
            from sqlalchemy import delete

            from mtip.db.models.mcie import TokenIntelligenceReport as Report
            from mtip.db.models.risk import RiskAssessment

            restored = await session.scalar(
                select(RiskConfig).where(RiskConfig.profile == "default")
            )
            assert restored is not None
            restored.max_concurrent_positions = previous_slots
            restored.paper_capital_usd = previous_capital
            await session.execute(
                delete(RiskReservation).where(RiskReservation.token_id == token.id)
            )
            await session.execute(delete(RiskAssessment).where(RiskAssessment.token_id == token.id))
            await session.execute(delete(Report).where(Report.token_id == token.id))
            await session.execute(delete(TradeProposal).where(TradeProposal.token_id == token.id))
            await session.execute(delete(Token).where(Token.id == token.id))
            await session.commit()

    await close_redis()
    await engine.dispose()
