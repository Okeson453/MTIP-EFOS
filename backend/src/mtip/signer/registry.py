"""Register public signer key references. Private material never leaves the signer."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.chains.factory import EVM_CHAINS
from mtip.db.models.chains import Chain
from mtip.db.models.infra import SigningKeyRef
from mtip.mle.solana_tx import b58encode
from mtip.signer.keccak import keccak256
from mtip.signer.keystore import EnvKeyStore
from mtip.signer.primitives import evm_public_key, solana_public_key


async def register_loaded_signing_keys(session: AsyncSession, keystore: EnvKeyStore) -> int:
    """Upsert public trading-key metadata for loaded signer keys."""
    readiness = keystore.readiness()
    written = 0
    if readiness.solana_configured:
        address = b58encode(solana_public_key(keystore.load_solana()))
        written += await _upsert_key(
            session, slug="solana", key_id="solana-trading", public_address=address
        )
    if readiness.evm_configured:
        public_key = evm_public_key(keystore.load_evm())
        raw = public_key[1:] if public_key.startswith(b"\x04") else public_key
        address = "0x" + keccak256(raw)[-20:].hex()
        for slug in EVM_CHAINS:
            written += await _upsert_key(
                session,
                slug=slug,
                key_id=f"{slug}-trading",
                public_address=address,
            )
    if written:
        await session.commit()
    return written


async def _upsert_key(
    session: AsyncSession,
    *,
    slug: str,
    key_id: str,
    public_address: str,
) -> int:
    chain = await session.scalar(select(Chain).where(Chain.slug == slug))
    if chain is None:
        return 0
    row = await session.scalar(select(SigningKeyRef).where(SigningKeyRef.key_id == key_id))
    if row is None:
        row = await session.scalar(
            select(SigningKeyRef).where(
                SigningKeyRef.chain_id == chain.id,
                func.lower(SigningKeyRef.public_address) == public_address.lower(),
            )
        )
    if row is None:
        session.add(
            SigningKeyRef(
                chain_id=chain.id,
                key_id=key_id,
                public_address=public_address,
                purpose="trading",
                status="active",
            )
        )
        return 1
    changed = False
    if row.key_id != key_id:
        row.key_id = key_id
        changed = True
    if row.public_address.lower() != public_address.lower():
        row.public_address = public_address
        changed = True
    if row.purpose != "trading":
        row.purpose = "trading"
        changed = True
    if row.status != "active":
        row.status = "active"
        changed = True
    if row.chain_id != chain.id:
        row.chain_id = chain.id
        changed = True
    return 1 if changed else 0
