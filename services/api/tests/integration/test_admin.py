"""Admin role (P1 roles): user list, activation/role changes, creating users and resetting passwords,
on real PostgreSQL."""

import logging
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth.service import create_user
from app.cli import main as cli_main
from app.main import create_app

pytestmark = pytest.mark.integration
PW = "admin-test-parol-1"


@pytest.fixture
def users(session):
    admin = create_user(session, "boss@uni.uz", PW, "Admin Adminov", role="admin")
    user = create_user(session, "talaba@uni.uz", PW, "Talaba")
    return admin, user


def login(email):
    c = TestClient(create_app())
    assert c.post("/api/auth/login", json={"email": email, "password": PW}).status_code == 200
    return c


def test_admin_endpoints_require_login_and_admin_role(users):
    assert TestClient(create_app()).get("/api/admin/users").status_code == 401
    c = login("talaba@uni.uz")
    r = c.get("/api/admin/users")
    assert r.status_code == 403 and r.json()["detail"] == "Bu amal faqat administrator uchun."
    assert c.patch(f"/api/admin/users/{users[1].id}", json={"role": "admin"}).status_code == 403
    # the refused request changed nothing
    assert c.get("/api/auth/me").json()["role"] == "user"


def test_admin_lists_users_without_secrets(users):
    c = login("boss@uni.uz")
    rows = c.get("/api/admin/users").json()
    assert [r["email"] for r in rows] == ["boss@uni.uz", "talaba@uni.uz"]
    me = rows[0]
    assert me["role"] == "admin" and me["is_active"] and me["active_sessions"] == 1 and me["last_login_at"]
    assert rows[1]["active_sessions"] == 0 and rows[1]["last_login_at"] is None
    assert not any(k in me for k in ("password_hash", "token_hash", "failed_logins"))


