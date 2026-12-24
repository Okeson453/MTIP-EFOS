# Repository hygiene audit report

Audit date: 2026-12-24  
Scope: Professional repository hygiene, structure, and documentation standardization for MTIP Phases 1–15.  
Constraint: application imports, Alembic revisions, Docker Compose paths, API contracts, and tests were left in place. No Git history was rewritten.

## 1. Inventory

The repository is a modular monolith:

- `backend/` — FastAPI, workers, Alembic, tests
- `frontend/` — Next.js terminal
- `docs/` — specs, verification reports, deployment runbook, and the new technical documentation set
- `scripts/` — verification helpers
- Compose, environment templates, Makefile, and README at the root

Tracked files before this pass: 365.  
No tracked files used ambiguous names such as `misc`, `temp`, `new`, or `old`.  
An empty untracked `infra/` directory existed and was unused by Compose, imports, or documentation.

Application paths were not moved. Moving `backend/`, `frontend/`, Alembic, or Compose contexts would have required a wide import and image-path rewrite with no functional benefit.

## 2. Before directory tree

The before tree includes the unused empty `infra/` directory and excludes `.git`, virtualenvs, `node_modules`, and generated caches.

```
.
./backend
./backend/alembic
./backend/alembic/env.py
./backend/alembic.ini
./backend/alembic/script.py.mako
./backend/alembic/versions
./backend/alembic/versions/0001_phase1_core_schema.py
./backend/alembic/versions/0002_phase2_ingestion.py
./backend/alembic/versions/0003_phase3_mcie.py
./backend/alembic/versions/0004_phase4_htis.py
./backend/alembic/versions/0005_phase5_wie.py
./backend/alembic/versions/0006_phase6_mse.py
./backend/alembic/versions/0007_phase7_mae.py
./backend/alembic/versions/0008_phase8_rme.py
./backend/alembic/versions/0009_phase9_hre.py
./backend/alembic/versions/0010_phase10_mle.py
./backend/alembic/versions/0011_phase11_tae.py
./backend/alembic/versions/0012_phase12_aal.py
./backend/alembic/versions/0013_phase15_deployment.py
./backend/docker-entrypoint.sh
./backend/Dockerfile
./backend/.dockerignore
./backend/pyproject.toml
./backend/README.md
./backend/src
./backend/src/mtip
./backend/src/mtip/aal
./backend/src/mtip/aal/audit.py
./backend/src/mtip/aal/engine.py
./backend/src/mtip/aal/__init__.py
./backend/src/mtip/aal/monitor.py
./backend/src/mtip/aal/persist.py
./backend/src/mtip/aal/reports.py
./backend/src/mtip/aal/rules.py
./backend/src/mtip/aal/telegram.py
./backend/src/mtip/aal/types.py
./backend/src/mtip/api
./backend/src/mtip/api/deps.py
./backend/src/mtip/api/__init__.py
./backend/src/mtip/api/middleware.py
./backend/src/mtip/api/routes
./backend/src/mtip/api/routes/aal.py
./backend/src/mtip/api/routes/auth.py
./backend/src/mtip/api/routes/chains.py
./backend/src/mtip/api/routes/dashboard.py
./backend/src/mtip/api/routes/deployment.py
./backend/src/mtip/api/routes/health.py
./backend/src/mtip/api/routes/hre.py
./backend/src/mtip/api/routes/htis.py
./backend/src/mtip/api/routes/ingestion.py
./backend/src/mtip/api/routes/__init__.py
./backend/src/mtip/api/routes/ledger.py
./backend/src/mtip/api/routes/mae.py
./backend/src/mtip/api/routes/market.py
./backend/src/mtip/api/routes/mcie.py
./backend/src/mtip/api/routes/mle.py
./backend/src/mtip/api/routes/mse.py
./backend/src/mtip/api/routes/rme.py
./backend/src/mtip/api/routes/security.py
./backend/src/mtip/api/routes/system.py
./backend/src/mtip/api/routes/tae.py
./backend/src/mtip/api/routes/wie.py
./backend/src/mtip/cache
./backend/src/mtip/cache/__init__.py
./backend/src/mtip/cache/redis.py
./backend/src/mtip/chains
./backend/src/mtip/chains/base.py
./backend/src/mtip/chains/evm
./backend/src/mtip/chains/evm/adapter.py
./backend/src/mtip/chains/evm/codec.py
./backend/src/mtip/chains/evm/__init__.py
./backend/src/mtip/chains/factory.py
./backend/src/mtip/chains/__init__.py
./backend/src/mtip/chains/nonevm
./backend/src/mtip/chains/nonevm/aptos.py
./backend/src/mtip/chains/nonevm/__init__.py
./backend/src/mtip/chains/nonevm/sui.py
./backend/src/mtip/chains/nonevm/ton.py
./backend/src/mtip/chains/nonevm/tron.py
./backend/src/mtip/chains/registry.py
./backend/src/mtip/chains/solana
./backend/src/mtip/chains/solana/adapter.py
./backend/src/mtip/chains/solana/__init__.py
./backend/src/mtip/config.py
./backend/src/mtip/core
./backend/src/mtip/core/errors.py
./backend/src/mtip/core/ids.py
./backend/src/mtip/core/__init__.py
./backend/src/mtip/core/subsystems.py
./backend/src/mtip/core/time.py
./backend/src/mtip/dashboard
./backend/src/mtip/dashboard/chains.py
./backend/src/mtip/dashboard/config.py
./backend/src/mtip/dashboard/__init__.py
./backend/src/mtip/dashboard/market.py
./backend/src/mtip/dashboard/snapshot.py
./backend/src/mtip/db
./backend/src/mtip/db/base.py
./backend/src/mtip/db/bootstrap.py
./backend/src/mtip/db/__init__.py
./backend/src/mtip/db/models
./backend/src/mtip/db/models/agents.py
./backend/src/mtip/db/models/alerts.py
./backend/src/mtip/db/models/analytics.py
./backend/src/mtip/db/models/audit.py
./backend/src/mtip/db/models/chains.py
./backend/src/mtip/db/models/deployment.py
./backend/src/mtip/db/models/execution.py
./backend/src/mtip/db/models/htis.py
./backend/src/mtip/db/models/identity.py
./backend/src/mtip/db/models/infra.py
./backend/src/mtip/db/models/ingestion.py
./backend/src/mtip/db/models/__init__.py
./backend/src/mtip/db/models/market.py
./backend/src/mtip/db/models/mcie.py
./backend/src/mtip/db/models/mse.py
./backend/src/mtip/db/models/research.py
./backend/src/mtip/db/models/risk.py
./backend/src/mtip/db/models/trading.py
./backend/src/mtip/db/models/wallets.py
./backend/src/mtip/db/models/wie.py
./backend/src/mtip/db/schema.py
./backend/src/mtip/db/seed.py
./backend/src/mtip/db/session.py
./backend/src/mtip/deployment
./backend/src/mtip/deployment/__init__.py
./backend/src/mtip/deployment/readiness.py
./backend/src/mtip/deployment/reliability.py
./backend/src/mtip/deployment/store.py
./backend/src/mtip/deployment/types.py
./backend/src/mtip/events
./backend/src/mtip/events/bus.py
./backend/src/mtip/events/envelope.py
./backend/src/mtip/events/__init__.py
./backend/src/mtip/events/kafka.py
./backend/src/mtip/events/retry.py
./backend/src/mtip/events/runtime.py
./backend/src/mtip/hre
./backend/src/mtip/hre/backtest.py
./backend/src/mtip/hre/coverage.py
./backend/src/mtip/hre/engine.py
./backend/src/mtip/hre/fills.py
./backend/src/mtip/hre/__init__.py
./backend/src/mtip/hre/metrics.py
./backend/src/mtip/hre/paper.py
./backend/src/mtip/hre/persist.py
./backend/src/mtip/hre/replay.py
./backend/src/mtip/hre/series.py
./backend/src/mtip/hre/shadow.py
./backend/src/mtip/hre/signals.py
./backend/src/mtip/hre/types.py
./backend/src/mtip/hre/validation.py
./backend/src/mtip/htis
./backend/src/mtip/htis/addresses.py
./backend/src/mtip/htis/classify.py
./backend/src/mtip/htis/engine.py
./backend/src/mtip/htis/__init__.py
./backend/src/mtip/htis/lots.py
./backend/src/mtip/htis/metrics.py
./backend/src/mtip/htis/parse.py
./backend/src/mtip/htis/persist.py
./backend/src/mtip/htis/reconstruct.py
./backend/src/mtip/htis/types.py
./backend/src/mtip/ingestion
./backend/src/mtip/ingestion/__init__.py
./backend/src/mtip/ingestion/persist.py
./backend/src/mtip/ingestion/pipeline.py
./backend/src/mtip/ingestion/publisher.py
./backend/src/mtip/__init__.py
./backend/src/mtip/integrations
./backend/src/mtip/integrations/grok
./backend/src/mtip/integrations/grok/client.py
./backend/src/mtip/integrations/grok/__init__.py
./backend/src/mtip/integrations/grok/sanitize.py
./backend/src/mtip/integrations/grok/schemas.py
./backend/src/mtip/integrations/__init__.py
./backend/src/mtip/logging.py
./backend/src/mtip/mae
./backend/src/mtip/mae/fallback.py
./backend/src/mtip/mae/__init__.py
./backend/src/mtip/mae/orchestrator.py
./backend/src/mtip/mae/persist.py
./backend/src/mtip/mae/prompts.py
./backend/src/mtip/mae/schemas.py
./backend/src/mtip/mae/types.py
./backend/src/mtip/main.py
./backend/src/mtip/mcie
./backend/src/mtip/mcie/discovery.py
./backend/src/mtip/mcie/engine.py
./backend/src/mtip/mcie/__init__.py
./backend/src/mtip/mcie/inspect.py
./backend/src/mtip/mcie/persist.py
./backend/src/mtip/mcie/screening.py
./backend/src/mtip/mcie/types.py
./backend/src/mtip/mcie/venues.py
./backend/src/mtip/metrics.py
./backend/src/mtip/mle
./backend/src/mtip/mle/adapters
./backend/src/mtip/mle/adapters/base.py
./backend/src/mtip/mle/adapters/evm.py
./backend/src/mtip/mle/adapters/__init__.py
./backend/src/mtip/mle/adapters/registry.py
./backend/src/mtip/mle/adapters/solana.py
./backend/src/mtip/mle/adapters/unsupported.py
./backend/src/mtip/mle/engine.py
./backend/src/mtip/mle/evm_tx.py
./backend/src/mtip/mle/gates.py
./backend/src/mtip/mle/__init__.py
./backend/src/mtip/mle/nonce.py
./backend/src/mtip/mle/persist.py
./backend/src/mtip/mle/reconcile.py
./backend/src/mtip/mle/solana_tx.py
./backend/src/mtip/mle/types.py
./backend/src/mtip/mle/venues.py
./backend/src/mtip/mse
./backend/src/mtip/mse/catalog.py
./backend/src/mtip/mse/comparison.py
./backend/src/mtip/mse/engine.py
./backend/src/mtip/mse/hybrid.py
./backend/src/mtip/mse/independent.py
./backend/src/mtip/mse/indicators.py
./backend/src/mtip/mse/__init__.py
./backend/src/mtip/mse/persist.py
./backend/src/mtip/mse/regime.py
./backend/src/mtip/mse/scoring.py
./backend/src/mtip/mse/smart_money.py
./backend/src/mtip/mse/types.py
./backend/src/mtip/providers
./backend/src/mtip/providers/cache.py
./backend/src/mtip/providers/circuit.py
./backend/src/mtip/providers/errors.py
./backend/src/mtip/providers/http.py
./backend/src/mtip/providers/__init__.py
./backend/src/mtip/providers/integrity.py
./backend/src/mtip/providers/market.py
./backend/src/mtip/providers/rate_limit.py
./backend/src/mtip/providers/rpc.py
./backend/src/mtip/providers/security.py
./backend/src/mtip/rme
./backend/src/mtip/rme/checks.py
./backend/src/mtip/rme/engine.py
./backend/src/mtip/rme/exposure.py
./backend/src/mtip/rme/__init__.py
./backend/src/mtip/rme/limits.py
./backend/src/mtip/rme/persist.py
./backend/src/mtip/rme/sizing.py
./backend/src/mtip/rme/types.py
./backend/src/mtip/security
./backend/src/mtip/security/audit.py
./backend/src/mtip/security/crypto.py
./backend/src/mtip/security/__init__.py
./backend/src/mtip/security/mfa.py
./backend/src/mtip/security/passwords.py
./backend/src/mtip/security/rate_limit.py
./backend/src/mtip/security/rbac.py
./backend/src/mtip/security/signing.py
./backend/src/mtip/security/tokens.py
./backend/src/mtip/security/totp.py
./backend/src/mtip/signer
./backend/src/mtip/signer/app.py
./backend/src/mtip/signer/engine.py
./backend/src/mtip/signer/__init__.py
./backend/src/mtip/signer/keccak.py
./backend/src/mtip/signer/keystore.py
./backend/src/mtip/signer/primitives.py
./backend/src/mtip/signer/simulation.py
./backend/src/mtip/signer/validate.py
./backend/src/mtip/subsystems
./backend/src/mtip/subsystems/aal
./backend/src/mtip/subsystems/aal/__init__.py
./backend/src/mtip/subsystems/agents
./backend/src/mtip/subsystems/agents/__init__.py
./backend/src/mtip/subsystems/hre
./backend/src/mtip/subsystems/hre/__init__.py
./backend/src/mtip/subsystems/htis
./backend/src/mtip/subsystems/htis/__init__.py
./backend/src/mtip/subsystems/__init__.py
./backend/src/mtip/subsystems/mcie
./backend/src/mtip/subsystems/mcie/__init__.py
./backend/src/mtip/subsystems/mle
./backend/src/mtip/subsystems/mle/__init__.py
./backend/src/mtip/subsystems/mse
./backend/src/mtip/subsystems/mse/__init__.py
./backend/src/mtip/subsystems/rme
./backend/src/mtip/subsystems/rme/__init__.py
./backend/src/mtip/subsystems/tae
./backend/src/mtip/subsystems/tae/__init__.py
./backend/src/mtip/subsystems/wie
./backend/src/mtip/subsystems/wie/__init__.py
./backend/src/mtip/tae
./backend/src/mtip/tae/engine.py
./backend/src/mtip/tae/__init__.py
./backend/src/mtip/tae/metrics.py
./backend/src/mtip/tae/persist.py
./backend/src/mtip/tae/types.py
./backend/src/mtip/validation
./backend/src/mtip/validation/__init__.py
./backend/src/mtip/validation/paper.py
./backend/src/mtip/wie
./backend/src/mtip/wie/cluster.py
./backend/src/mtip/wie/engine.py
./backend/src/mtip/wie/funding.py
./backend/src/mtip/wie/graph.py
./backend/src/mtip/wie/__init__.py
./backend/src/mtip/wie/parse.py
./backend/src/mtip/wie/persist.py
./backend/src/mtip/wie/reputation.py
./backend/src/mtip/wie/types.py
./backend/src/mtip/workers
./backend/src/mtip/workers/aal.py
./backend/src/mtip/workers/deployment.py
./backend/src/mtip/workers/hre.py
./backend/src/mtip/workers/htis.py
./backend/src/mtip/workers/ingestion.py
./backend/src/mtip/workers/__init__.py
./backend/src/mtip/workers/mae.py
./backend/src/mtip/workers/mcie.py
./backend/src/mtip/workers/mle.py
./backend/src/mtip/workers/mse.py
./backend/src/mtip/workers/rme.py
./backend/src/mtip/workers/signer.py
./backend/src/mtip/workers/tae.py
./backend/src/mtip/workers/wie.py
./backend/tests
./backend/tests/conftest.py
./backend/tests/test_aal.py
./backend/tests/test_adapters.py
./backend/tests/test_api_unit.py
./backend/tests/test_audit.py
./backend/tests/test_config.py
./backend/tests/test_dashboard.py
./backend/tests/test_e2e_phase14.py
./backend/tests/test_events.py
./backend/tests/test_hre.py
./backend/tests/test_htis_persist.py
./backend/tests/test_htis.py
./backend/tests/test_ingestion.py
./backend/tests/test_integration.py
./backend/tests/test_live_providers.py
./backend/tests/test_mae.py
./backend/tests/test_mcie_persist.py
./backend/tests/test_mcie.py
./backend/tests/test_mle.py
./backend/tests/test_mse.py
./backend/tests/test_paper_stops.py
./backend/tests/test_persist.py
./backend/tests/test_phase15.py
./backend/tests/test_providers.py
./backend/tests/test_restart_persistence.py
./backend/tests/test_rme.py
./backend/tests/test_schema.py
./backend/tests/test_security.py
./backend/tests/test_signer.py
./backend/tests/test_tae.py
./backend/tests/test_totp.py
./backend/tests/test_wie_persist.py
./backend/tests/test_wie.py
./docker-compose.prod.yml
./docker-compose.yml
./.dockerignore
./docs
./docs/architecture.md
./docs/deployment
./docs/deployment/production-deployment-runbook.md
./docs/specs
./docs/specs/mtip-grok-ai-integration.txt
./docs/specs/mtip-master-build-prompt.txt
./docs/verification
./docs/verification/final-platform-acceptance-report.md
./docs/verification/phase-11-15-verification-report.md
./docs/verification/phase-14-e2e-paper-validation-report.md
./docs/verification/phase-1-5-verification-report.md
./docs/verification/phase-6-10-verification-report.md
./.env.example
./.env.production.example
./frontend
./frontend/Dockerfile
./frontend/.dockerignore
./frontend/e2e
./frontend/e2e/phase14.spec.mjs
./frontend/e2e/phase15.spec.mjs
./frontend/eslint.config.mjs
./frontend/next.config.ts
./frontend/next-env.d.ts
./frontend/package.json
./frontend/package-lock.json
./frontend/playwright.config.mjs
./frontend/postcss.config.mjs
./frontend/public
./frontend/public/favicon.svg
./frontend/public/.gitkeep
./frontend/src
./frontend/src/app
./frontend/src/app/api
./frontend/src/app/api/health
./frontend/src/app/api/health/route.ts
./frontend/src/app/globals.css
./frontend/src/app/layout.tsx
./frontend/src/app/not-found.tsx
./frontend/src/app/page.tsx
./frontend/src/app/pairs
./frontend/src/app/pairs/[address]
./frontend/src/app/pairs/[address]/page.tsx
./frontend/src/app/[slug]
./frontend/src/app/[slug]/page.tsx
./frontend/src/app/tokens
./frontend/src/app/tokens/[address]
./frontend/src/app/tokens/[address]/page.tsx
./frontend/src/app/wallets
./frontend/src/app/wallets/[address]
./frontend/src/app/wallets/[address]/page.tsx
./frontend/src/components
./frontend/src/components/AlertsCenter.tsx
./frontend/src/components/AuditLog.tsx
./frontend/src/components/EmptyState.tsx
./frontend/src/components/HreControls.tsx
./frontend/src/components/LiveReadinessGate.tsx
./frontend/src/components/LiveStatusBar.tsx
./frontend/src/components/RelationshipGraph.tsx
./frontend/src/components/RiskControls.tsx
./frontend/src/components/SecurityPanel.tsx
./frontend/src/components/StatusPill.tsx
./frontend/src/components/SystemConfig.tsx
./frontend/src/components/SystemHealth.tsx
./frontend/src/components/TerminalShell.tsx
./frontend/src/lib
./frontend/src/lib/api.ts
./frontend/src/lib/nav.ts
./frontend/tailwind.config.ts
./frontend/test-results
./frontend/test-results/.last-run.json
./frontend/tests
./frontend/tests/nav.test.mjs
./frontend/tsconfig.json
./frontend/tsconfig.tsbuildinfo
./.gitignore
./infra
./Makefile
./README.md
./scripts
./scripts/verify.sh
```

