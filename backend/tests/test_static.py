"""Single-service deployment: SPA fallback, static files, API 404s, no path traversal."""
import importlib


def test_spa_serving(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>app</html>")
    (tmp_path / "favicon.svg").write_text("<svg/>")
    (tmp_path.parent / "secret.txt").write_text("nope")
    monkeypatch.setenv("STATIC_DIR", str(tmp_path))
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    import app.main as main
    main = importlib.reload(main)
    from fastapi.testclient import TestClient
    with TestClient(main.app) as c:
        assert c.get("/p/1/receipts/3").text == "<html>app</html>"
        assert c.get("/favicon.svg").text == "<svg/>"
        assert c.get("/api/does-not-exist").status_code == 404
        assert c.get("/health").json() == {"status": "ok"}
        r = c.get("/..%2fsecret.txt")
        assert "nope" not in r.text
    monkeypatch.delenv("STATIC_DIR")
    importlib.reload(main)
