"""Logging hygiene and request ids (app/core/logging.py, app/core/request_id.py)."""

import io
import logging

from fastapi import APIRouter
from fastapi.testclient import TestClient

from app.core.logging import LOG_FORMAT, RedactSecretsFilter, redact, request_id_var, setup_logging
from app.main import create_app


def test_redact_masks_credentials_in_urls_and_headers():
    url = "GET https://api.openalex.org/works?search=x&api_key=SECRET123&mailto=me@uni.uz&per-page=10"
    out = redact(url)
    assert "SECRET123" not in out and "me@uni.uz" not in out
    assert "api_key=***" in out and "mailto=***" in out and "search=x" in out and "per-page=10" in out
    assert redact("Authorization: Bearer abcdefghijklmnop") == "Authorization: Bearer ***"
    # ordinary words are left alone
    assert redact("output_tokens=26 input_tokens=380") == "output_tokens=26 input_tokens=380"


def _capture(logger_name: str, level: int, msg: str, *args) -> str:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    handler.addFilter(RedactSecretsFilter())
    root = logging.getLogger()
    root.addHandler(handler)
    try:
        logging.getLogger(logger_name).log(level, msg, *args)
    finally:
        root.removeHandler(handler)
    return stream.getvalue()


def test_setup_logging_silences_httpx_url_logs_and_redacts(monkeypatch):
    monkeypatch.setattr(logging.getLogger("econoai.test"), "disabled", False)
    setup_logging("INFO")
    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING
    assert logging.getLogger("httpcore").getEffectiveLevel() >= logging.WARNING
    # httpx's own INFO line (full URL with the key) is not emitted at all
    assert _capture("httpx", logging.INFO, 'HTTP Request: GET %s "200"', "https://x/?api_key=K") == ""
    # anything else that carries such a URL is masked, and has the request id field
    token = request_id_var.set("req-12345678")
    try:
        line = _capture("econoai.test", logging.WARNING, "failed %s", "https://x/?api_key=TOPSECRET")
    finally:
        request_id_var.reset(token)
    assert "TOPSECRET" not in line and "api_key=***" in line and "[req-12345678]" in line


def test_every_response_has_a_request_id_and_a_safe_incoming_id_is_kept():
    client = TestClient(create_app())
    r = client.get("/api/health")
    assert r.status_code == 200 and len(r.headers["x-request-id"]) >= 8
    r = client.get("/api/health", headers={"X-Request-ID": "support-ticket-42"})
    assert r.headers["x-request-id"] == "support-ticket-42"
    # unsafe ids (spaces, newlines, too short) are replaced
    r = client.get("/api/health", headers={"X-Request-ID": "bad id"})
    assert r.headers["x-request-id"] != "bad id"


def test_unhandled_error_is_logged_with_request_id_and_user_gets_uzbek_message(caplog, monkeypatch):
    # alembic's fileConfig (integration tests run migrations in-process) disables existing loggers
    monkeypatch.setattr(logging.getLogger("econoai.request"), "disabled", False)
    app = create_app()
    router = APIRouter()

    @router.get("/api/_boom")
    def boom():
        raise RuntimeError("kutilmagan xato")

    app.include_router(router)
    client = TestClient(app, raise_server_exceptions=False)
    with caplog.at_level(logging.ERROR, logger="econoai.request"):
        r = client.get("/api/_boom", headers={"X-Request-ID": "trace-abcdef12"})
    assert r.status_code == 500
    body = r.json()
    assert body["request_id"] == "trace-abcdef12" and "trace-abcdef12" in body["detail"]
    assert "Ichki xatolik" in body["detail"] and "kutilmagan" not in body["detail"]  # no internals leaked
    assert r.headers["x-request-id"] == "trace-abcdef12"
    rec = next(r for r in caplog.records if r.name == "econoai.request")
    assert rec.request_id == "trace-abcdef12" and rec.exc_info and "/api/_boom" in rec.getMessage()


def test_log_lines_from_sync_endpoints_carry_the_request_id(caplog, monkeypatch):
    monkeypatch.setattr(logging.getLogger("econoai.test"), "disabled", False)
    app = create_app()
    router = APIRouter()

    @router.get("/api/_log")
    def log_something():  # sync: runs in the thread pool, the context variable must follow it
        logging.getLogger("econoai.test").warning("ichkarida")
        return {"ok": True}

    app.include_router(router)
    with caplog.at_level(logging.WARNING, logger="econoai.test"):
        r = TestClient(app).get("/api/_log", headers={"X-Request-ID": "sync-req-0001"})
    assert r.status_code == 200
    rec = next(r for r in caplog.records if r.name == "econoai.test")
    assert rec.request_id == "sync-req-0001"
