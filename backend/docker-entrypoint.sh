#!/bin/sh
set -eu

echo "Applying database migrations..."
alembic upgrade head

echo "Starting MTIP API..."
exec uvicorn mtip.main:app --host "${MTIP_API_HOST:-0.0.0.0}" --port "${MTIP_API_PORT:-8000}"
