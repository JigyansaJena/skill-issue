#!/usr/bin/env bash
# One-time setup on Linux/macOS: Python venv + backend deps, frontend deps.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-python3}
"$PY" -m venv backend/.venv
backend/.venv/bin/pip install --upgrade pip >/dev/null
backend/.venv/bin/pip install -r backend/requirements.txt
(cd frontend && npm ci)
[ -f .env ] || cp .env.example .env
echo "Setup done. Start with: ./scripts/dev.sh"
