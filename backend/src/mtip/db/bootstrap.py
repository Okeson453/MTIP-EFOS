"""Startup bootstrap: seed reference data and owner account."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mtip.config import Settings
from mtip.db.models.identity import Role, User, UserRole
from mtip.db.seed import seed_reference_data
from mtip.security.audit import record_audit_event
from mtip.security.passwords import hash_password
from mtip.security.rbac import RoleName


async def bootstrap_identity(session: AsyncSession, settings: Settings) -> None:
    await seed_reference_data(session)

    owner_role = await session.scalar(select(Role).where(Role.name == RoleName.OWNER.value))
    if owner_role is None:
        raise RuntimeError("owner role missing after seed")

    existing = await session.scalar(
        select(User).where(User.email == settings.bootstrap_owner_email)
    )
    if existing is not None:
        return

    user = User(
        email=settings.bootstrap_owner_email,
        password_hash=hash_password(settings.bootstrap_owner_password.get_secret_value()),
        is_active=True,
    )
    session.add(user)
    await session.flush()
    session.add(UserRole(user_id=user.id, role_id=owner_role.id))
    await record_audit_event(
        session,
        actor="system",
        action="identity.owner_bootstrapped",
        resource_type="user",
        resource_id=str(user.id),
        payload={"email": user.email},
    )
    await session.commit()
