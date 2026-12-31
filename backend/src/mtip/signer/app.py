"""Isolated signer HTTP process. Private keys never leave this service."""

from __future__ import annotations

import hmac
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from mtip.config import get_settings
from mtip.core.errors import SigningIsolationError
from mtip.db.session import dispose_engine, get_session_factory, init_engine
from mtip.signer.engine import SignerEngine


class SignRequest(BaseModel):
    chain_slug: str = Field(min_length=2, max_length=32)
    key_id: str = Field(min_length=1, max_length=64)
    payload_hash: str = Field(min_length=8, max_length=128)
    unsigned_payload: str | None = None
    authorization_token: str = Field(min_length=8, max_length=128)
    idempotency_key: str = Field(min_length=8, max_length=128)
    nonce: str = Field(min_length=8, max_length=128)
    purpose: str = "trading"
    withdrawal: bool = False
    treasury: bool = False
    simulation_payload: str | None = None
    proposal_id: str | None = None


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    if settings.environment == "production":
        from mtip.config import _reject_weak_signer_token

        _reject_weak_signer_token(settings.signer_internal_token)
    init_engine(settings)
    try:
        yield
    finally:
        await dispose_engine()


app = FastAPI(
    title="MTIP Isolated Signer",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


def _require_internal_token(token: str | None) -> None:
    settings = get_settings()
    expected = settings.signer_internal_token.get_secret_value()
    if (
        not token
        or len(token) != len(expected)
        or not hmac.compare_digest(token.encode(), expected.encode())
    ):
        raise HTTPException(status_code=401, detail="signer internal token required")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "mtip-signer"}


@app.get("/status")
async def status(x_mtip_signer_token: str | None = Header(default=None)) -> dict[str, Any]:
    _require_internal_token(x_mtip_signer_token)
    settings = get_settings()
    factory = get_session_factory()
    async with factory() as session:
        engine = SignerEngine(settings, session)
        return engine.readiness()


@app.post("/sign")
async def sign(
    body: SignRequest,
    x_mtip_signer_token: str | None = Header(default=None),
) -> dict[str, Any]:
    _require_internal_token(x_mtip_signer_token)
    settings = get_settings()
    factory = get_session_factory()
    async with factory() as session:
        engine = SignerEngine(settings, session)
        try:
            return await engine.sign(body.model_dump())
        except SigningIsolationError as exc:
            raise HTTPException(status_code=403, detail=exc.message) from exc
