"""Admin role (P1 roles): user list and activation/role changes, on real PostgreSQL."""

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
