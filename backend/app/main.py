from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .api.routes import router
from .config import ROOT, settings
from .db import init_db

log = logging.getLogger("skill_issue")
MAX_BODY = 2_500_000

@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    if settings.auto_seed_demo:
        _seed_demo()
    yield


def _seed_demo() -> None:
    """Serverless hosts (e.g. Vercel) give each instance its own throwaway /tmp database.
    Seeding the synthetic demo on startup means every instance serves the same demo profile."""
    from sqlalchemy import select
    from .db import SessionLocal
    from .models import Profile
    from .services import analytics, diagnosis
    from .services.importer import import_demo
    with SessionLocal() as db:
        if db.scalar(select(Profile).where(Profile.origin == "demo")):
            return
        prof = import_demo(db)
        diagnosis.diagnose_all(db, prof.id)
        analytics.recovery(db, prof, regenerate=True)


app = FastAPI(title="skill.issue API", version="1.0.0", lifespan=lifespan,
              description="Evidence-backed competitive programming diagnostics. Everyone says it's a skill issue. We tell you which one.")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["GET", "POST", "DELETE"],
                   allow_headers=["Content-Type"], allow_credentials=False)


@app.middleware("http")
async def limit_body(request: Request, call_next):
    cl = request.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > MAX_BODY:
        return JSONResponse(status_code=413, content={"error": "payload_too_large", "detail": f"max {MAX_BODY} bytes"})
    return await call_next(request)


@app.exception_handler(StarletteHTTPException)
async def http_exc(_: Request, exc: StarletteHTTPException):
    body = exc.detail if isinstance(exc.detail, dict) else {"error": "http_error", "detail": str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content=body)


@app.exception_handler(RequestValidationError)
async def validation_exc(_: Request, exc: RequestValidationError):
    msgs = [f"{'.'.join(str(x) for x in e['loc'][1:])}: {e['msg']}" for e in exc.errors()[:5]]
    return JSONResponse(status_code=422, content={"error": "validation_error", "detail": "; ".join(msgs)})


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    log.exception("unhandled error")  # details stay in server logs, never in the response
    return JSONResponse(status_code=500, content={"error": "internal_error", "detail": "Something went wrong on our side."})


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


app.include_router(router)


# ---- Single-service deployment: serve the built frontend from the same origin (no CORS needed). ----
STATIC_DIR = Path(os.environ.get("STATIC_DIR", ROOT / "frontend" / "dist"))
if (STATIC_DIR / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")
    _static_root = STATIC_DIR.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/") or path in ("health", "docs", "openapi.json", "redoc"):
            return JSONResponse(status_code=404, content={"error": "not_found", "detail": None})
        candidate = (STATIC_DIR / path).resolve()
        if path and candidate.is_file() and _static_root in candidate.parents:
            return FileResponse(candidate)  # favicon etc. (path traversal blocked by the parents check)
        return FileResponse(STATIC_DIR / "index.html")  # client-side routes like /p/1/receipts
