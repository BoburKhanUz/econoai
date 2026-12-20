"""Request body size limit and server-mode defaults (app/core/limits.py, app/main.py)."""

from fastapi import APIRouter
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.config import get_settings
from app.main import create_app


class Echo(BaseModel):
    text: str


def app_with_echo():
    app = create_app()
    router = APIRouter()

    @router.post("/api/_echo")
    def echo(body: Echo):
        return {"n": len(body.text)}

    app.include_router(router)
    return app


def test_oversized_json_body_is_refused_with_413(monkeypatch):
    monkeypatch.setenv("REQUEST_MAX_BODY_MB", "1")
    get_settings.cache_clear()
    client = TestClient(app_with_echo())
    assert client.post("/api/_echo", json={"text": "a" * 1000}).json() == {"n": 1000}
    r = client.post("/api/_echo", json={"text": "a" * (1024 * 1024 + 10)})
    assert r.status_code == 413 and "MB" in r.json()["detail"]


def test_chunked_body_without_content_length_is_also_limited(monkeypatch):
    monkeypatch.setenv("REQUEST_MAX_BODY_MB", "1")
    get_settings.cache_clear()
    client = TestClient(app_with_echo())

    def chunks():
        yield b'{"text": "'
        for _ in range(3):
            yield b"a" * (512 * 1024)
        yield b'"}'

    r = client.post("/api/_echo", content=chunks(), headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_upload_endpoints_keep_their_own_limit(monkeypatch):
    """POST /api/documents and /api/datasets stream up to UPLOAD_MAX_MB; the JSON limit does not apply."""
    monkeypatch.setenv("REQUEST_MAX_BODY_MB", "1")
    get_settings.cache_clear()
    client = TestClient(create_app())
    r = client.post("/api/documents", content=b"%PDF-" + b"0" * (2 * 1024 * 1024))
    assert r.status_code == 401  # reached the endpoint (login required), not refused for size


def test_api_docs_are_not_published_on_a_server(monkeypatch):
    monkeypatch.setenv("APP_ENV", "server")
    get_settings.cache_clear()
    client = TestClient(create_app())
    assert client.get("/api/openapi.json").status_code == 404
    assert client.get("/api/docs").status_code == 404
    assert client.get("/api/health").status_code == 200
