.PHONY: help dev backend-install frontend-install lint typecheck test test-backend \
	test-frontend e2e build migrate db-up db-down docker-up docker-down \
	compose-config compose-up compose-down verify links secrets deps alembic-check

help:
	@echo "MTIP commands"
	@echo "  make dev               Start the local Compose stack"
	@echo "  make backend-install   Install backend Python deps"
	@echo "  make frontend-install  Install frontend Node deps"
	@echo "  make lint              Run backend and frontend linters"
	@echo "  make typecheck         Run mypy and tsc"
	@echo "  make test              Run backend pytest and frontend unit tests"
	@echo "  make e2e               Run Playwright journeys against a running stack"
	@echo "  make build             Build the Next.js production bundle"
	@echo "  make db-up             Start TimescaleDB, Redis, and Redpanda"
	@echo "  make db-down           Stop infrastructure services"
	@echo "  make migrate           Apply Alembic migrations"
	@echo "  make docker-up         Build and start the full local stack"
	@echo "  make docker-down       Stop the local stack"
	@echo "  make compose-config    Validate default and production Compose files"
	@echo "  make alembic-check     Confirm a single Alembic head"
	@echo "  make links             Check internal Markdown links"
	@echo "  make secrets           Scan tracked files for secret-like values"
	@echo "  make deps              Run dependency scans"
	@echo "  make verify            Run the full local verification suite"

dev: docker-up

backend-install:
	cd backend && python3 -m venv .venv && . .venv/bin/activate && pip install -U pip && pip install -e ".[dev]"

frontend-install:
	cd frontend && npm install

lint:
	cd backend && . .venv/bin/activate && ruff check src tests && ruff format --check src tests
	cd frontend && npm run lint

typecheck:
	cd backend && . .venv/bin/activate && mypy src
	cd frontend && npm run typecheck

test-backend:
	cd backend && . .venv/bin/activate && pytest -q

test-frontend:
	cd frontend && npm run test

test: test-backend test-frontend

e2e:
	cd frontend && npm run test:e2e

build:
	cd frontend && npm run build

db-up:
	docker compose up -d postgres redis redpanda

db-down:
	docker compose stop postgres redis redpanda

migrate:
	cd backend && . .venv/bin/activate && alembic upgrade head

docker-up:
	docker compose up -d --build

docker-down:
	docker compose down

compose-up: docker-up

compose-down: docker-down

compose-config:
	docker compose config >/dev/null
	docker compose -f docker-compose.prod.yml --env-file .env.production.example config >/dev/null

alembic-check:
	cd backend && . .venv/bin/activate && alembic heads

links:
	python3 scripts/check_markdown_links.py

secrets:
	python3 scripts/secret_scan.py

deps:
	python3 scripts/dependency_scan.py

verify: lint typecheck test compose-config alembic-check links secrets deps