## 3. After directory tree

The after tree excludes `.git`, virtualenvs, `node_modules`, Next.js build output, and test caches.

```
.
./backend
./backend/alembic
./backend/alembic/env.py
./backend/alembic.ini
./backend/alembic/__pycache__
./backend/alembic/__pycache__/env.cpython-312.pyc
./backend/alembic/script.py.mako
./backend/alembic/versions
./backend/alembic/versions/0001_phase1_core_schema.py
./backend/alembic/versions/0002_phase2_ingestion.py
./backend/alembic/versions/0003_phase3_mcie.py
./backend/alembic/versions/0004_phase4_htis.py
./backend/alembic/versions/0005_phase5_wie.py
./backend/alembic/versions/0006_phase6_mse.py
./backend/alembic/versions/0007_phase7_mae.py
./backend/alembic/versions/0008_phase8_rme.py
./backend/alembic/versions/0009_phase9_hre.py
./backend/alembic/versions/0010_phase10_mle.py
./backend/alembic/versions/0011_phase11_tae.py
./backend/alembic/versions/0012_phase12_aal.py
./backend/alembic/versions/0013_phase15_deployment.py
./backend/alembic/versions/__pycache__
./backend/alembic/versions/__pycache__/0001_phase1_core_schema.cpython-312.pyc
./backend/alembic/versions/__pycache__/0002_phase2_ingestion.cpython-312.pyc
./backend/alembic/versions/__pycache__/0003_phase3_mcie.cpython-312.pyc
./backend/alembic/versions/__pycache__/0004_phase4_htis.cpython-312.pyc
./backend/alembic/versions/__pycache__/0005_phase5_wie.cpython-312.pyc
./backend/alembic/versions/__pycache__/0006_phase6_mse.cpython-312.pyc
./backend/alembic/versions/__pycache__/0007_phase7_mae.cpython-312.pyc
./backend/alembic/versions/__pycache__/0008_phase8_rme.cpython-312.pyc
./backend/alembic/versions/__pycache__/0009_phase9_hre.cpython-312.pyc
./backend/alembic/versions/__pycache__/0010_phase10_mle.cpython-312.pyc
./backend/alembic/versions/__pycache__/0011_phase11_tae.cpython-312.pyc
./backend/alembic/versions/__pycache__/0012_phase12_aal.cpython-312.pyc
./backend/alembic/versions/__pycache__/0013_phase15_deployment.cpython-312.pyc
./backend/docker-entrypoint.sh
./backend/Dockerfile
./backend/.dockerignore
./backend/pyproject.toml
./backend/README.md
./backend/src
./backend/src/mtip
./backend/src/mtip/aal
./backend/src/mtip/aal/audit.py
./backend/src/mtip/aal/engine.py
./backend/src/mtip/aal/__init__.py
./backend/src/mtip/aal/monitor.py
./backend/src/mtip/aal/persist.py
./backend/src/mtip/aal/__pycache__
./backend/src/mtip/aal/__pycache__/audit.cpython-312.pyc
./backend/src/mtip/aal/__pycache__/engine.cpython-312.pyc
./backend/src/mtip/aal/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/aal/__pycache__/monitor.cpython-312.pyc
./backend/src/mtip/aal/__pycache__/persist.cpython-312.pyc
./backend/src/mtip/aal/__pycache__/reports.cpython-312.pyc
./backend/src/mtip/aal/__pycache__/rules.cpython-312.pyc
./backend/src/mtip/aal/__pycache__/telegram.cpython-312.pyc
./backend/src/mtip/aal/__pycache__/types.cpython-312.pyc
./backend/src/mtip/aal/reports.py
./backend/src/mtip/aal/rules.py
./backend/src/mtip/aal/telegram.py
./backend/src/mtip/aal/types.py
./backend/src/mtip/api
./backend/src/mtip/api/deps.py
./backend/src/mtip/api/__init__.py
./backend/src/mtip/api/middleware.py
./backend/src/mtip/api/__pycache__
./backend/src/mtip/api/__pycache__/deps.cpython-312.pyc
./backend/src/mtip/api/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/api/__pycache__/middleware.cpython-312.pyc
./backend/src/mtip/api/routes
./backend/src/mtip/api/routes/aal.py
./backend/src/mtip/api/routes/auth.py
./backend/src/mtip/api/routes/chains.py
./backend/src/mtip/api/routes/dashboard.py
./backend/src/mtip/api/routes/deployment.py
./backend/src/mtip/api/routes/health.py
./backend/src/mtip/api/routes/hre.py
./backend/src/mtip/api/routes/htis.py
./backend/src/mtip/api/routes/ingestion.py
./backend/src/mtip/api/routes/__init__.py
./backend/src/mtip/api/routes/ledger.py
./backend/src/mtip/api/routes/mae.py
./backend/src/mtip/api/routes/market.py
./backend/src/mtip/api/routes/mcie.py
./backend/src/mtip/api/routes/mle.py
./backend/src/mtip/api/routes/mse.py
./backend/src/mtip/api/routes/__pycache__
./backend/src/mtip/api/routes/__pycache__/aal.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/auth.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/chains.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/dashboard.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/deployment.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/health.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/hre.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/htis.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/ingestion.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/ledger.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/mae.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/market.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/mcie.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/mle.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/mse.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/rme.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/security.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/system.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/tae.cpython-312.pyc
./backend/src/mtip/api/routes/__pycache__/wie.cpython-312.pyc
./backend/src/mtip/api/routes/rme.py
./backend/src/mtip/api/routes/security.py
./backend/src/mtip/api/routes/system.py
./backend/src/mtip/api/routes/tae.py
./backend/src/mtip/api/routes/wie.py
./backend/src/mtip/cache
./backend/src/mtip/cache/__init__.py
./backend/src/mtip/cache/__pycache__
./backend/src/mtip/cache/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/cache/__pycache__/redis.cpython-312.pyc
./backend/src/mtip/cache/redis.py
./backend/src/mtip/chains
./backend/src/mtip/chains/base.py
./backend/src/mtip/chains/evm
./backend/src/mtip/chains/evm/adapter.py
./backend/src/mtip/chains/evm/codec.py
./backend/src/mtip/chains/evm/__init__.py
./backend/src/mtip/chains/evm/__pycache__
./backend/src/mtip/chains/evm/__pycache__/adapter.cpython-312.pyc
./backend/src/mtip/chains/evm/__pycache__/codec.cpython-312.pyc
./backend/src/mtip/chains/evm/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/chains/factory.py
./backend/src/mtip/chains/__init__.py
./backend/src/mtip/chains/nonevm
./backend/src/mtip/chains/nonevm/aptos.py
./backend/src/mtip/chains/nonevm/__init__.py
./backend/src/mtip/chains/nonevm/__pycache__
./backend/src/mtip/chains/nonevm/__pycache__/aptos.cpython-312.pyc
./backend/src/mtip/chains/nonevm/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/chains/nonevm/__pycache__/sui.cpython-312.pyc
./backend/src/mtip/chains/nonevm/__pycache__/ton.cpython-312.pyc
./backend/src/mtip/chains/nonevm/__pycache__/tron.cpython-312.pyc
./backend/src/mtip/chains/nonevm/sui.py
./backend/src/mtip/chains/nonevm/ton.py
./backend/src/mtip/chains/nonevm/tron.py
./backend/src/mtip/chains/__pycache__
./backend/src/mtip/chains/__pycache__/base.cpython-312.pyc
./backend/src/mtip/chains/__pycache__/factory.cpython-312.pyc
./backend/src/mtip/chains/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/chains/__pycache__/registry.cpython-312.pyc
./backend/src/mtip/chains/registry.py
./backend/src/mtip/chains/solana
./backend/src/mtip/chains/solana/adapter.py
./backend/src/mtip/chains/solana/__init__.py
./backend/src/mtip/chains/solana/__pycache__
./backend/src/mtip/chains/solana/__pycache__/adapter.cpython-312.pyc
./backend/src/mtip/chains/solana/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/config.py
./backend/src/mtip/core
./backend/src/mtip/core/errors.py
./backend/src/mtip/core/ids.py
./backend/src/mtip/core/__init__.py
./backend/src/mtip/core/__pycache__
./backend/src/mtip/core/__pycache__/errors.cpython-312.pyc
./backend/src/mtip/core/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/core/__pycache__/subsystems.cpython-312.pyc
./backend/src/mtip/core/__pycache__/time.cpython-312.pyc
./backend/src/mtip/core/subsystems.py
./backend/src/mtip/core/time.py
./backend/src/mtip/dashboard
./backend/src/mtip/dashboard/chains.py
./backend/src/mtip/dashboard/config.py
./backend/src/mtip/dashboard/__init__.py
./backend/src/mtip/dashboard/market.py
./backend/src/mtip/dashboard/__pycache__
./backend/src/mtip/dashboard/__pycache__/chains.cpython-312.pyc
./backend/src/mtip/dashboard/__pycache__/config.cpython-312.pyc
./backend/src/mtip/dashboard/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/dashboard/__pycache__/market.cpython-312.pyc
./backend/src/mtip/dashboard/__pycache__/snapshot.cpython-312.pyc
./backend/src/mtip/dashboard/snapshot.py
./backend/src/mtip/db
./backend/src/mtip/db/base.py
./backend/src/mtip/db/bootstrap.py
./backend/src/mtip/db/__init__.py
./backend/src/mtip/db/models
./backend/src/mtip/db/models/agents.py
./backend/src/mtip/db/models/alerts.py
./backend/src/mtip/db/models/analytics.py
./backend/src/mtip/db/models/audit.py
./backend/src/mtip/db/models/chains.py
./backend/src/mtip/db/models/deployment.py
./backend/src/mtip/db/models/execution.py
./backend/src/mtip/db/models/htis.py
./backend/src/mtip/db/models/identity.py
./backend/src/mtip/db/models/infra.py
./backend/src/mtip/db/models/ingestion.py
./backend/src/mtip/db/models/__init__.py
./backend/src/mtip/db/models/market.py
./backend/src/mtip/db/models/mcie.py
./backend/src/mtip/db/models/mse.py
./backend/src/mtip/db/models/__pycache__
./backend/src/mtip/db/models/__pycache__/agents.cpython-312.pyc
./backend/src/mtip/db/models/__pycache__/alerts.cpython-312.pyc
./backend/src/mtip/db/models/__pycache__/analytics.cpython-312.pyc
./backend/src/mtip/db/models/__pycache__/audit.cpython-312.pyc
./backend/src/mtip/db/models/__pycache__/chains.cpython-312.pyc
./backend/src/mtip/db/models/__pycache__/deployment.cpython-312.pyc
./backend/src/mtip/db/models/__pycache__/execution.cpython-312.pyc
./backend/src/mtip/db/models/__pycache__/htis.cpython-312.pyc
./backend/src/mtip/db/models/__pycache__/identity.cpython-312.pyc
./backend/src/mtip/db/models/__pycache__/infra.cpython-312.pyc
./backend/src/mtip/db/models/__pycache__/ingestion.cpython-312.pyc
./backend/src/mtip/db/models/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/db/models/__pycache__/market.cpython-312.pyc
./backend/src/mtip/db/models/__pycache__/mcie.cpython-312.pyc
./backend/src/mtip/db/models/__pycache__/mse.cpython-312.pyc
./backend/src/mtip/db/models/__pycache__/research.cpython-312.pyc
./backend/src/mtip/db/models/__pycache__/risk.cpython-312.pyc
./backend/src/mtip/db/models/__pycache__/trading.cpython-312.pyc
./backend/src/mtip/db/models/__pycache__/wallets.cpython-312.pyc
./backend/src/mtip/db/models/__pycache__/wie.cpython-312.pyc
./backend/src/mtip/db/models/research.py
./backend/src/mtip/db/models/risk.py
./backend/src/mtip/db/models/trading.py
./backend/src/mtip/db/models/wallets.py
./backend/src/mtip/db/models/wie.py
./backend/src/mtip/db/__pycache__
./backend/src/mtip/db/__pycache__/base.cpython-312.pyc
./backend/src/mtip/db/__pycache__/bootstrap.cpython-312.pyc
./backend/src/mtip/db/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/db/__pycache__/schema.cpython-312.pyc
./backend/src/mtip/db/__pycache__/seed.cpython-312.pyc
./backend/src/mtip/db/__pycache__/session.cpython-312.pyc
./backend/src/mtip/db/schema.py
./backend/src/mtip/db/seed.py
./backend/src/mtip/db/session.py
./backend/src/mtip/deployment
./backend/src/mtip/deployment/__init__.py
./backend/src/mtip/deployment/__pycache__
./backend/src/mtip/deployment/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/deployment/__pycache__/readiness.cpython-312.pyc
./backend/src/mtip/deployment/__pycache__/reliability.cpython-312.pyc
./backend/src/mtip/deployment/__pycache__/store.cpython-312.pyc
./backend/src/mtip/deployment/__pycache__/types.cpython-312.pyc
./backend/src/mtip/deployment/readiness.py
./backend/src/mtip/deployment/reliability.py
./backend/src/mtip/deployment/store.py
./backend/src/mtip/deployment/types.py
./backend/src/mtip.egg-info
./backend/src/mtip.egg-info/dependency_links.txt
./backend/src/mtip.egg-info/PKG-INFO
./backend/src/mtip.egg-info/requires.txt
./backend/src/mtip.egg-info/SOURCES.txt
./backend/src/mtip.egg-info/top_level.txt
./backend/src/mtip/events
./backend/src/mtip/events/bus.py
./backend/src/mtip/events/envelope.py
./backend/src/mtip/events/__init__.py
./backend/src/mtip/events/kafka.py
./backend/src/mtip/events/__pycache__
./backend/src/mtip/events/__pycache__/bus.cpython-312.pyc
./backend/src/mtip/events/__pycache__/envelope.cpython-312.pyc
./backend/src/mtip/events/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/events/__pycache__/kafka.cpython-312.pyc
./backend/src/mtip/events/__pycache__/retry.cpython-312.pyc
./backend/src/mtip/events/__pycache__/runtime.cpython-312.pyc
./backend/src/mtip/events/retry.py
./backend/src/mtip/events/runtime.py
./backend/src/mtip/hre
./backend/src/mtip/hre/backtest.py
./backend/src/mtip/hre/coverage.py
./backend/src/mtip/hre/engine.py
./backend/src/mtip/hre/fills.py
./backend/src/mtip/hre/__init__.py
./backend/src/mtip/hre/metrics.py
./backend/src/mtip/hre/paper.py
./backend/src/mtip/hre/persist.py
./backend/src/mtip/hre/__pycache__
./backend/src/mtip/hre/__pycache__/backtest.cpython-312.pyc
./backend/src/mtip/hre/__pycache__/coverage.cpython-312.pyc
./backend/src/mtip/hre/__pycache__/engine.cpython-312.pyc
./backend/src/mtip/hre/__pycache__/fills.cpython-312.pyc
./backend/src/mtip/hre/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/hre/__pycache__/metrics.cpython-312.pyc
./backend/src/mtip/hre/__pycache__/paper.cpython-312.pyc
./backend/src/mtip/hre/__pycache__/persist.cpython-312.pyc
./backend/src/mtip/hre/__pycache__/replay.cpython-312.pyc
./backend/src/mtip/hre/__pycache__/series.cpython-312.pyc
./backend/src/mtip/hre/__pycache__/shadow.cpython-312.pyc
./backend/src/mtip/hre/__pycache__/signals.cpython-312.pyc
./backend/src/mtip/hre/__pycache__/types.cpython-312.pyc
./backend/src/mtip/hre/__pycache__/validation.cpython-312.pyc
./backend/src/mtip/hre/replay.py
./backend/src/mtip/hre/series.py
./backend/src/mtip/hre/shadow.py
./backend/src/mtip/hre/signals.py
./backend/src/mtip/hre/types.py
./backend/src/mtip/hre/validation.py
./backend/src/mtip/htis
./backend/src/mtip/htis/addresses.py
./backend/src/mtip/htis/classify.py
./backend/src/mtip/htis/engine.py
./backend/src/mtip/htis/__init__.py
./backend/src/mtip/htis/lots.py
./backend/src/mtip/htis/metrics.py
./backend/src/mtip/htis/parse.py
./backend/src/mtip/htis/persist.py
./backend/src/mtip/htis/__pycache__
./backend/src/mtip/htis/__pycache__/addresses.cpython-312.pyc
./backend/src/mtip/htis/__pycache__/classify.cpython-312.pyc
./backend/src/mtip/htis/__pycache__/engine.cpython-312.pyc
./backend/src/mtip/htis/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/htis/__pycache__/lots.cpython-312.pyc
./backend/src/mtip/htis/__pycache__/metrics.cpython-312.pyc
./backend/src/mtip/htis/__pycache__/parse.cpython-312.pyc
./backend/src/mtip/htis/__pycache__/persist.cpython-312.pyc
./backend/src/mtip/htis/__pycache__/reconstruct.cpython-312.pyc
./backend/src/mtip/htis/__pycache__/types.cpython-312.pyc
./backend/src/mtip/htis/reconstruct.py
./backend/src/mtip/htis/types.py
./backend/src/mtip/ingestion
./backend/src/mtip/ingestion/__init__.py
./backend/src/mtip/ingestion/persist.py
./backend/src/mtip/ingestion/pipeline.py
./backend/src/mtip/ingestion/publisher.py
./backend/src/mtip/ingestion/__pycache__
./backend/src/mtip/ingestion/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/ingestion/__pycache__/persist.cpython-312.pyc
./backend/src/mtip/ingestion/__pycache__/pipeline.cpython-312.pyc
./backend/src/mtip/ingestion/__pycache__/publisher.cpython-312.pyc
./backend/src/mtip/__init__.py
./backend/src/mtip/integrations
./backend/src/mtip/integrations/grok
./backend/src/mtip/integrations/grok/client.py
./backend/src/mtip/integrations/grok/__init__.py
./backend/src/mtip/integrations/grok/__pycache__
./backend/src/mtip/integrations/grok/__pycache__/client.cpython-312.pyc
./backend/src/mtip/integrations/grok/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/integrations/grok/__pycache__/sanitize.cpython-312.pyc
./backend/src/mtip/integrations/grok/__pycache__/schemas.cpython-312.pyc
./backend/src/mtip/integrations/grok/sanitize.py
./backend/src/mtip/integrations/grok/schemas.py
./backend/src/mtip/integrations/__init__.py
./backend/src/mtip/integrations/__pycache__
./backend/src/mtip/integrations/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/logging.py
./backend/src/mtip/mae
./backend/src/mtip/mae/fallback.py
./backend/src/mtip/mae/__init__.py
./backend/src/mtip/mae/orchestrator.py
./backend/src/mtip/mae/persist.py
./backend/src/mtip/mae/prompts.py
./backend/src/mtip/mae/__pycache__
./backend/src/mtip/mae/__pycache__/fallback.cpython-312.pyc
./backend/src/mtip/mae/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/mae/__pycache__/orchestrator.cpython-312.pyc
./backend/src/mtip/mae/__pycache__/persist.cpython-312.pyc
./backend/src/mtip/mae/__pycache__/prompts.cpython-312.pyc
./backend/src/mtip/mae/__pycache__/schemas.cpython-312.pyc
./backend/src/mtip/mae/__pycache__/types.cpython-312.pyc
./backend/src/mtip/mae/schemas.py
./backend/src/mtip/mae/types.py
./backend/src/mtip/main.py
./backend/src/mtip/mcie
./backend/src/mtip/mcie/discovery.py
./backend/src/mtip/mcie/engine.py
./backend/src/mtip/mcie/__init__.py
./backend/src/mtip/mcie/inspect.py
./backend/src/mtip/mcie/persist.py
./backend/src/mtip/mcie/__pycache__
./backend/src/mtip/mcie/__pycache__/discovery.cpython-312.pyc
./backend/src/mtip/mcie/__pycache__/engine.cpython-312.pyc
./backend/src/mtip/mcie/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/mcie/__pycache__/inspect.cpython-312.pyc
./backend/src/mtip/mcie/__pycache__/persist.cpython-312.pyc
./backend/src/mtip/mcie/__pycache__/screening.cpython-312.pyc
./backend/src/mtip/mcie/__pycache__/types.cpython-312.pyc
./backend/src/mtip/mcie/__pycache__/venues.cpython-312.pyc
./backend/src/mtip/mcie/screening.py
./backend/src/mtip/mcie/types.py
./backend/src/mtip/mcie/venues.py
./backend/src/mtip/metrics.py
./backend/src/mtip/mle
./backend/src/mtip/mle/adapters
./backend/src/mtip/mle/adapters/base.py
./backend/src/mtip/mle/adapters/evm.py
./backend/src/mtip/mle/adapters/__init__.py
./backend/src/mtip/mle/adapters/__pycache__
./backend/src/mtip/mle/adapters/__pycache__/evm.cpython-312.pyc
./backend/src/mtip/mle/adapters/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/mle/adapters/__pycache__/registry.cpython-312.pyc
./backend/src/mtip/mle/adapters/__pycache__/solana.cpython-312.pyc
./backend/src/mtip/mle/adapters/__pycache__/unsupported.cpython-312.pyc
./backend/src/mtip/mle/adapters/registry.py
./backend/src/mtip/mle/adapters/solana.py
./backend/src/mtip/mle/adapters/unsupported.py
./backend/src/mtip/mle/engine.py
./backend/src/mtip/mle/evm_tx.py
./backend/src/mtip/mle/gates.py
./backend/src/mtip/mle/__init__.py
./backend/src/mtip/mle/nonce.py
./backend/src/mtip/mle/persist.py
./backend/src/mtip/mle/__pycache__
./backend/src/mtip/mle/__pycache__/engine.cpython-312.pyc
./backend/src/mtip/mle/__pycache__/evm_tx.cpython-312.pyc
./backend/src/mtip/mle/__pycache__/gates.cpython-312.pyc
./backend/src/mtip/mle/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/mle/__pycache__/nonce.cpython-312.pyc
./backend/src/mtip/mle/__pycache__/persist.cpython-312.pyc
./backend/src/mtip/mle/__pycache__/reconcile.cpython-312.pyc
./backend/src/mtip/mle/__pycache__/solana_tx.cpython-312.pyc
./backend/src/mtip/mle/__pycache__/types.cpython-312.pyc
./backend/src/mtip/mle/__pycache__/venues.cpython-312.pyc
./backend/src/mtip/mle/reconcile.py
./backend/src/mtip/mle/solana_tx.py
./backend/src/mtip/mle/types.py
./backend/src/mtip/mle/venues.py
./backend/src/mtip/mse
./backend/src/mtip/mse/catalog.py
./backend/src/mtip/mse/comparison.py
./backend/src/mtip/mse/engine.py
./backend/src/mtip/mse/hybrid.py
./backend/src/mtip/mse/independent.py
./backend/src/mtip/mse/indicators.py
./backend/src/mtip/mse/__init__.py
./backend/src/mtip/mse/persist.py
./backend/src/mtip/mse/__pycache__
./backend/src/mtip/mse/__pycache__/catalog.cpython-312.pyc
./backend/src/mtip/mse/__pycache__/comparison.cpython-312.pyc
./backend/src/mtip/mse/__pycache__/hybrid.cpython-312.pyc
./backend/src/mtip/mse/__pycache__/independent.cpython-312.pyc
./backend/src/mtip/mse/__pycache__/indicators.cpython-312.pyc
./backend/src/mtip/mse/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/mse/__pycache__/persist.cpython-312.pyc
./backend/src/mtip/mse/__pycache__/regime.cpython-312.pyc
./backend/src/mtip/mse/__pycache__/scoring.cpython-312.pyc
./backend/src/mtip/mse/__pycache__/smart_money.cpython-312.pyc
./backend/src/mtip/mse/__pycache__/types.cpython-312.pyc
./backend/src/mtip/mse/regime.py
./backend/src/mtip/mse/scoring.py
./backend/src/mtip/mse/smart_money.py
./backend/src/mtip/mse/types.py
./backend/src/mtip/providers
./backend/src/mtip/providers/cache.py
./backend/src/mtip/providers/circuit.py
./backend/src/mtip/providers/errors.py
./backend/src/mtip/providers/http.py
./backend/src/mtip/providers/__init__.py
./backend/src/mtip/providers/integrity.py
./backend/src/mtip/providers/market.py
./backend/src/mtip/providers/__pycache__
./backend/src/mtip/providers/__pycache__/cache.cpython-312.pyc
./backend/src/mtip/providers/__pycache__/circuit.cpython-312.pyc
./backend/src/mtip/providers/__pycache__/errors.cpython-312.pyc
./backend/src/mtip/providers/__pycache__/http.cpython-312.pyc
./backend/src/mtip/providers/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/providers/__pycache__/integrity.cpython-312.pyc
./backend/src/mtip/providers/__pycache__/market.cpython-312.pyc
./backend/src/mtip/providers/__pycache__/rate_limit.cpython-312.pyc
./backend/src/mtip/providers/__pycache__/rpc.cpython-312.pyc
./backend/src/mtip/providers/__pycache__/security.cpython-312.pyc
./backend/src/mtip/providers/rate_limit.py
./backend/src/mtip/providers/rpc.py
./backend/src/mtip/providers/security.py
./backend/src/mtip/__pycache__
./backend/src/mtip/__pycache__/config.cpython-312.pyc
./backend/src/mtip/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/__pycache__/logging.cpython-312.pyc
./backend/src/mtip/__pycache__/main.cpython-312.pyc
./backend/src/mtip/__pycache__/metrics.cpython-312.pyc
./backend/src/mtip/rme
./backend/src/mtip/rme/checks.py
./backend/src/mtip/rme/engine.py
./backend/src/mtip/rme/exposure.py
./backend/src/mtip/rme/__init__.py
./backend/src/mtip/rme/limits.py
./backend/src/mtip/rme/persist.py
./backend/src/mtip/rme/__pycache__
./backend/src/mtip/rme/__pycache__/checks.cpython-312.pyc
./backend/src/mtip/rme/__pycache__/engine.cpython-312.pyc
./backend/src/mtip/rme/__pycache__/exposure.cpython-312.pyc
./backend/src/mtip/rme/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/rme/__pycache__/limits.cpython-312.pyc
./backend/src/mtip/rme/__pycache__/persist.cpython-312.pyc
./backend/src/mtip/rme/__pycache__/sizing.cpython-312.pyc
./backend/src/mtip/rme/__pycache__/types.cpython-312.pyc
./backend/src/mtip/rme/sizing.py
./backend/src/mtip/rme/types.py
./backend/src/mtip/security
./backend/src/mtip/security/audit.py
./backend/src/mtip/security/crypto.py
./backend/src/mtip/security/__init__.py
./backend/src/mtip/security/mfa.py
./backend/src/mtip/security/passwords.py
./backend/src/mtip/security/__pycache__
./backend/src/mtip/security/__pycache__/audit.cpython-312.pyc
./backend/src/mtip/security/__pycache__/crypto.cpython-312.pyc
./backend/src/mtip/security/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/security/__pycache__/mfa.cpython-312.pyc
./backend/src/mtip/security/__pycache__/passwords.cpython-312.pyc
./backend/src/mtip/security/__pycache__/rate_limit.cpython-312.pyc
./backend/src/mtip/security/__pycache__/rbac.cpython-312.pyc
./backend/src/mtip/security/__pycache__/signing.cpython-312.pyc
./backend/src/mtip/security/__pycache__/tokens.cpython-312.pyc
./backend/src/mtip/security/__pycache__/totp.cpython-312.pyc
./backend/src/mtip/security/rate_limit.py
./backend/src/mtip/security/rbac.py
./backend/src/mtip/security/signing.py
./backend/src/mtip/security/tokens.py
./backend/src/mtip/security/totp.py
./backend/src/mtip/signer
./backend/src/mtip/signer/app.py
./backend/src/mtip/signer/engine.py
./backend/src/mtip/signer/__init__.py
./backend/src/mtip/signer/keccak.py
./backend/src/mtip/signer/keystore.py
./backend/src/mtip/signer/primitives.py
./backend/src/mtip/signer/__pycache__
./backend/src/mtip/signer/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/signer/__pycache__/keccak.cpython-312.pyc
./backend/src/mtip/signer/__pycache__/keystore.cpython-312.pyc
./backend/src/mtip/signer/__pycache__/primitives.cpython-312.pyc
./backend/src/mtip/signer/__pycache__/simulation.cpython-312.pyc
./backend/src/mtip/signer/__pycache__/validate.cpython-312.pyc
./backend/src/mtip/signer/simulation.py
./backend/src/mtip/signer/validate.py
./backend/src/mtip/subsystems
./backend/src/mtip/subsystems/aal
./backend/src/mtip/subsystems/aal/__init__.py
./backend/src/mtip/subsystems/agents
./backend/src/mtip/subsystems/agents/__init__.py
./backend/src/mtip/subsystems/agents/__pycache__
./backend/src/mtip/subsystems/agents/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/subsystems/hre
./backend/src/mtip/subsystems/hre/__init__.py
./backend/src/mtip/subsystems/htis
./backend/src/mtip/subsystems/htis/__init__.py
./backend/src/mtip/subsystems/__init__.py
./backend/src/mtip/subsystems/mcie
./backend/src/mtip/subsystems/mcie/__init__.py
./backend/src/mtip/subsystems/mle
./backend/src/mtip/subsystems/mle/__init__.py
./backend/src/mtip/subsystems/mse
./backend/src/mtip/subsystems/mse/__init__.py
./backend/src/mtip/subsystems/__pycache__
./backend/src/mtip/subsystems/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/subsystems/rme
./backend/src/mtip/subsystems/rme/__init__.py
./backend/src/mtip/subsystems/tae
./backend/src/mtip/subsystems/tae/__init__.py
./backend/src/mtip/subsystems/wie
./backend/src/mtip/subsystems/wie/__init__.py
./backend/src/mtip/tae
./backend/src/mtip/tae/engine.py
./backend/src/mtip/tae/__init__.py
./backend/src/mtip/tae/metrics.py
./backend/src/mtip/tae/persist.py
./backend/src/mtip/tae/__pycache__
./backend/src/mtip/tae/__pycache__/engine.cpython-312.pyc
./backend/src/mtip/tae/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/tae/__pycache__/metrics.cpython-312.pyc
./backend/src/mtip/tae/__pycache__/persist.cpython-312.pyc
./backend/src/mtip/tae/__pycache__/types.cpython-312.pyc
./backend/src/mtip/tae/types.py
./backend/src/mtip/validation
./backend/src/mtip/validation/__init__.py
./backend/src/mtip/validation/paper.py
./backend/src/mtip/validation/__pycache__
./backend/src/mtip/validation/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/validation/__pycache__/paper.cpython-312.pyc
./backend/src/mtip/wie
./backend/src/mtip/wie/cluster.py
./backend/src/mtip/wie/engine.py
./backend/src/mtip/wie/funding.py
./backend/src/mtip/wie/graph.py
./backend/src/mtip/wie/__init__.py
./backend/src/mtip/wie/parse.py
./backend/src/mtip/wie/persist.py
./backend/src/mtip/wie/__pycache__
./backend/src/mtip/wie/__pycache__/cluster.cpython-312.pyc
./backend/src/mtip/wie/__pycache__/funding.cpython-312.pyc
./backend/src/mtip/wie/__pycache__/graph.cpython-312.pyc
./backend/src/mtip/wie/__pycache__/__init__.cpython-312.pyc
./backend/src/mtip/wie/__pycache__/parse.cpython-312.pyc
./backend/src/mtip/wie/__pycache__/persist.cpython-312.pyc
./backend/src/mtip/wie/__pycache__/reputation.cpython-312.pyc
./backend/src/mtip/wie/__pycache__/types.cpython-312.pyc
./backend/src/mtip/wie/reputation.py
./backend/src/mtip/wie/types.py
./backend/src/mtip/workers
./backend/src/mtip/workers/aal.py
./backend/src/mtip/workers/deployment.py
./backend/src/mtip/workers/hre.py
./backend/src/mtip/workers/htis.py
./backend/src/mtip/workers/ingestion.py
./backend/src/mtip/workers/__init__.py
./backend/src/mtip/workers/mae.py
./backend/src/mtip/workers/mcie.py
./backend/src/mtip/workers/mle.py
./backend/src/mtip/workers/mse.py
./backend/src/mtip/workers/rme.py
./backend/src/mtip/workers/signer.py
./backend/src/mtip/workers/tae.py
./backend/src/mtip/workers/wie.py
./backend/tests
./backend/tests/conftest.py
./backend/tests/__pycache__
./backend/tests/__pycache__/conftest.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_aal.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_adapters.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_api_unit.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_audit.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_config.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_dashboard.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_e2e_phase14.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_events.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_hre.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_htis.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_htis_persist.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_ingestion.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_integration.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_live_providers.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_mae.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_mcie.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_mcie_persist.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_mle.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_mse.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_paper_stops.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_persist.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_phase15.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_providers.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_restart_persistence.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_rme.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_schema.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_security.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_signer.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_tae.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_totp.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_wie.cpython-312-pytest-9.2.0.pyc
./backend/tests/__pycache__/test_wie_persist.cpython-312-pytest-9.2.0.pyc
./backend/tests/test_aal.py
./backend/tests/test_adapters.py
./backend/tests/test_api_unit.py
./backend/tests/test_audit.py
./backend/tests/test_config.py
./backend/tests/test_dashboard.py
./backend/tests/test_e2e_phase14.py
./backend/tests/test_events.py
./backend/tests/test_hre.py
./backend/tests/test_htis_persist.py
./backend/tests/test_htis.py
./backend/tests/test_ingestion.py
./backend/tests/test_integration.py
./backend/tests/test_live_providers.py
./backend/tests/test_mae.py
./backend/tests/test_mcie_persist.py
./backend/tests/test_mcie.py
./backend/tests/test_mle.py
./backend/tests/test_mse.py
./backend/tests/test_paper_stops.py
./backend/tests/test_persist.py
./backend/tests/test_phase15.py
./backend/tests/test_providers.py
./backend/tests/test_restart_persistence.py
./backend/tests/test_rme.py
./backend/tests/test_schema.py
./backend/tests/test_security.py
./backend/tests/test_signer.py
./backend/tests/test_tae.py
./backend/tests/test_totp.py
./backend/tests/test_wie_persist.py
./backend/tests/test_wie.py
./CHANGELOG.md
./CODE_OF_CONDUCT.md
./CONTRIBUTING.md
./docker-compose.prod.yml
./docker-compose.yml
./.dockerignore
./docs
./docs/agents
./docs/agents/AGENT_CATALOG.md
./docs/agents/AGENT_HANDOFFS.md
./docs/agents/DECISION_PROVENANCE.md
./docs/agents/FAILURE_RECOVERY.md
./docs/agents/ORCHESTRATION.md
./docs/api
./docs/api/API_AUTHENTICATION.md
./docs/api/API_REFERENCE.md
./docs/api/ERROR_CODES.md
./docs/architecture
./docs/architecture/AGENT_ARCHITECTURE.md
./docs/architecture/COMPONENT_ARCHITECTURE.md
./docs/architecture/DATA_FLOW.md
./docs/architecture/EXECUTION_ARCHITECTURE.md
./docs/architecture.md
./docs/architecture/SECURITY_ARCHITECTURE.md
./docs/architecture/SYSTEM_ARCHITECTURE.md
./docs/audits
./docs/blockchain
./docs/blockchain/CHAIN_ADAPTERS.md
./docs/blockchain/DATA_INGESTION.md
./docs/blockchain/RPC_CONFIGURATION.md
./docs/blockchain/TOKEN_SECURITY.md
./docs/blockchain/TRANSACTION_LIFECYCLE.md
./docs/database
./docs/database/BACKUP_AND_RECOVERY.md
./docs/database/DATABASE_SCHEMA.md
./docs/database/DATA_DICTIONARY.md
./docs/database/MIGRATIONS.md
./docs/deployment
./docs/deployment/production-deployment-runbook.md
./docs/operations
./docs/operations/DEPLOYMENT.md
./docs/operations/DISASTER_RECOVERY.md
./docs/operations/EMERGENCY_SUSPENSION.md
./docs/operations/ENVIRONMENT_VARIABLES.md
./docs/operations/INCIDENT_RESPONSE.md
./docs/operations/MONITORING.md
./docs/specs
./docs/specs/mtip-grok-ai-integration.txt
./docs/specs/mtip-master-build-prompt.txt
./docs/testing
./docs/testing/TESTING_GUIDE.md
./docs/trading
./docs/trading/BACKTESTING.md
./docs/trading/OPPORTUNITY_SCORING.md
./docs/trading/PAPER_TRADING.md
./docs/trading/PNL_ACCOUNTING.md
./docs/trading/POSITION_MANAGEMENT.md
./docs/trading/RISK_GOVERNANCE.md
./docs/trading/WALLET_CLUSTERING.md
./docs/trading/WALLET_INTELLIGENCE.md
./docs/verification
./docs/verification/final-platform-acceptance-report.md
./docs/verification/phase-11-15-verification-report.md
./docs/verification/phase-14-e2e-paper-validation-report.md
./docs/verification/phase-1-5-verification-report.md
./docs/verification/phase-6-10-verification-report.md
./.editorconfig
./.env.example
./.env.production.example
./frontend
./frontend/Dockerfile
./frontend/.dockerignore
./frontend/e2e
./frontend/e2e/phase14.spec.mjs
./frontend/e2e/phase15.spec.mjs
./frontend/eslint.config.mjs
./frontend/next.config.ts
./frontend/next-env.d.ts
./frontend/package.json
./frontend/package-lock.json
./frontend/playwright.config.mjs
./frontend/postcss.config.mjs
./frontend/public
./frontend/public/favicon.svg
./frontend/public/.gitkeep
./frontend/src
./frontend/src/app
./frontend/src/app/api
./frontend/src/app/api/health
./frontend/src/app/api/health/route.ts
./frontend/src/app/globals.css
./frontend/src/app/layout.tsx
./frontend/src/app/not-found.tsx
./frontend/src/app/page.tsx
./frontend/src/app/pairs
./frontend/src/app/pairs/[address]
./frontend/src/app/pairs/[address]/page.tsx
./frontend/src/app/[slug]
./frontend/src/app/[slug]/page.tsx
./frontend/src/app/tokens
./frontend/src/app/tokens/[address]
./frontend/src/app/tokens/[address]/page.tsx
./frontend/src/app/wallets
./frontend/src/app/wallets/[address]
./frontend/src/app/wallets/[address]/page.tsx
./frontend/src/components
./frontend/src/components/AlertsCenter.tsx
./frontend/src/components/AuditLog.tsx
./frontend/src/components/EmptyState.tsx
./frontend/src/components/HreControls.tsx
./frontend/src/components/LiveReadinessGate.tsx
./frontend/src/components/LiveStatusBar.tsx
./frontend/src/components/RelationshipGraph.tsx
./frontend/src/components/RiskControls.tsx
./frontend/src/components/SecurityPanel.tsx
./frontend/src/components/StatusPill.tsx
./frontend/src/components/SystemConfig.tsx
./frontend/src/components/SystemHealth.tsx
./frontend/src/components/TerminalShell.tsx
./frontend/src/lib
./frontend/src/lib/api.ts
./frontend/src/lib/nav.ts
./frontend/tailwind.config.ts
./frontend/tests
./frontend/tests/nav.test.mjs
./frontend/tsconfig.json
./frontend/tsconfig.tsbuildinfo
./.gitattributes
./.github
./.github/dependabot.yml
./.github/ISSUE_TEMPLATE
./.github/ISSUE_TEMPLATE/bug_report.md
./.github/ISSUE_TEMPLATE/feature_request.md
./.github/PULL_REQUEST_TEMPLATE.md
./.github/workflows
./.github/workflows/ci.yml
./.gitignore
./LICENSE
./Makefile
./README.md
./scripts
./scripts/check_markdown_links.py
./scripts/dependency_scan.py
./scripts/secret_scan.py
./scripts/verify.sh
./SECURITY.md
```

