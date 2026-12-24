#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "== docker compose config =="
docker compose config >/dev/null

echo "== backend lint/typecheck/test =="
cd "$ROOT/backend"
. .venv/bin/activate
ruff check src tests
ruff format --check src tests
mypy src
pytest -q

echo "== frontend lint/typecheck/test/build =="
cd "$ROOT/frontend"
npm run lint
npm run typecheck
npm run test
npm run build

echo "Phase 3 verification passed."
