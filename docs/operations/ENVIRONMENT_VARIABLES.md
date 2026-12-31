# Environment variables

Canonical templates: [`.env.example`](../../.env.example) and [`.env.production.example`](../../.env.production.example). Settings load from `backend/src/mtip/config.py` with prefix `MTIP_`. Empty optional secrets become unset.

Pump.fun worker: `MTIP_PUMPFUN_ENABLED`, `MTIP_PUMPFUN_INTERVAL_SECONDS`, `MTIP_PUMPFUN_HTTP_LIMIT`, `MTIP_PUMPFUN_SIGNATURE_LIMIT`, `MTIP_PUMPFUN_BACKFILL_LIMIT`, `MTIP_PUMPFUN_CURVE_LIMIT`.

Specialist worker: `MTIP_SPECIALIST_ENABLED`, `MTIP_SPECIALIST_INTERVAL_SECONDS`, `MTIP_SPECIALIST_HEARTBEAT_TTL_SECONDS`, `MTIP_SPECIALIST_RETENTION_DAYS`.

Copy-trading worker: `MTIP_COPYTRADE_ENABLED`, `MTIP_COPYTRADE_INTERVAL_SECONDS`, `MTIP_COPYTRADE_HEARTBEAT_TTL_SECONDS`. Copying stays disabled until an operator enables the persisted config. Live copy execution stays blocked.

Profit worker: `MTIP_PROFIT_ENABLED`, `MTIP_PROFIT_INTERVAL_SECONDS`, `MTIP_PROFIT_HEARTBEAT_TTL_SECONDS`. Net PnL uses executable sell quotes. Displayed marks are not treated as realizable proceeds.

## Runtime

`MTIP_ENVIRONMENT`, `MTIP_LOG_LEVEL`, `MTIP_APP_NAME`, `MTIP_API_HOST`, `MTIP_API_PORT`, `MTIP_CORS_ORIGINS`

## Data stores

`POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `MTIP_DATABASE_URL`, `MTIP_DATABASE_POOL_SIZE`, `MTIP_DATABASE_MAX_OVERFLOW`, `MTIP_REDIS_URL`, `MTIP_KAFKA_BOOTSTRAP_SERVERS`, `MTIP_KAFKA_CLIENT_ID`, `MTIP_KAFKA_CONSUMER_GROUP`, `MTIP_KAFKA_TOPIC_PREFIX`, `MTIP_KAFKA_DLQ_TOPIC`, `MTIP_EVENT_MAX_RETRIES`, `MTIP_EVENT_RETRY_BASE_MS`

`MTIP_DATABASE_URL` must use `postgresql+asyncpg://`.

## Auth

`MTIP_SECRET_KEY`, `MTIP_JWT_ALGORITHM`, `MTIP_ACCESS_TOKEN_TTL_SECONDS`, `MTIP_BOOTSTRAP_OWNER_EMAIL`, `MTIP_BOOTSTRAP_OWNER_PASSWORD`, `MTIP_API_RATE_LIMIT_PER_MINUTE`

Production rejects default secrets and passwords.

## Trading and workers

`MTIP_TRADING_MODE`, `MTIP_LIVE_TRADING_ENABLED`, risk defaults, paper capital, and per-worker enable/interval/heartbeat settings for MCIE, HTIS, WIE, MSE, MAE, RME, HRE, MLE, TAE, AAL, deployment, and ingestion.

`MTIP_TRADING_MODE=live` is rejected unless `MTIP_LIVE_TRADING_ENABLED=true`. Live trading cannot be enabled without the isolated signer.

## Grok

`MTIP_XAI_API_KEY`, `MTIP_XAI_BASE_URL`, classifier/reasoning/fallback models, timeout, retries, interval, optional cost rates. Leave the key empty to run deterministic fallback.

## Providers and RPC

Public RPC lists, market-provider base URLs, provider timeout/retry/cache/circuit settings, and optional keyed provider credentials. See [`docs/blockchain/RPC_CONFIGURATION.md`](../blockchain/RPC_CONFIGURATION.md).

## Signer

`MTIP_SIGNER_ENABLED`, `MTIP_SIGNER_SOCKET_PATH`, `MTIP_SIGNER_URL`, `MTIP_SIGNER_INTERNAL_TOKEN`, `MTIP_SIGNER_HEARTBEAT_TTL_SECONDS`, `MTIP_SIGNER_SOLANA_KEY`, `MTIP_SIGNER_EVM_KEY`, `MTIP_SIGNER_KEYSTORE_SECRET`

Leave signer keys empty unless the signer is intentionally enabled.

## Telegram and frontend

`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `MTIP_TELEGRAM_BOT_TOKEN`, `MTIP_TELEGRAM_CHAT_ID`, `NEXT_PUBLIC_API_URL`, `API_INTERNAL_URL`

## Tests

`MTIP_LIVE_PROVIDER_TESTS` defaults to false. Live provider tests stay off in CI.
