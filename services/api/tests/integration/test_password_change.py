"""Self-service password change (POST /api/auth/password), on real PostgreSQL."""

import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth.service import create_user
from app.main import create_app

pytestmark = pytest.mark.integration
PW = "eski-parol-2026"
NEW = "yangi-parol-2027"


@pytest.fixture
def user(session):
    return create_user(session, "olim@uni.uz", PW, "Olim")


def login(password=PW):
    c = TestClient(create_app())
    r = c.post("/api/auth/login", json={"email": "olim@uni.uz", "password": password})
    return c if r.status_code == 200 else None


def change(c, current, new):
    return c.post("/api/auth/password", json={"current_password": current, "new_password": new})


def test_requires_login(user):
    r = change(TestClient(create_app()), PW, NEW)
    assert r.status_code == 401 and r.json()["detail"] == "Tizimga kiring."


def test_change_keeps_this_session_and_ends_the_others(user, session, caplog):
    caplog.set_level(logging.DEBUG)
    laptop, phone = login(), login()
    r = change(laptop, PW, NEW)
    assert r.status_code == 200 and r.json() == {"ended_sessions": 1}
    assert laptop.get("/api/auth/me").status_code == 200
    assert phone.get("/api/auth/me").status_code == 401
    assert login(PW) is None and login(NEW) is not None
    stored = session.execute(text("SELECT password_hash FROM users WHERE email = 'olim@uni.uz'")).scalar()
    assert stored.startswith("$argon2id$") and NEW not in stored
    assert NEW not in caplog.text and PW not in caplog.text


def test_wrong_current_password_is_refused_in_uzbek(user):
    c = login()
    r = change(c, "notogri-parol", NEW)
    assert r.status_code == 403
    assert r.json() == {"detail": "Hozirgi parol noto‘g‘ri.", "code": "wrong_password"}
    assert c.get("/api/auth/me").status_code == 200  # the session is not ended
    assert login(PW) is not None and login(NEW) is None


def test_policy_and_same_password(user):
    c = login()
    weak = change(c, PW, "qisqa")
    assert weak.status_code == 422 and weak.json()["code"] == "weak_password"
    same = change(c, PW, PW)
    assert same.status_code == 422
    assert same.json()["code"] == "same_password"
    assert same.json()["detail"] == "Yangi parol joriy paroldan farq qilishi kerak."
    assert login(PW) is not None


def test_wrong_guesses_share_the_login_lockout(user, session):
    c = login()
    for _ in range(4):
        assert change(c, "notogri-parol", NEW).status_code == 403
    # the 5th wrong guess locks the account, like 5 wrong logins
    assert change(c, "notogri-parol", NEW).status_code == 403
    locked = change(c, PW, NEW)
    assert locked.status_code == 429 and locked.json()["code"] == "locked"
    assert "daqiqadan keyin" in locked.json()["detail"]
    # the login form is locked too; the session in use stays open
    r = TestClient(create_app()).post("/api/auth/login", json={"email": "olim@uni.uz", "password": PW})
    assert r.status_code == 429
    assert c.get("/api/auth/me").status_code == 200
    # an admin reset lifts the lock (tests/integration/test_admin.py); here: the counter resets after success
    session.execute(text("UPDATE users SET locked_until = NULL"))
    session.commit()
    assert change(c, "notogri-parol", NEW).status_code == 403
    assert change(c, PW, NEW).status_code == 200
    failed = session.execute(text("SELECT failed_logins FROM users WHERE email = 'olim@uni.uz'")).scalar()
    assert failed == 0


def test_expired_sessions_are_removed_but_not_counted(user, session):
    c = login()  # logging in clears expired rows, so the stale one is added afterwards
    session.execute(
        text(
            "INSERT INTO user_sessions (token_hash, user_id, expires_at, user_agent) "
            "VALUES ('eskirgan', :u, now() - interval '1 day', '')"
        ),
        {"u": user.id},
    )
    session.commit()
    assert change(c, PW, NEW).json() == {"ended_sessions": 0}
    count = text("SELECT count(*) FROM user_sessions WHERE user_id = :u")
    assert session.execute(count, {"u": user.id}).scalar() == 1  # only the session in use
