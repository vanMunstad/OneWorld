#!/usr/bin/env bash
# Start de demo zonder Docker: lokale PostgreSQL, migraties, (optioneel) demo laden, API + worker + frontend.
# Gebruik: scripts/start.sh [--demo]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export PGPORT="${PGPORT:-55432}"
export DATABASE_URL="${DATABASE_URL:-postgresql://boer@localhost:$PGPORT/boerderijbrein}"
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install -q -r backend/requirements.txt; }
if [[ "$DATABASE_URL" == *"localhost:$PGPORT"* ]]; then scripts/dev_pg.sh start; fi
[ -f frontend/dist/index.html ] || (cd frontend && npm ci --no-audit --no-fund && npm run build)
cd backend
../.venv/bin/python -m boerderijbrein.cli migrate
if [[ "${1:-}" == "--demo" ]]; then ../.venv/bin/python -m boerderijbrein.cli demo; fi
exec ../.venv/bin/uvicorn boerderijbrein.api:app --host "${HOST:-127.0.0.1}" --port "${PORT:-8000}"
