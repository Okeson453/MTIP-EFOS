"""Environment-based configuration with strict validation."""

from __future__ import annotations

from decimal import Decimal
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated runtime settings loaded from the environment."""

    model_config = SettingsConfigDict(
        env_prefix="MTIP_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    environment: Literal["development", "test", "staging", "production"] = "development"
    log_level: str = "INFO"
    app_name: str = "MTIP"
    api_host: str = "0.0.0.0"  # noqa: S104  # nosec B104 - container bind address
    api_port: int = 8000
    cors_origins: str = "http://localhost:3000"

    database_url: str = Field(
        default="postgresql+asyncpg://mtip:mtip@localhost:5432/mtip",
        description="Async SQLAlchemy URL for PostgreSQL/TimescaleDB.",
    )
    database_pool_size: int = 10
    database_max_overflow: int = 20

    redis_url: str = "redis://localhost:6379/0"

    kafka_bootstrap_servers: str = "localhost:19092"
    kafka_client_id: str = "mtip-api"
    kafka_consumer_group: str = "mtip-core"
    kafka_topic_prefix: str = "mtip"
    kafka_dlq_topic: str = "mtip.dlq"
    event_max_retries: int = 5
    event_retry_base_ms: int = 200

    secret_key: SecretStr = SecretStr("dev-only-change-me-not-for-production")
    jwt_algorithm: str = "HS256"
    access_token_ttl_seconds: int = 3600
    bootstrap_owner_email: str = "owner@localhost"
    bootstrap_owner_password: SecretStr = SecretStr("dev-only-owner-password")
    api_rate_limit_per_minute: int = 120

    trading_mode: Literal["paper", "live", "emergency_suspension"] = "paper"
    live_trading_enabled: bool = False

    max_position_pct: Decimal = Decimal("0.10")
    initial_stop_loss_pct: Decimal = Decimal("-0.08")
    trailing_activation_pct: Decimal = Decimal("0.15")
    max_daily_loss_pct: Decimal = Decimal("0.05")
    max_slippage_bps: int = 150
    max_concurrent_positions: int = 5

    screen_top10_holder_max_pct: Decimal = Decimal("0.25")
    screen_min_volume_60m_usd: Decimal = Decimal("40000")

    xai_api_key: SecretStr | None = None
    xai_base_url: str = "https://api.x.ai/v1"
    xai_classifier_model: str = "grok-3-mini"
    xai_reasoning_model: str = "grok-4"
    xai_timeout_seconds: int = 30
    xai_max_retries: int = 3

    signer_enabled: bool = False
    signer_socket_path: str = "/run/mtip/signer.sock"

    @field_validator("log_level")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        level = value.upper()
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if level not in allowed:
            raise ValueError(f"log_level must be one of {sorted(allowed)}")
        return level

    @field_validator("database_url")
    @classmethod
    def require_async_postgres(cls, value: str) -> str:
        if not value.startswith("postgresql+asyncpg://"):
            raise ValueError("database_url must use the postgresql+asyncpg:// scheme")
        return value

    @field_validator("max_position_pct", "max_daily_loss_pct", "screen_top10_holder_max_pct")
    @classmethod
    def fraction_between_zero_and_one(cls, value: Decimal) -> Decimal:
        if value <= 0 or value > 1:
            raise ValueError("fractional risk/screening values must be in (0, 1]")
        return value

    @model_validator(mode="after")
    def enforce_production_secrets_and_live_gate(self) -> Settings:
        if self.environment == "production":
            secret = self.secret_key.get_secret_value()
            if secret.startswith("dev-only") or len(secret) < 32:
                raise ValueError("production requires a strong MTIP_SECRET_KEY")
            password = self.bootstrap_owner_password.get_secret_value()
            if password.startswith("dev-only"):
                raise ValueError("production requires a non-default owner password")
        if self.trading_mode == "live" and not self.live_trading_enabled:
            raise ValueError(
                "live trading_mode requires MTIP_LIVE_TRADING_ENABLED=true "
                "and explicit account-owner activation"
            )
        if self.live_trading_enabled and self.signer_enabled is False:
            raise ValueError("live trading cannot be enabled without the isolated signer")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def grok_configured(self) -> bool:
        return bool(self.xai_api_key and self.xai_api_key.get_secret_value())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
