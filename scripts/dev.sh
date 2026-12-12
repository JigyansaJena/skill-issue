#!/usr/bin/env bash
# Start backend (:8000) and frontend (:5173). Ctrl+C stops both.
set -euo pipefail
cd "$(dirname "$0")/.."
backend/.venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 &
API=$!
trap 'kill $API 2>/dev/null' EXIT
cd frontend && npx vite --host 127.0.0.1 --port 5173