## 4. File changes

### Removed

- Empty untracked directory `infra/`

No tracked source, migration, Compose, or test files were removed.

### Moved or renamed

None.

### Created

Root governance and engineering files:

- `.editorconfig`
- `.gitattributes`
- `CONTRIBUTING.md`
- `CODE_OF_CONDUCT.md`
- `SECURITY.md`
- `CHANGELOG.md`
- `LICENSE` (MIT; the repository had no prior license file)

GitHub automation and templates:

- `.github/workflows/ci.yml`
- `.github/dependabot.yml`
- `.github/PULL_REQUEST_TEMPLATE.md`
- `.github/ISSUE_TEMPLATE/bug_report.md`
- `.github/ISSUE_TEMPLATE/feature_request.md`

Documentation:

- `docs/architecture/SYSTEM_ARCHITECTURE.md`
- `docs/architecture/COMPONENT_ARCHITECTURE.md`
- `docs/architecture/DATA_FLOW.md`
- `docs/architecture/AGENT_ARCHITECTURE.md`
- `docs/architecture/EXECUTION_ARCHITECTURE.md`
- `docs/architecture/SECURITY_ARCHITECTURE.md`
- `docs/blockchain/CHAIN_ADAPTERS.md`
- `docs/blockchain/DATA_INGESTION.md`
- `docs/blockchain/TRANSACTION_LIFECYCLE.md`
- `docs/blockchain/TOKEN_SECURITY.md`
- `docs/blockchain/RPC_CONFIGURATION.md`
- `docs/agents/AGENT_CATALOG.md`
- `docs/agents/AGENT_HANDOFFS.md`
- `docs/agents/ORCHESTRATION.md`
- `docs/agents/FAILURE_RECOVERY.md`
- `docs/agents/DECISION_PROVENANCE.md`
- `docs/trading/WALLET_INTELLIGENCE.md`
- `docs/trading/WALLET_CLUSTERING.md`
- `docs/trading/OPPORTUNITY_SCORING.md`
- `docs/trading/BACKTESTING.md`
- `docs/trading/PAPER_TRADING.md`
- `docs/trading/POSITION_MANAGEMENT.md`
- `docs/trading/PNL_ACCOUNTING.md`
- `docs/trading/RISK_GOVERNANCE.md`
- `docs/api/API_REFERENCE.md`
- `docs/api/API_AUTHENTICATION.md`
- `docs/api/ERROR_CODES.md`
- `docs/database/DATABASE_SCHEMA.md`
- `docs/database/DATA_DICTIONARY.md`
- `docs/database/MIGRATIONS.md`
- `docs/database/BACKUP_AND_RECOVERY.md`
- `docs/operations/DEPLOYMENT.md`
- `docs/operations/ENVIRONMENT_VARIABLES.md`
- `docs/operations/MONITORING.md`
- `docs/operations/INCIDENT_RESPONSE.md`
- `docs/operations/DISASTER_RECOVERY.md`
- `docs/operations/EMERGENCY_SUSPENSION.md`
- `docs/testing/TESTING_GUIDE.md`
- `docs/audits/REPOSITORY_HYGIENE_AUDIT_REPORT.md`

