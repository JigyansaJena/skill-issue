import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DATABASE_URL", "sqlite://")  # tests never touch the dev database
os.environ.pop("GROQ_API_KEY", None)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app import db as dbmod  # noqa: E402


@pytest.fixture()
def client(monkeypatch):
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(eng, "connect")
    def _fk(c, _):
        c.execute("PRAGMA foreign_keys=ON")

    Session = sessionmaker(bind=eng, autoflush=False, expire_on_commit=False)
    dbmod.init_db(eng)
    monkeypatch.setattr(dbmod, "engine", eng)
    monkeypatch.setattr(dbmod, "SessionLocal", Session)

    from app.main import app
    from app.db import get_db

    def _get_db():
        s = Session()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _get_db
    with TestClient(app) as c:
        c.Session = Session
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def demo(client):
    r = client.post("/api/import/demo")
    assert r.status_code == 200, r.text
    return r.json()["id"]
