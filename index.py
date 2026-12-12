"""Vercel entrypoint: exposes the FastAPI `app` from backend/app/main.py.
Local development does not use this file (see scripts/dev.sh / dev.ps1)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))

from app.main import app  # noqa: E402,F401
