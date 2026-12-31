"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from mtip import __version__
from mtip.api.middleware import (
    AuthenticationMiddleware,
    CorrelationIdMiddleware,
    MetricsMiddleware,
    RateLimitMiddleware,
)
from mtip.api.routes import (
    aal,
    auth,
    capital,
    chains,
    copytrade,
    dashboard,
    deployment,
    health,
    hre,
    htis,
    ingestion,
    intel,
    ledger,
    mae,
    market,
    mcie,
    mle,
    momentum,
    mse,
    multichain,
    predict,
    profit,
    pumpfun,
    rme,
    security,
    system,
    tae,
    tournament,
    wie,
)
from mtip.cache.redis import close_redis, init_redis
from mtip.config import get_settings
from mtip.db.bootstrap import bootstrap_identity
from mtip.db.session import dispose_engine, get_session_factory, init_engine
from mtip.events.runtime import close_event_bus, init_event_bus
from mtip.logging import configure_logging, get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings)
    init_engine(settings)
    await init_redis(settings)
    try:
        await init_event_bus(settings)
    except Exception as exc:  # noqa: BLE001
        logger.error("event_bus_start_failed", error=str(exc))
        raise
    factory = get_session_factory()
    async with factory() as session:
        await bootstrap_identity(session, settings)
    logger.info("mtip_started", environment=settings.environment, version=__version__)
    try:
        yield
    finally:
        await close_event_bus()
        await close_redis()
        await dispose_engine()
        logger.info("mtip_stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="MTIP API",
        version=__version__,
        description="Meme Trader Intelligence Platform — Phase 15 live deployment API",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(AuthenticationMiddleware)
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(MetricsMiddleware)
    app.add_middleware(CorrelationIdMiddleware)

    app.include_router(health.router)
    app.include_router(system.router)
    app.include_router(chains.router)
    app.include_router(copytrade.router)
    app.include_router(ledger.router)
    app.include_router(ingestion.router)
    app.include_router(intel.router)
    app.include_router(market.router)
    app.include_router(mcie.router)
    app.include_router(htis.router)
    app.include_router(wie.router)
    app.include_router(mse.router)
    app.include_router(pumpfun.router)
    app.include_router(profit.router)
    app.include_router(momentum.router)
    app.include_router(predict.router)
    app.include_router(tournament.router)
    app.include_router(multichain.router)
    app.include_router(capital.router)
    app.include_router(mae.router)
    app.include_router(rme.router)
    app.include_router(hre.router)
    app.include_router(mle.router)
    app.include_router(tae.router)
    app.include_router(aal.router)
    app.include_router(dashboard.router)
    app.include_router(deployment.router)
    app.include_router(security.router)
    app.include_router(auth.router)
    return app


app = create_app()
