"""Chain registry."""

from __future__ import annotations

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from mtip.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Chain(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "chains"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_chains_slug"),
        CheckConstraint(
            "family IN ('evm', 'solana', 'move', 'ton', 'tron')",
            name="family",
        ),
        CheckConstraint("native_decimals >= 0 AND native_decimals <= 18", name="native_decimals"),
    )

    slug: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    family: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    chain_id_numeric: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    native_symbol: Mapped[str] = mapped_column(String(16), nullable=False)
    native_decimals: Mapped[int] = mapped_column(Integer, nullable=False)
    explorer_base_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_production_priority: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    confirmation_requirement: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
