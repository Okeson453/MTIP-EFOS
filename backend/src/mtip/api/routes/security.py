"""MFA, encrypted vault, secrets rotation, and treasury policy status."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.api.deps import Principal, db_session, require_principal
from mtip.cache.redis import get_redis
from mtip.config import get_settings
from mtip.core.time import utcnow
from mtip.db.models.deployment import EncryptedSecret, SecretRotationEvent
from mtip.deployment.store import DeploymentStore
from mtip.security.audit import record_audit_event
from mtip.security.crypto import decrypt_secret, encrypt_secret
from mtip.security.mfa import confirm_mfa, enroll_mfa, mfa_status
from mtip.security.rbac import Permission, RoleName

router = APIRouter(prefix="/api/v1/security", tags=["security"])


class MfaCodeRequest(BaseModel):
    code: str = Field(min_length=6, max_length=8)


class VaultWriteRequest(BaseModel):
    name: str = Field(min_length=2, max_length=64)
    value: str = Field(min_length=1, max_length=2048)
    mfa_code: str = Field(min_length=6, max_length=8)


class RotateRequest(BaseModel):
    mfa_code: str = Field(min_length=6, max_length=8)
    names: list[str] | None = None


def _require_owner(principal: Principal) -> None:
    if RoleName.OWNER.value not in principal.roles:
        raise HTTPException(status_code=403, detail="owner role required")


@router.get("/status")
async def security_status(
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.SYSTEM_READ)
    store = DeploymentStore(session)
    state = await store.ensure_defaults()
    vault = await store.vault_records()
    rotations = await store.rotation_events()
    await session.commit()
    return {
        "phase": 15,
        "mfa": await mfa_status(session, principal.user),
        "vault": {
            "records": len(vault),
            "names": [row.name for row in vault],
            "values_exposed": False,
        },
        "treasury": {
            "withdrawals_allowed": False,
            "treasury_signing_allowed": False,
            "treasury_separation_enforced": state.treasury_separation_enforced,
            "agents_can_withdraw": False,
            "agents_can_read_private_keys": False,
        },
        "replay_protection": True,
        "duplicate_execution_guards": True,
        "idempotent_transaction_processing": True,
        "rotations": [
            {
                "secret_name": row.secret_name,
                "key_version": row.key_version,
                "rotated_by": row.rotated_by,
                "status": row.status,
                "created_at": row.created_at.isoformat(),
            }
            for row in rotations
        ],
        "note": (
            "MFA secrets and vault values stay encrypted. Private keys remain in the "
            "isolated signer. Agents cannot withdraw treasury funds."
        ),
    }


@router.post("/mfa/enroll")
async def mfa_enroll(
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    _require_owner(principal)
    payload = await enroll_mfa(session, settings=get_settings(), user=principal.user)
    await session.commit()
    return payload


@router.post("/mfa/confirm")
async def mfa_confirm(
    body: MfaCodeRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    _require_owner(principal)
    payload = await confirm_mfa(
        session,
        settings=get_settings(),
        redis=get_redis(),
        user=principal.user,
        code=body.code,
    )
    await session.commit()
    return payload


@router.post("/vault")
async def write_vault(
    body: VaultWriteRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    _require_owner(principal)
    settings = get_settings()
    from mtip.security.stepup import require_step_up

    await require_step_up(
        session,
        settings=settings,
        redis=get_redis(),
        user=principal.user,
        auth_session=None,
        session_jti=principal.session_jti,
        mfa_code=body.mfa_code,
    )
    if body.name.startswith("signer_") or "private" in body.name or "seed" in body.name:
        raise HTTPException(
            status_code=400,
            detail="private keys and seed phrases must stay in the isolated signer",
        )
    store = DeploymentStore(session)
    row = await store.vault_record(body.name)
    ciphertext = encrypt_secret(settings, body.value)
    if row is None:
        row = EncryptedSecret(name=body.name, ciphertext=ciphertext, key_version=1)
        session.add(row)
    else:
        row.ciphertext = ciphertext
        row.key_version = int(row.key_version) + 1
        row.rotated_at = utcnow()
        row.rotated_by = principal.user.email
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="security.vault.written",
        resource_type="encrypted_secret",
        resource_id=body.name,
        payload={"name": body.name, "value_exposed": False},
    )
    await session.commit()
    return {"name": body.name, "stored": True, "value": None, "key_version": row.key_version}


@router.post("/secrets/rotate")
async def rotate_secrets(
    body: RotateRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.CONFIG_WRITE)
    _require_owner(principal)
    settings = get_settings()
    from mtip.security.stepup import require_step_up

    await require_step_up(
        session,
        settings=settings,
        redis=get_redis(),
        user=principal.user,
        auth_session=None,
        session_jti=principal.session_jti,
        mfa_code=body.mfa_code,
    )
    store = DeploymentStore(session)
    records = await store.vault_records()
    selected = [row for row in records if body.names is None or row.name in body.names]
    rotated: list[dict[str, Any]] = []
    for row in selected:
        plaintext = decrypt_secret(settings, row.ciphertext)
        row.ciphertext = encrypt_secret(settings, plaintext)
        row.key_version = int(row.key_version) + 1
        row.rotated_at = utcnow()
        row.rotated_by = principal.user.email
        session.add(
            SecretRotationEvent(
                secret_name=row.name,
                key_version=row.key_version,
                rotated_by=principal.user.email,
                status="rotated",
                detail="vault record re-encrypted; value not returned",
            )
        )
        rotated.append({"name": row.name, "key_version": row.key_version, "value": None})
    session.add(
        SecretRotationEvent(
            secret_name="env:platform",  # noqa: S106
            key_version=1,
            rotated_by=principal.user.email,
            status="operator_action_required",
            detail=(
                "Rotate MTIP_SECRET_KEY, database passwords, signer tokens, and provider "
                "keys in the environment. Values are never returned by this endpoint."
            ),
        )
    )
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="security.secrets.rotated",
        resource_type="encrypted_secret",
        payload={"rotated": [item["name"] for item in rotated], "values_exposed": False},
    )
    await session.commit()
    return {
        "rotated": rotated,
        "env_rotation_required": True,
        "values_exposed": False,
        "note": "Vault records were re-encrypted. Environment secrets must be rotated out of band.",
    }


class SigningKeyRevokeRequest(BaseModel):
    key_id: str = Field(min_length=1, max_length=64)
    reason: str = Field(min_length=3, max_length=512)
    mfa_code: str = Field(min_length=6, max_length=8)


@router.post("/signing-keys/revoke")
async def revoke_signing_key(
    body: SigningKeyRevokeRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    principal.require(Permission.RISK_OVERRIDE)
    _require_owner(principal)
    from sqlalchemy import select

    from mtip.db.models.infra import SigningKeyRef
    from mtip.security.stepup import require_step_up

    await require_step_up(
        session,
        settings=get_settings(),
        redis=get_redis(),
        user=principal.user,
        auth_session=None,
        session_jti=principal.session_jti,
        mfa_code=body.mfa_code,
    )
    row = await session.scalar(select(SigningKeyRef).where(SigningKeyRef.key_id == body.key_id))
    if row is None:
        raise HTTPException(status_code=404, detail="signing key reference not found")
    row.status = "revoked"
    await record_audit_event(
        session,
        actor=principal.user.email,
        action="security.signing_key.revoked",
        resource_type="signing_key_ref",
        resource_id=body.key_id,
        payload={"reason": body.reason, "private_material_returned": False},
    )
    await session.commit()
    return {"key_id": body.key_id, "status": row.status, "private_material_returned": False}


@router.post("/signing-keys/rotate")
async def rotate_signing_key(
    body: SigningKeyRevokeRequest,
    session: AsyncSession = Depends(db_session),
    principal: Principal = Depends(require_principal),
) -> dict[str, Any]:
    """Revoke the public key reference. Replacement key material stays in the signer."""
    return await revoke_signing_key(body, session, principal)
