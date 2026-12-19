import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth.service import create_user, hash_token
from app.cli import main as cli_main
from app.main import create_app

pytestmark = pytest.mark.integration
PW = "to‘g‘ri-parol-123"


@pytest.fixture
def client(session):
    return TestClient(create_app())


@pytest.fixture
def setenv(monkeypatch):
    """Set an env var after the app was created: settings are cached, so clear the cache."""
    from app.core.config import get_settings

    def _set(key: str, value: str) -> None:
        monkeypatch.setenv(key, value)
        get_settings.cache_clear()

    return _set


@pytest.fixture
def user(session):
    return create_user(session, "Olim@Example.UZ", PW, "Olim Olimov")


def login(client, email="olim@example.uz", password=PW):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_login_sets_httponly_cookie_and_me_works(client, user):
    r = login(client, email="  OLIM@example.uz ")
    assert r.status_code == 200
    assert r.json() == {"id": user.id, "email": "olim@example.uz", "full_name": "Olim Olimov", "role": "user"}
    cookie = r.headers["set-cookie"]
    assert "econoai_session=" in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie
    assert "Secure" not in cookie  # local default; AUTH_COOKIE_SECURE=true on a server
    assert "token" not in r.text  # the token is never in the body
    assert client.get("/api/auth/me").json()["email"] == "olim@example.uz"


def test_session_token_is_stored_hashed(client, user, session):
    login(client)
    token = client.cookies.get("econoai_session")
    stored = session.execute(text("SELECT token_hash FROM user_sessions")).scalars().all()
    assert stored == [hash_token(token)] and token not in stored


def test_password_is_argon2id_hash(user):
    assert user.password_hash.startswith("$argon2id$") and PW not in user.password_hash


def test_wrong_password_and_unknown_email_get_same_uzbek_error(client, user):
    a = login(client, password="noto‘g‘ri-parol")
    b = login(client, email="yoq@example.uz")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json() == {"detail": "Email yoki parol noto‘g‘ri.", "code": "invalid_credentials"}


def test_me_requires_login(client):
    r = client.get("/api/auth/me")
    assert r.status_code == 401 and r.json()["detail"] == "Tizimga kiring."


def test_logout_revokes_server_side_session(client, user, session):
    login(client)
    token = client.cookies.get("econoai_session")
    assert client.post("/api/auth/logout").status_code == 204
    assert session.execute(text("SELECT count(*) FROM user_sessions")).scalar() == 0
    # even if the old cookie is replayed, it no longer works
    fresh = TestClient(create_app(), cookies={"econoai_session": token})
    assert fresh.get("/api/auth/me").status_code == 401


def test_expired_session_is_rejected(client, user, session):
    login(client)
    session.execute(text("UPDATE user_sessions SET expires_at = now() - interval '1 second'"))
    session.commit()
    assert client.get("/api/auth/me").status_code == 401


def test_lockout_after_repeated_failures(client, user, setenv):
    setenv("AUTH_MAX_FAILED_LOGINS", "3")
    for _ in range(3):
        assert login(client, password="xato-parol-1").status_code == 401
    r = login(client)  # even the right password is refused while locked
    assert r.status_code == 429 and r.json()["code"] == "locked"


def test_inactive_user_cannot_login(client, user, session):
    session.execute(text("UPDATE users SET is_active = false"))
    session.commit()
    assert login(client).status_code == 401


def test_registration_closed_without_invite_code(client):
    assert client.get("/api/auth/config").json() == {"registration_open": False}
    r = client.post("/api/auth/register", json={"email": "a@b.uz", "password": PW, "invite_code": ""})
    assert r.status_code == 403 and r.json()["code"] == "registration_closed"


def test_registration_with_invite_code(client, setenv):
    setenv("AUTH_REGISTRATION_CODE", "fakultet-2027")
    assert client.get("/api/auth/config").json() == {"registration_open": True}
    bad = client.post("/api/auth/register", json={"email": "a@b.uz", "password": PW, "invite_code": "x"})
    assert bad.status_code == 403 and bad.json()["code"] == "invalid_invite"
    ok = client.post(
        "/api/auth/register",
        json={"email": "Talaba@Uni.uz", "password": PW, "invite_code": "fakultet-2027", "full_name": "T"},
    )
    assert ok.status_code == 201 and ok.json()["email"] == "talaba@uni.uz"
    assert client.get("/api/auth/me").status_code == 200  # registered users are logged in
    dup = client.post(
        "/api/auth/register", json={"email": "talaba@uni.uz", "password": PW, "invite_code": "fakultet-2027"}
    )
    assert dup.status_code == 409 and dup.json()["code"] == "email_taken"


@pytest.mark.parametrize(
    ("email", "password", "code"),
    [("notanemail", PW, "invalid_email"), ("a@b.uz", "short", "weak_password")],
)
def test_registration_validation(client, setenv, email, password, code):
    setenv("AUTH_REGISTRATION_CODE", "c")
    r = client.post("/api/auth/register", json={"email": email, "password": password, "invite_code": "c"})
    assert r.status_code == 422 and r.json()["code"] == code


def test_cross_site_post_is_refused(client, user):
    r = client.post(
        "/api/auth/login",
        json={"email": "olim@example.uz", "password": PW},
        headers={"Origin": "https://evil.example", "Host": "localhost:3000"},
    )
    assert r.status_code == 403
    r = client.post(
        "/api/auth/login",
        json={"email": "olim@example.uz", "password": PW},
        headers={"Sec-Fetch-Site": "cross-site"},
    )
    assert r.status_code == 403


def test_same_origin_post_via_web_proxy_is_allowed(client, user):
    r = client.post(
        "/api/auth/login",
        json={"email": "olim@example.uz", "password": PW},
        headers={"Origin": "http://localhost:3000", "X-Forwarded-Host": "localhost:3000"},
    )
    assert r.status_code == 200


def test_cli_create_user(session, monkeypatch, capsys):
    import io

    monkeypatch.setattr("sys.stdin", io.StringIO(PW + "\n"))
    assert (
        cli_main(["create-user", "--email", "Admin@Uni.uz", "--name", "Admin", "--admin", "--password-stdin"])
        == 0
    )
    assert "admin@uni.uz" in capsys.readouterr().out
    role = session.execute(text("SELECT role FROM users WHERE email = 'admin@uni.uz'")).scalar()
    assert role == "admin"
    monkeypatch.setattr("sys.stdin", io.StringIO("short\n"))
    assert cli_main(["create-user", "--email", "x@uni.uz", "--password-stdin"]) == 1


def test_cli_delete_user_cascades(session, capsys):
    from app.db.models import Conversation

    user = create_user(session, "del@uni.uz", PW)
    session.add(Conversation(user_id=user.id, title="t"))
    session.commit()
    assert cli_main(["delete-user", "--email", "DEL@uni.uz"]) == 0
    assert session.execute(text("SELECT count(*) FROM conversations")).scalar() == 0
    assert cli_main(["delete-user", "--email", "del@uni.uz"]) == 1
