#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "== docker compose config =="
docker compose config >/dev/null
docker compose -f docker-compose.prod.yml --env-file .env.production.example config >/dev/null

echo "== backend lint/typecheck/test =="
cd "$ROOT/backend"
. .venv/bin/activate
ruff check src tests
ruff format --check src tests
mypy src
pytest -q
alembic heads

echo "== frontend lint/typecheck/test/build =="
cd "$ROOT/frontend"
npm run lint
npm run typecheck
npm run test
npm run build

echo "== markdown links and secret scan =="
cd "$ROOT"
python3 scripts/check_markdown_links.py
python3 scripts/secret_scan.py

echo "Repository verification passed."
