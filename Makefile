.PHONY: help backend-install frontend-install lint typecheck test test-backend test-frontend \
	compose-config compose-up compose-down migrate verify

help:
	@echo "MTIP Phase 15 commands"
	@echo "  make backend-install   Install backend Python deps"
	@echo "  make frontend-install  Install frontend Node deps"
	@echo "  make lint              Run backend and frontend linters"
	@echo "  make typecheck         Run mypy and tsc"
	@echo "  make test              Run backend and frontend tests"
	@echo "  make compose-config    Validate docker-compose.yml"
	@echo "  make compose-up        Start the local stack"
	@echo "  make migrate           Apply Alembic migrations"
	@echo "  make verify            Run the full Phase 15 verification suite"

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
	cd frontend && npm run test && npm run test:e2e && npm run build

test: test-backend test-frontend

compose-config:
	docker compose config
	docker compose -f docker-compose.prod.yml config

compose-up:
	docker compose up -d --build

compose-down:
	docker compose down

migrate:
	cd backend && . .venv/bin/activate && alembic upgrade head

verify: lint typecheck test compose-config
