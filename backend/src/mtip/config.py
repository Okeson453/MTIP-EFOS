"""Environment-based configuration with strict validation."""

from __future__ import annotations

from decimal import Decimal
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_OPTIONAL_SECRET_FIELDS = (
    "xai_api_key",
    "signer_internal_token",
    "helius_api_key",
    "birdeye_api_key",
    "bitquery_api_key",
    "goldrush_api_key",
    "ton_api_key",
    "tron_api_key",
    "rugcheck_api_key",
    "goplus_api_key",
    "solscan_api_key",
    "bubblemaps_api_key",
    "telegram_bot_token",
)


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
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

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
    api_max_body_bytes: int = 1_000_000
    access_token_ttl_seconds: int = 3600
    bootstrap_owner_email: str = "owner@localhost"
    bootstrap_owner_password: SecretStr = SecretStr("dev-only-owner-password")
    api_rate_limit_per_minute: int = 600

    trading_mode: Literal["paper", "live", "emergency_suspension"] = "paper"
    live_trading_enabled: bool = False

    max_position_pct: Decimal = Decimal("0.10")
    initial_stop_loss_pct: Decimal = Decimal("-0.08")
    trailing_activation_pct: Decimal = Decimal("0.15")
    max_daily_loss_pct: Decimal = Decimal("0.05")
    max_slippage_bps: int = 150
    solana_max_priority_fee_lamports: int = 1_000_000
    evm_max_priority_fee_wei: int = 5_000_000_000
    max_concurrent_positions: int = 5
    paper_capital_usd: Decimal | None = None
    experiment_profile: str = ""
    rme_enabled: bool = True
    rme_interval_seconds: int = 30
    rme_heartbeat_ttl_seconds: int = 180
    rme_order_failure_timeout_seconds: int = 120
    hre_enabled: bool = True
    hre_interval_seconds: int = 60
    hre_token_limit: int = 12
    hre_heartbeat_ttl_seconds: int = 180
    mle_enabled: bool = True
    mle_interval_seconds: int = 45
    mle_heartbeat_ttl_seconds: int = 180
    tae_enabled: bool = True
    tae_interval_seconds: int = 45
    tae_heartbeat_ttl_seconds: int = 180
    aal_enabled: bool = True
    aal_interval_seconds: int = 20
    aal_heartbeat_ttl_seconds: int = 180
    aal_telegram_max_attempts: int = 5
    deployment_enabled: bool = True
    deployment_interval_seconds: int = 30
    deployment_heartbeat_ttl_seconds: int = 180
    telegram_bot_token: SecretStr | None = None
    telegram_chat_id: str | None = None

    screen_top10_holder_max_pct: Decimal = Decimal("0.25")
    screen_min_volume_60m_usd: Decimal = Decimal("40000")
    opportunity_score_weights: dict[str, Decimal] | None = None
    mcie_enabled: bool = True
    mcie_interval_seconds: int = 45
    mcie_token_limit: int = 6
    mcie_reassess_seconds: int = 600
    mcie_heartbeat_ttl_seconds: int = 180
    htis_enabled: bool = True
    htis_interval_seconds: int = 60
    htis_wallet_limit: int = 2
    htis_tx_limit: int = 12
    htis_history_days: int = 90
    htis_signature_pages: int = 4
    htis_signature_page_size: int = 50
    htis_reassess_seconds: int = 1800
    htis_heartbeat_ttl_seconds: int = 180
    wie_enabled: bool = True
    wie_interval_seconds: int = 75
    wie_tx_limit: int = 250
    wie_launch_limit: int = 400
    wie_holder_limit: int = 2000
    wie_heartbeat_ttl_seconds: int = 180
    mse_enabled: bool = True
    mse_interval_seconds: int = 90
    mse_token_limit: int = 500
    mse_heartbeat_ttl_seconds: int = 180

    mae_enabled: bool = True
    mae_interval_seconds: int = 60
    mae_token_limit: int = 8
    mae_reassess_seconds: int = 600
    mae_heartbeat_ttl_seconds: int = 180
    mae_cache_ttl_seconds: int = 1800

    xai_api_key: SecretStr | None = None
    xai_base_url: str = "https://api.x.ai/v1"
    xai_classifier_model: str = "grok-3-mini"
    xai_reasoning_model: str = "grok-4"
    xai_fallback_model: str | None = "grok-3-mini"
    xai_timeout_seconds: int = 30
    xai_max_retries: int = 3
    xai_retry_base_ms: int = 400
    xai_min_interval_ms: int = 200
    xai_input_cost_per_million: Decimal | None = None
    xai_output_cost_per_million: Decimal | None = None

    signer_enabled: bool = False
    signer_socket_path: str = "/run/mtip/signer.sock"
    signer_url: str = "http://signer:8010"
    signer_internal_token: SecretStr = SecretStr("dev-only-signer-internal-token")
    signer_heartbeat_ttl_seconds: int = 180

    # --- Phase 2 public RPC defaults (comma-separated failover lists) ---
    solana_rpc_urls: str = "https://api.mainnet-beta.solana.com,https://solana-rpc.publicnode.com"
    solana_ws_url: str = "wss://api.mainnet-beta.solana.com"
    ethereum_rpc_urls: str = "https://ethereum-rpc.publicnode.com"
    bnb_rpc_urls: str = "https://bsc-rpc.publicnode.com"
    base_rpc_urls: str = "https://base-rpc.publicnode.com"
    arbitrum_rpc_urls: str = "https://arbitrum-one-rpc.publicnode.com"
    polygon_rpc_urls: str = "https://polygon-bor-rpc.publicnode.com"
    avalanche_rpc_urls: str = "https://avalanche-c-chain-rpc.publicnode.com"
    optimism_rpc_urls: str = "https://optimism-rpc.publicnode.com"
    sui_graphql_url: str = "https://graphql.mainnet.sui.io/graphql"
    aptos_rpc_url: str = "https://fullnode.mainnet.aptoslabs.com/v1"
    ton_rpc_url: str = "https://toncenter.com/api/v2"
    tron_rpc_url: str = "https://api.trongrid.io"

    # Optional paid / keyed endpoints. Empty means public providers only.
    helius_api_key: SecretStr | None = None
    helius_rpc_url: str | None = None
    quicknode_solana_url: str | None = None
    triton_solana_url: str | None = None
    quicknode_ethereum_url: str | None = None
    birdeye_api_key: SecretStr | None = None
    bitquery_api_key: SecretStr | None = None
    goldrush_api_key: SecretStr | None = None
    ton_api_key: SecretStr | None = None
    tron_api_key: SecretStr | None = None
    rugcheck_api_key: SecretStr | None = None
    goplus_api_key: SecretStr | None = None
    solscan_api_key: SecretStr | None = None
    bubblemaps_api_key: SecretStr | None = None

    dexscreener_base_url: str = "https://api.dexscreener.com"
    jupiter_base_url: str = "https://lite-api.jup.ag"
    pumpfun_base_url: str = "https://frontend-api-v3.pump.fun"
    raydium_base_url: str = "https://api-v3.raydium.io"
    raydium_launch_base_url: str = "https://launch-mint-v1.raydium.io"
    orca_base_url: str = "https://api.orca.so"
    meteora_base_url: str = "https://dlmm.datapi.meteora.ag"
    rugcheck_base_url: str = "https://api.rugcheck.xyz"
    goplus_base_url: str = "https://api.gopluslabs.io"
    solscan_base_url: str = "https://pro-api.solscan.io"
    bubblemaps_base_url: str | None = None

    provider_timeout_seconds: float = 20.0
    provider_max_retries: int = 3
    provider_retry_base_ms: int = 250
    provider_cache_ttl_seconds: int = 15
    max_quote_age_seconds: int = 20
    proposal_max_age_seconds: int = 300
    processed_event_retention_days: int = 30
    circuit_failure_threshold: int = 5
    circuit_reset_seconds: int = 30
    ingestion_enabled: bool = True
    ingestion_interval_seconds: int = 30
    ingestion_heartbeat_ttl_seconds: int = 180
    ingestion_tx_limit: int = 4
    ingestion_wallet_limit: int = 3
    live_provider_tests: bool = False
    pumpfun_enabled: bool = True
    pumpfun_interval_seconds: int = 20
    pumpfun_heartbeat_ttl_seconds: int = 180
    pumpfun_http_limit: int = 50
    pumpfun_signature_limit: int = 25
    pumpfun_backfill_limit: int = 50
    pumpfun_curve_limit: int = 25
    specialist_enabled: bool = True
    specialist_interval_seconds: int = 60
    specialist_heartbeat_ttl_seconds: int = 180
    specialist_retention_days: int = 90
    copytrade_enabled: bool = True
    copytrade_interval_seconds: int = 30
    copytrade_heartbeat_ttl_seconds: int = 180
    profit_enabled: bool = True
    profit_interval_seconds: int = 20
    profit_heartbeat_ttl_seconds: int = 180
    momentum_enabled: bool = True
    momentum_interval_seconds: int = 20
    momentum_heartbeat_ttl_seconds: int = 180
    momentum_max_data_age_seconds: int = 120
    predict_enabled: bool = True
    predict_interval_seconds: int = 30
    predict_heartbeat_ttl_seconds: int = 180
    predict_max_data_age_seconds: int = 120
    tournament_enabled: bool = True
    tournament_interval_seconds: int = 60
    tournament_heartbeat_ttl_seconds: int = 180
    multichain_enabled: bool = True
    multichain_interval_seconds: int = 45
    multichain_heartbeat_ttl_seconds: int = 180
    multichain_max_data_age_seconds: int = 180
    multichain_discovery_limit: int = 6
    capital_enabled: bool = True
    capital_interval_seconds: int = 30
    capital_heartbeat_ttl_seconds: int = 180

    @field_validator(*_OPTIONAL_SECRET_FIELDS, mode="before")
    @classmethod
    def empty_secret_to_none(cls, value: object) -> object:
        if value is None or value == "":
            return None
        return value

    @field_validator(
        "helius_rpc_url",
        "quicknode_solana_url",
        "triton_solana_url",
        "quicknode_ethereum_url",
        "bubblemaps_base_url",
        "xai_fallback_model",
        "telegram_chat_id",
        mode="before",
    )
    @classmethod
    def empty_url_to_none(cls, value: object) -> object:
        if value is None or value == "":
            return None
        return value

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

    @field_validator("experiment_profile", mode="before")
    @classmethod
    def normalize_experiment_profile(cls, value: object) -> object:
        if value is None:
            return ""
        return str(value).strip().lower()

    @field_validator(
        "xai_input_cost_per_million",
        "xai_output_cost_per_million",
        "paper_capital_usd",
        mode="before",
    )
    @classmethod
    def empty_cost_to_none(cls, value: object) -> object:
        if value is None or value == "":
            return None
        return value

    @field_validator("opportunity_score_weights", mode="before")
    @classmethod
    def empty_score_weights_to_none(cls, value: object) -> object:
        if value is None or value == "" or value == {}:
            return None
        return value

    @field_validator("opportunity_score_weights")
    @classmethod
    def score_weights_must_be_positive(
        cls, value: dict[str, Decimal] | None
    ) -> dict[str, Decimal] | None:
        if value is None:
            return None
        allowed = {
            "security",
            "liquidity",
            "volume",
            "holders",
            "momentum",
            "smart_money",
            "cluster_risk",
            "htis",
            "social",
            "lifecycle",
            "wallet_reliability",
            "exit_feasibility",
        }
        unknown = sorted(set(value) - allowed)
        if unknown:
            raise ValueError(f"unknown opportunity score weights: {', '.join(unknown)}")
        if any(weight <= 0 for weight in value.values()):
            raise ValueError("opportunity score weights must be positive")
        return value

    @field_validator("jwt_algorithm")
    @classmethod
    def pin_jwt_algorithm(cls, value: str) -> str:
        if value != "HS256":
            raise ValueError("jwt_algorithm must be HS256")
        return value

    @field_validator("max_position_pct", "max_daily_loss_pct", "screen_top10_holder_max_pct")
    @classmethod
    def fraction_between_zero_and_one(cls, value: Decimal) -> Decimal:
        if value <= 0 or value > 1:
            raise ValueError("fractional risk/screening values must be in (0, 1]")
        return value

    @model_validator(mode="after")
    def enforce_production_secrets_and_live_gate(self) -> Settings:
        if self.experiment_profile not in {"", "usd20"}:
            raise ValueError("experiment_profile must be empty or usd20")
        if self.environment == "production":
            secret = self.secret_key.get_secret_value()
            if secret.startswith("dev-only") or secret.startswith("CHANGE_ME") or len(secret) < 32:
                raise ValueError("production requires a strong MTIP_SECRET_KEY")
            password = self.bootstrap_owner_password.get_secret_value()
            if password.startswith("dev-only") or password.startswith("CHANGE_ME"):
                raise ValueError("production requires a non-default owner password")
            if "CHANGE_ME" in self.database_url:
                raise ValueError("production requires a non-placeholder database password")
            _reject_weak_signer_token(self.signer_internal_token)
        if self.trading_mode == "live" and not self.live_trading_enabled:
            raise ValueError(
                "live trading_mode requires MTIP_LIVE_TRADING_ENABLED=true "
                "and explicit account-owner activation"
            )
        if self.live_trading_enabled and self.signer_enabled is False:
            raise ValueError("live trading cannot be enabled without the isolated signer")
        return self

    @model_validator(mode="before")
    @classmethod
    def telegram_env_aliases(cls, data: object) -> object:
        if not isinstance(data, dict):
            return data
        import os

        if not data.get("telegram_bot_token"):
            alias = os.environ.get("TELEGRAM_BOT_TOKEN") or os.environ.get(
                "MTIP_TELEGRAM_BOT_TOKEN"
            )
            if alias:
                data["telegram_bot_token"] = alias
        if not data.get("telegram_chat_id"):
            alias_chat = os.environ.get("TELEGRAM_CHAT_ID") or os.environ.get(
                "MTIP_TELEGRAM_CHAT_ID"
            )
            if alias_chat:
                data["telegram_chat_id"] = alias_chat
        return data

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def grok_configured(self) -> bool:
        return bool(self.xai_api_key and self.xai_api_key.get_secret_value())

    @property
    def telegram_configured(self) -> bool:
        token = self.telegram_bot_token.get_secret_value() if self.telegram_bot_token else ""
        return bool(token and self.telegram_chat_id)

    def split_urls(self, value: str) -> list[str]:
        return [item.strip() for item in value.split(",") if item.strip()]

    def solana_rpc_endpoints(self) -> list[str]:
        urls: list[str] = []
        if self.helius_rpc_url:
            urls.append(self.helius_rpc_url)
        elif self.helius_api_key and self.helius_api_key.get_secret_value():
            key = self.helius_api_key.get_secret_value()
            urls.append(f"https://mainnet.helius-rpc.com/?api-key={key}")
        if self.quicknode_solana_url:
            urls.append(self.quicknode_solana_url)
        if self.triton_solana_url:
            urls.append(self.triton_solana_url)
        urls.extend(self.split_urls(self.solana_rpc_urls))
        return _dedupe(urls)

    def evm_rpc_endpoints(self, slug: str) -> list[str]:
        mapping = {
            "ethereum": self.ethereum_rpc_urls,
            "bnb": self.bnb_rpc_urls,
            "base": self.base_rpc_urls,
            "arbitrum": self.arbitrum_rpc_urls,
            "polygon": self.polygon_rpc_urls,
            "avalanche": self.avalanche_rpc_urls,
            "optimism": self.optimism_rpc_urls,
        }
        urls = self.split_urls(mapping[slug])
        if slug == "ethereum" and self.quicknode_ethereum_url:
            urls.insert(0, self.quicknode_ethereum_url)
        return _dedupe(urls)

    def keyed_providers(self) -> dict[str, bool]:
        return {
            "helius": bool(self.helius_api_key or self.helius_rpc_url),
            "quicknode": bool(self.quicknode_solana_url or self.quicknode_ethereum_url),
            "triton": bool(self.triton_solana_url),
            "birdeye": bool(self.birdeye_api_key),
            "bitquery": bool(self.bitquery_api_key),
            "goldrush": bool(self.goldrush_api_key),
            "toncenter": bool(self.ton_api_key),
            "trongrid": bool(self.tron_api_key),
            "rugcheck": bool(self.rugcheck_api_key),
            "goplus": bool(self.goplus_api_key),
            "solscan": bool(self.solscan_api_key),
            "bubblemaps": bool(self.bubblemaps_api_key or self.bubblemaps_base_url),
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()


_KNOWN_DEV_SIGNER_TOKENS = frozenset(
    {
        "dev-only-signer-internal-token",
        "changeme",
        "secret",
        "password",
        "signer-token",
    }
)


def _reject_weak_signer_token(token: object) -> None:
    if token is None:
        raise ValueError("production requires MTIP_SIGNER_INTERNAL_TOKEN")
    value = token.get_secret_value() if hasattr(token, "get_secret_value") else str(token)
    if not value or len(value) < 32:
        raise ValueError("production signer_internal_token must be at least 32 characters")
    if (
        value in _KNOWN_DEV_SIGNER_TOKENS
        or value.startswith("dev-only")
        or value.startswith("CHANGE_ME")
    ):
        raise ValueError("production rejects development signer_internal_token defaults")
    alphabet = set(value)
    if len(alphabet) < 8:
        raise ValueError("production signer_internal_token is low-entropy")


def _dedupe(urls: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for url in urls:
        if url not in seen:
            seen.add(url)
            ordered.append(url)
    return ordered
