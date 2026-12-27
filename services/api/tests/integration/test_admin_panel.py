"""Admin panel read-only views (overview, per-user activity, jobs, audit log) and the audit entries written
by account changes, on real PostgreSQL."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth.service import create_user
from app.jobs import queue
from app.main import create_app

pytestmark = pytest.mark.integration
PW = "panel-test-parol-1"
PANEL = ["/api/admin/overview", "/api/admin/usage", "/api/admin/jobs", "/api/admin/audit"]


@pytest.fixture
def users(session):
    admin = create_user(session, "boss@uni.uz", PW, "Admin", role="admin")
    member = create_user(session, "talaba@uni.uz", PW, "Talaba")
    return admin, member


def login(email):
    c = TestClient(create_app())
    assert c.post("/api/auth/login", json={"email": email, "password": PW}).status_code == 200
    return c


def _conversation(session, user_id, *messages):
    cid = uuid.uuid4()
    session.execute(
        text("INSERT INTO conversations (id, user_id, title) VALUES (:id, :u, 'maxfiy savol')"),
        {"id": cid, "u": user_id},
    )
    for role, status in messages:
        session.execute(
            text(
                "INSERT INTO messages (conversation_id, role, content, status) "
                "VALUES (:c, :r, 'maxfiy matn', :s)"
            ),
            {"c": cid, "r": role, "s": status},
        )
    session.commit()


@pytest.mark.parametrize("path", PANEL)
def test_panel_views_need_the_admin_role(users, path):
    assert TestClient(create_app()).get(path).status_code == 401
    r = login("talaba@uni.uz").get(path)
    assert r.status_code == 403 and r.json()["detail"] == "Bu amal faqat administrator uchun."


def test_overview_counts_real_rows(users, session):
    admin, member = users
    _conversation(session, member.id, ("user", "complete"), ("assistant", "error"), ("user", "complete"))
    login("talaba@uni.uz")
    body = login("boss@uni.uz").get("/api/admin/overview").json()
    assert body["users"] == {"total": 2, "active": 2, "admins": 1, "logged_in_7d": 2}
    assert body["sessions"] == {"sessions": 2, "users": 2}
    c = body["content"]
    assert (c["conversations"], c["questions"], c["answer_errors"]) == (1, 2, 1)
    assert c["datasets"] == c["analysis_runs"] == c["saved_works"] == 0
    assert len(body["activity"]) == 14 and body["activity_time_zone"] == "Asia/Tashkent"
    assert body["activity"][-1]["chat"] == 2  # today's two questions
    assert sum(d["chat"] for d in body["activity"]) == 2
    assert body["documents"] == {} and body["research_runs"] == {}


def test_usage_counts_per_user_without_content(users, session):
    admin, member = users
    _conversation(session, member.id, ("user", "complete"), ("assistant", "complete"))
    rows = login("boss@uni.uz").get("/api/admin/usage").json()
    by = {r["email"]: r for r in rows}
    assert by["talaba@uni.uz"]["conversations"] == 1 and by["talaba@uni.uz"]["questions"] == 1
    assert by["talaba@uni.uz"]["last_activity_at"]  # the conversation
    assert by["boss@uni.uz"]["questions"] == 0 and by["boss@uni.uz"]["last_login_at"]
    assert "maxfiy" not in str(rows)  # counts only: no titles, no message text


def test_jobs_list_errors_and_owner_without_payload(users, session):
    admin, member = users
    doc_id = uuid.uuid4()
    session.execute(
        text(
            "INSERT INTO documents "
            "(id, user_id, title, filename, mime, size_bytes, sha256, storage_path, status) "
            "VALUES (:id, :u, 'a', 'a.pdf', 'application/pdf', 1, repeat('0', 64), 'x/a.pdf', 'failed')"
        ),
        {"id": doc_id, "u": member.id},
    )
    jid = queue.enqueue(session, "parse_document", {"document_id": str(doc_id)}, max_attempts=2)
    session.execute(
        text("UPDATE jobs SET status = 'failed', attempts = 2, error = :e WHERE id = :id"),
        {"e": "Docling xatosi: " + "x" * 900, "id": jid},
    )
    queue.enqueue(session, "ping", {"echo": "t"}, max_attempts=1)
    session.commit()
    c = login("boss@uni.uz")
    failed = c.get("/api/admin/jobs", params={"status": "failed"}).json()
    assert [j["id"] for j in failed] == [jid]
    job = failed[0]
    assert job["type"] == "parse_document" and job["owner_email"] == "talaba@uni.uz"
    assert job["error"].startswith("Docling xatosi") and len(job["error"]) == 500
    assert "payload" not in job
    assert [j["type"] for j in c.get("/api/admin/jobs").json()] == ["ping", "parse_document"]
    assert c.get("/api/admin/jobs", params={"status": "nope"}).status_code == 422


def test_account_changes_are_audited_without_passwords(users):
    admin, member = users
    c = login("boss@uni.uz")
    created = c.post("/api/admin/users", json={"email": "yangi@uni.uz", "full_name": "Yangi"}).json()
    temp = created["temporary_password"]
    c.patch(f"/api/admin/users/{member.id}", json={"role": "admin"})
    c.patch(f"/api/admin/users/{member.id}", json={"role": "admin"})  # no change: no entry
    c.patch(f"/api/admin/users/{member.id}", json={"is_active": False})
    c.patch(f"/api/admin/users/{member.id}", json={"is_active": True})
    c.post(f"/api/admin/users/{member.id}/password", json={})
    # refused changes write nothing
    assert c.patch(f"/api/admin/users/{admin.id}", json={"role": "user"}).status_code == 409

    log = c.get("/api/admin/audit").json()
    assert [(e["action"], e["target_email"]) for e in log] == [
        ("password_reset", "talaba@uni.uz"),
        ("activated", "talaba@uni.uz"),
        ("deactivated", "talaba@uni.uz"),
        ("role_changed", "talaba@uni.uz"),
        ("user_created", "yangi@uni.uz"),
    ]
    assert all(e["actor_email"] == "boss@uni.uz" for e in log)
    assert log[3]["detail"] == {"old": "user", "new": "admin"}
    assert log[4]["detail"] == {"role": "user", "temporary_password": True}
    assert log[0]["detail"] == {"temporary_password": True, "own": False}
    assert temp not in str(log)