Scripts:

- `scripts/check_markdown_links.py`
- `scripts/secret_scan.py`
- `scripts/dependency_scan.py`

### Updated

- `README.md` — professional root documentation and honest feature maturity matrix
- `docs/architecture.md` — compatibility overview plus links to the new architecture set
- `backend/README.md` — pointers to the new docs
- `Makefile` — verified dev, DB, migrate, lint, typecheck, test, e2e, build, Docker, link, secret, and dependency targets
- `.gitignore`, `.dockerignore`
- `.env.example` — documented previously omitted Settings fields with safe defaults
- `scripts/verify.sh` — current verification suite
- `frontend/package.json` and `frontend/package-lock.json` — non-breaking ESLint and PostCSS patch bumps

## 5. Structural decisions

- Kept the existing Python/FastAPI + Next.js + Compose layout
- Did not create empty placeholder directories
- Left `docs/specs/`, `docs/verification/`, and `docs/deployment/` in place
- Kept `docs/architecture.md` so existing links continue to resolve

## 6. Documentation honesty

Documentation follows `docs/verification/final-platform-acceptance-report.md`:

- Final acceptance decision remains **NOT YET ACCEPTED — BLOCKED / PARTIAL**
- Live Grok is unconfigured
- Closed-trade backtests remain partial
- Distinct take-profit is not implemented
- Live signing, broadcasting, and on-chain execution remain blocked
- Sui, Aptos, TON, and Tron remain reachability-only
- Paper mode remains the safe default

