import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth.service import create_user
from app.jobs import queue
from app.main import create_app
from app.worker import run_once

pytestmark = pytest.mark.integration


PW = "system-test-parol-1"


@pytest.fixture
def anon(session):
    return TestClient(create_app())


@pytest.fixture
def client(session):
    """worker-check and jobs/{id} are diagnostics for administrators."""
    create_user(session, "sys@uni.uz", PW, role="admin")
    c = TestClient(create_app())
    assert c.post("/api/auth/login", json={"email": "sys@uni.uz", "password": PW}).status_code == 200
    return c


@pytest.fixture
def member(session):
    create_user(session, "talaba@uni.uz", PW)
    c = TestClient(create_app())
    assert c.post("/api/auth/login", json={"email": "talaba@uni.uz", "password": PW}).status_code == 200
    return c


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


def test_job_endpoint_does_not_expose_user_jobs(client, anon, session):
    """Before: any job's result and error (document parsing, deep research) was readable anonymously.
    Now anonymous callers get 401 and signed-in users still see ping jobs only (jobs have no owner column;
    a user's own jobs are read through the owner-checked documents / research endpoints)."""
    jid = queue.enqueue(session, "parse_document", {"document_id": "00000000-0000-0000-0000-000000000000"})
    r = anon.get(f"/api/jobs/{jid}")
    assert r.status_code == 401 and r.json()["detail"] == "Tizimga kiring."
    r = client.get(f"/api/jobs/{jid}")
    assert r.status_code == 404 and r.json()["detail"] == "Vazifa topilmadi"


def test_anonymous_cannot_queue_or_read_worker_checks(anon, client, session):
    r = anon.post("/api/system/worker-check")
    assert r.status_code == 401 and r.json()["detail"] == "Tizimga kiring."
    assert session.execute(text("SELECT count(*) FROM jobs")).scalar() == 0
    jid = client.post("/api/system/worker-check").json()["job_id"]
    assert anon.get(f"/api/jobs/{jid}").status_code == 401
    assert client.get(f"/api/jobs/{jid}").status_code == 200


def test_public_status_hides_connectors_until_login(anon, client):
    assert "connectors" not in anon.get("/api/system/status").json()
    assert "scopus" in client.get("/api/system/status").json()["connectors"]


def test_worker_check_reuses_a_waiting_check_instead_of_filling_the_queue(client, session):
    ids = {client.post("/api/system/worker-check").json()["job_id"] for _ in range(5)}
    assert len(ids) == 1
    queued = session.execute(text("SELECT count(*) FROM jobs WHERE type = 'ping'")).scalar()
    assert queued == 1
    assert run_once(session, "w1")  # once processed, a new click gets a new check
    assert client.post("/api/system/worker-check").json()["job_id"] not in ids


def test_ordinary_users_cannot_queue_or_read_worker_checks(member, client, session):
    """Before: any signed-in user could run the worker diagnostic from the home page. Now it is for admins."""
    r = member.post("/api/system/worker-check")
    assert r.status_code == 403 and r.json()["detail"] == "Bu amal faqat administrator uchun."
    assert session.execute(text("SELECT count(*) FROM jobs")).scalar() == 0
    jid = client.post("/api/system/worker-check").json()["job_id"]
    assert member.get(f"/api/jobs/{jid}").status_code == 403