def test_deactivation_ends_sessions_and_blocks_login(users, session):
    admin, user = users
    student = login("talaba@uni.uz")
    c = login("boss@uni.uz")
    r = c.patch(f"/api/admin/users/{user.id}", json={"is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False and r.json()["active_sessions"] == 0
    assert student.get("/api/auth/me").status_code == 401
    bad = TestClient(create_app()).post("/api/auth/login", json={"email": "talaba@uni.uz", "password": PW})
    assert bad.status_code == 401
    # data is kept: the user row still exists and can be re-activated
    assert c.patch(f"/api/admin/users/{user.id}", json={"is_active": True}).json()["is_active"] is True
    assert login("talaba@uni.uz").get("/api/auth/me").status_code == 200


def test_role_change_and_self_protection(users):
    admin, user = users
    c = login("boss@uni.uz")
    assert c.patch(f"/api/admin/users/{user.id}", json={"role": "admin"}).json()["role"] == "admin"
    assert login("talaba@uni.uz").get("/api/admin/users").status_code == 200
    for body in ({"is_active": False}, {"role": "user"}):
        r = c.patch(f"/api/admin/users/{admin.id}", json=body)
        assert r.status_code == 409 and "O‘zingizni" in r.json()["detail"]
    assert c.patch("/api/admin/users/999999", json={"is_active": False}).status_code == 404
    assert c.patch(f"/api/admin/users/{user.id}", json={"role": "root"}).status_code == 422


def test_cli_set_role(session, capsys):
    create_user(session, "dotsent@uni.uz", PW)
    assert cli_main(["set-role", "--email", "Dotsent@Uni.uz", "--role", "admin"]) == 0
    assert "dotsent@uni.uz → admin" in capsys.readouterr().out
    assert session.execute(text("SELECT role FROM users WHERE email = 'dotsent@uni.uz'")).scalar() == "admin"
    assert cli_main(["set-role", "--email", "yoq@uni.uz", "--role", "user"]) == 1


# --- creating users and resetting passwords from the web (same rules as the CLI) ---


def test_create_and_reset_require_login_and_admin_role(users):
    admin, user = users
    anon = TestClient(create_app())
    assert anon.post("/api/admin/users", json={"email": "yangi@uni.uz"}).status_code == 401
    assert anon.post(f"/api/admin/users/{user.id}/password", json={}).status_code == 401
    c = login("talaba@uni.uz")
    r = c.post("/api/admin/users", json={"email": "yangi@uni.uz"})
    assert r.status_code == 403 and r.json()["detail"] == "Bu amal faqat administrator uchun."
    takeover = c.post(f"/api/admin/users/{admin.id}/password", json={"password": "egallab-olaman-1"})
    assert takeover.status_code == 403
    # the refused requests changed nothing
    emails = [r["email"] for r in login("boss@uni.uz").get("/api/admin/users").json()]
    assert emails == ["boss@uni.uz", "talaba@uni.uz"]
    assert login("boss@uni.uz").get("/api/auth/me").status_code == 200  # admin password unchanged


def test_create_user_with_generated_password_shown_once(users, session, caplog):
    caplog.set_level(logging.DEBUG)
    c = login("boss@uni.uz")
    new = {"email": "  Yangi@Uni.UZ ", "full_name": " Yangi Xodim ", "role": "user"}
    r = c.post("/api/admin/users", json=new)
    assert r.status_code == 201
    body = r.json()
    temp = body["temporary_password"]
    assert re.fullmatch(r"([A-HJ-NP-Za-km-z2-9]{4}-){3}[A-HJ-NP-Za-km-z2-9]{4}", temp)
    row = body["user"]
    assert row["email"] == "yangi@uni.uz" and row["full_name"] == "Yangi Xodim" and row["role"] == "user"
    assert row["is_active"] and row["active_sessions"] == 0 and row["last_login_at"] is None
    assert not any(k in row for k in ("password", "password_hash"))
    # stored only as an argon2id hash
    stored = session.execute(text("SELECT password_hash FROM users WHERE email = 'yangi@uni.uz'")).scalar()
    assert stored.startswith("$argon2id$") and temp not in stored
    # the temporary password works for logging in
    fresh = TestClient(create_app())
    ok = fresh.post("/api/auth/login", json={"email": "yangi@uni.uz", "password": temp})
    assert ok.status_code == 200 and ok.json()["role"] == "user"
    # never shown again: not in the list, not in any log record
    listed = c.get("/api/admin/users")
    assert temp not in listed.text and "yangi@uni.uz" in listed.text
    assert temp not in caplog.text
    # each generated password is different
    other = c.post("/api/admin/users", json={"email": "ikkinchi@uni.uz"}).json()["temporary_password"]
    assert other != temp


def test_create_user_with_given_password_and_admin_role(users):
    c = login("boss@uni.uz")
    r = c.post(
        "/api/admin/users", json={"email": "dekan@uni.uz", "role": "admin", "password": "dekan-paroli-123"}
    )
    assert r.status_code == 201 and r.json()["temporary_password"] is None
    assert r.json()["user"]["role"] == "admin"
    d = TestClient(create_app())
    r = d.post("/api/auth/login", json={"email": "dekan@uni.uz", "password": "dekan-paroli-123"})
    assert r.status_code == 200
    assert d.get("/api/admin/users").status_code == 200


def test_create_user_validation(users):
    c = login("boss@uni.uz")
    dup = c.post("/api/admin/users", json={"email": "TALABA@uni.uz"})
    assert dup.status_code == 409
    assert dup.json() == {"detail": "Bu email bilan foydalanuvchi allaqachon mavjud.", "code": "email_taken"}
    weak = c.post("/api/admin/users", json={"email": "z@uni.uz", "password": "qisqa"})
    assert weak.status_code == 422 and weak.json()["code"] == "weak_password"
    assert "8 belgi" in weak.json()["detail"]
    empty = c.post("/api/admin/users", json={"email": "z@uni.uz", "password": ""})
    assert empty.status_code == 422 and empty.json()["code"] == "weak_password"
    bad = c.post("/api/admin/users", json={"email": "bu-email-emas"})
    assert bad.status_code == 422
    assert bad.json() == {"detail": "Email manzili noto‘g‘ri.", "code": "invalid_email"}
    assert c.post("/api/admin/users", json={"email": "z@uni.uz", "role": "root"}).status_code == 422
    # nothing was created by the refused requests
    assert len(c.get("/api/admin/users").json()) == 2


def test_reset_password_lifts_lockout_and_ends_sessions(users, session, caplog):
    caplog.set_level(logging.DEBUG)
    admin, user = users
    student = login("talaba@uni.uz")
    student2 = login("talaba@uni.uz")
    # lock the account with wrong passwords
    anon = TestClient(create_app())
    for _ in range(5):
        anon.post("/api/auth/login", json={"email": "talaba@uni.uz", "password": "notogri-parol"})
    assert anon.post("/api/auth/login", json={"email": "talaba@uni.uz", "password": PW}).status_code == 429
    c = login("boss@uni.uz")
    row = next(r for r in c.get("/api/admin/users").json() if r["id"] == user.id)
    assert row["locked"] and row["active_sessions"] == 2

    r = c.post(f"/api/admin/users/{user.id}/password", json={})
    assert r.status_code == 200
    temp = r.json()["temporary_password"]
    assert r.json()["user"]["locked"] is False and r.json()["user"]["active_sessions"] == 0
    assert student.get("/api/auth/me").status_code == 401 and student2.get("/api/auth/me").status_code == 401
    failed, locked = session.execute(
        text("SELECT failed_logins, locked_until FROM users WHERE id = :i"), {"i": user.id}
    ).one()
    assert failed == 0 and locked is None
    # the old password no longer works, the temporary one does
    assert anon.post("/api/auth/login", json={"email": "talaba@uni.uz", "password": PW}).status_code == 401
    assert anon.post("/api/auth/login", json={"email": "talaba@uni.uz", "password": temp}).status_code == 200
    assert temp not in c.get("/api/admin/users").text and temp not in caplog.text
    # the admin's own session is untouched
    assert c.get("/api/auth/me").status_code == 200


def test_reset_password_given_value_policy_and_missing_user(users):
    admin, user = users
    c = login("boss@uni.uz")
    r = c.post(f"/api/admin/users/{user.id}/password", json={"password": "yangi-parol-2027"})
    assert r.status_code == 200 and r.json()["temporary_password"] is None
    assert login_ok("talaba@uni.uz", "yangi-parol-2027")
    weak = c.post(f"/api/admin/users/{user.id}/password", json={"password": "qisqa"})
    assert weak.status_code == 422 and weak.json()["code"] == "weak_password"
    assert login_ok("talaba@uni.uz", "yangi-parol-2027")  # the refused reset changed nothing
    assert c.post("/api/admin/users/999999/password", json={}).status_code == 404


def test_admin_resets_own_password_keeps_current_session_only(users):
    admin, _ = users
    other_device = login("boss@uni.uz")
    c = login("boss@uni.uz")
    r = c.post(f"/api/admin/users/{admin.id}/password", json={})
    assert r.status_code == 200 and r.json()["user"]["active_sessions"] == 1
    temp = r.json()["temporary_password"]
    assert c.get("/api/auth/me").status_code == 200  # still logged in here
    assert other_device.get("/api/auth/me").status_code == 401
    assert not login_ok("boss@uni.uz", PW) and login_ok("boss@uni.uz", temp)


def login_ok(email, password):
    r = TestClient(create_app()).post("/api/auth/login", json={"email": email, "password": password})
    return r.status_code == 200