## 7. Link and secret checks

Internal Markdown link check across `README.md`, `docs/`, and root governance files:

- `checked_links=66`
- `broken_links=0`

Secret scan of tracked and untracked non-ignored files:

- `scanned_files=419`
- `secret_findings=0`
- No private-key blocks, cloud access keys, GitHub tokens, Slack tokens, or live xAI keys were found
- `.env` and `.env.production` are not tracked

## 8. QA verification

| Check | Result |
|---|---|
| `ruff check src tests` | passed |
| `ruff format --check src tests` | passed, 287 files already formatted |
| `mypy src` | passed, 254 source files |
| `pytest -q` | 177 passed, 2 skipped |
| `alembic heads` | single head `0013_phase15_deployment` |
| frontend `npm run lint` | passed |
| frontend `npm run typecheck` | passed |
| frontend `npm run test` | 13 passed |
| frontend `npm run build` | passed |
| Playwright E2E | 12 passed |
| `docker compose config` | passed |
| `docker compose -f docker-compose.prod.yml --env-file .env.production.example config` | passed |
| Documented `/health`, `/ready`, `/docs`, terminal `/` | HTTP 200 |
| Markdown links | 66 checked, 0 broken |
| Secret scan | 419 files scanned, 0 findings |

## 9. Dependency scan

`pip-audit` reported unfixed `orjson==3.13.0` advisories `PYSEC-2026-4403`, `PYSEC-2026-4404`, `PYSEC-2026-4405`, and `PYSEC-2026-4406`. No patched upstream release is available. This hygiene pass did not replace the JSON library, because that would be a runtime behavior change outside a documentation and structure pass.

`npm audit` remaining findings:

- `next` moderate, fix requires Next.js 16
- `postcss` high, nested under Next.js 15; the advertised fix is the same Next.js major upgrade

Non-breaking bumps applied:

- `eslint` `9.17.0` → `^9.39.5`
- `postcss` `8.4.49` → `^8.5.35`

These remaining findings are reported. They are not described as resolved.

## 10. Residual risks

- Live trading remains blocked
- Grok remains unconfigured
- Public RPC rate limits remain an operational constraint
- Unfixed `orjson` advisories remain until a patched release or a planned JSON-library migration
- Next.js 15 still carries a nested PostCSS advisory whose advertised fix is a major Next.js upgrade
