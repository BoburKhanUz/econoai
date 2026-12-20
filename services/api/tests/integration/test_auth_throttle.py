"""Auth throttles: no account enumeration through the lockout, invitation code brute force limit."""

import pytest
from fastapi.testclient import TestClient

from app.auth.service import create_user
from app.auth.throttle import AttemptLimiter, UnknownEmailLockout
from app.main import create_app

pytestmark = pytest.mark.integration
PW = "to‘g‘ri-parol-123"


@pytest.fixture
def client(session):
    return TestClient(create_app())


@pytest.fixture
def setenv(monkeypatch):
    from app.core.config import get_settings

    def _set(key: str, value: str) -> None:
        monkeypatch.setenv(key, value)
        get_settings.cache_clear()

    return _set


def attempts(client, email, n):
    out = []
    for _ in range(n):
        r = client.post("/api/auth/login", json={"email": email, "password": "xato-parol-1"})
        out.append((r.status_code, r.json()))
    return out


def test_unknown_email_is_locked_exactly_like_a_real_account(client, session, setenv):
    """Before: only real accounts got the 429 'locked' reply, which told which emails exist."""
    setenv("AUTH_MAX_FAILED_LOGINS", "3")
    create_user(session, "bor@example.uz", PW)
    real = attempts(client, "bor@example.uz", 4)
    ghost = attempts(client, "yoq@example.uz", 4)
    assert real == ghost
    assert [s for s, _ in real] == [401, 401, 401, 429]
    assert real[-1][1]["code"] == "locked"


def test_unknown_email_lock_is_per_email_and_per_app(client, setenv):
    setenv("AUTH_MAX_FAILED_LOGINS", "2")
    assert [s for s, _ in attempts(client, "a1@example.uz", 3)] == [401, 401, 429]
    assert [s for s, _ in attempts(client, "a2@example.uz", 1)] == [401]
    # normalised: case and spaces do not give a fresh counter
    assert [s for s, _ in attempts(client, "  A1@Example.UZ ", 1)] == [429]


def test_wrong_invitation_codes_are_limited(client, setenv):
    setenv("AUTH_REGISTRATION_CODE", "taklif-2027")

    def register(code, email):
        return client.post("/api/auth/register", json={"email": email, "password": PW, "invite_code": code})

    for i in range(10):
        assert register(f"taxmin-{i}", "x@example.uz").status_code == 403
    r = register("taxmin-11", "x@example.uz")
    assert r.status_code == 429 and r.json()["code"] == "too_many_attempts" and "Retry-After" in r.headers
    # while blocked even the right code waits (otherwise guessing could simply continue)
    assert register("taklif-2027", "y@example.uz").status_code == 429


def test_correct_invitation_code_is_not_counted(client, setenv):
    setenv("AUTH_REGISTRATION_CODE", "taklif-2027")
    for i in range(12):
        r = client.post(
            "/api/auth/register",
            json={"email": f"u{i}@example.uz", "password": PW, "invite_code": "taklif-2027"},
        )
        assert r.status_code == 201


def test_lockout_classes(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr("app.auth.throttle.time.monotonic", lambda: clock[0])
    lock = UnknownEmailLockout()
    for _ in range(2):
        lock.record_failure("e", max_failed=3, lockout_seconds=60)
    assert lock.locked_for("e") == 0
    lock.record_failure("e", max_failed=3, lockout_seconds=60)
    assert lock.locked_for("e") == 60
    clock[0] += 61
    assert lock.locked_for("e") == 0

    lim = AttemptLimiter(limit=2, window_seconds=10)
    lim.record("k")
    lim.record("k")
    assert lim.retry_after("k") == 10
    clock[0] += 10.5
    assert lim.retry_after("k") == 0


def test_lockout_memory_is_bounded():
    lock = UnknownEmailLockout(max_keys=100)
    for i in range(1000):
        lock.record_failure(f"e{i}", max_failed=5, lockout_seconds=60)
    assert len(lock._state) <= 100


def test_cli_set_password_lifts_lockout_and_ends_sessions(client, session, setenv, monkeypatch, capsys):
    import io

    from sqlalchemy import text

    from app.cli import main as cli_main

    setenv("AUTH_MAX_FAILED_LOGINS", "2")
    create_user(session, "unutdi@example.uz", PW)
    assert (
        client.post("/api/auth/login", json={"email": "unutdi@example.uz", "password": PW}).status_code == 200
    )
    attempts(client, "unutdi@example.uz", 2)  # now locked
    new_pw = "yangi-parol-2027"
    monkeypatch.setattr("sys.stdin", io.StringIO(new_pw + "\n"))
    assert cli_main(["set-password", "--email", "UNUTDI@example.uz", "--password-stdin"]) == 0
    assert "o‘zgartirildi" in capsys.readouterr().out
    assert session.execute(text("SELECT count(*) FROM user_sessions")).scalar() == 0
    assert client.get("/api/auth/me").status_code == 401  # the old session is gone
    r = client.post("/api/auth/login", json={"email": "unutdi@example.uz", "password": new_pw})
    assert r.status_code == 200
    monkeypatch.setattr("sys.stdin", io.StringIO("qisqa\n"))
    assert cli_main(["set-password", "--email", "unutdi@example.uz", "--password-stdin"]) == 1
    monkeypatch.setattr("sys.stdin", io.StringIO(new_pw + "\n"))
    assert cli_main(["set-password", "--email", "yoq@example.uz", "--password-stdin"]) == 1
