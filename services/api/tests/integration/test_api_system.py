import time

import pytest
from fastapi.testclient import TestClient

from app.jobs import queue
from app.main import create_app
from app.worker import run_once

pytestmark = pytest.mark.integration


@pytest.fixture
def client(session):
    return TestClient(create_app())


def test_status_reports_real_database_and_pgvector(client):
    body = client.get("/api/system/status").json()
    assert body["database"]["status"] == "ok"
    assert body["pgvector"]["status"] == "ok" and body["pgvector"]["version"]


def test_status_reports_worker_not_running_until_heartbeat(client, session):
    assert client.get("/api/system/status").json()["worker"]["status"] == "not_running"
    queue.heartbeat(session, "test-worker")
    w = client.get("/api/system/status").json()["worker"]
    assert w["status"] == "ok" and w["last_seen_seconds_ago"] < 5


def test_worker_check_roundtrip(client, session):
    jid = client.post("/api/system/worker-check").json()["job_id"]
    assert client.get(f"/api/jobs/{jid}").json()["status"] == "queued"
    assert run_once(session, "w1")
    deadline = time.time() + 5
    while client.get(f"/api/jobs/{jid}").json()["status"] != "succeeded" and time.time() < deadline:
        time.sleep(0.1)
    assert client.get(f"/api/jobs/{jid}").json()["result"]["pong"] is True


def test_unknown_job_returns_404_in_uzbek(client):
    r = client.get("/api/jobs/999999")
    assert r.status_code == 404 and r.json()["detail"] == "Vazifa topilmadi"
