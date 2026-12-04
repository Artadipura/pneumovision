from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.index import serve_frontend


def _app_with_frontend(directory: Path) -> tuple[FastAPI, bool]:
    app = FastAPI()

    @app.get("/api/ping")
    def ping() -> dict[str, str]:
        return {"pong": "ok"}

    @app.post("/api/submit")
    def submit() -> dict[str, str]:
        return {"submitted": "ok"}

    return app, serve_frontend(app, directory)


def test_serves_index_and_assets_without_shadowing_api(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<!doctype html><title>t</title>", encoding="utf-8")
    (tmp_path / "css").mkdir()
    (tmp_path / "css" / "styles.css").write_text("body{}", encoding="utf-8")
    app, mounted = _app_with_frontend(tmp_path)
    client = TestClient(app)
    assert mounted
    assert client.get("/").text.startswith("<!doctype html>")
    assert client.get("/css/styles.css").headers["content-type"].startswith("text/css")
    assert client.get("/api/ping").json() == {"pong": "ok"}
    assert client.get("/missing.js").status_code == 404
    assert client.get("/api/submit").status_code == 405, "wrong method on an API route must stay 405"


def test_skips_mount_when_directory_is_absent(tmp_path: Path) -> None:
    app, mounted = _app_with_frontend(tmp_path / "absent")
    assert not mounted
    assert TestClient(app).get("/").status_code == 404
