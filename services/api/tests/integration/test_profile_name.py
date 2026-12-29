"""Changing one's own name (PATCH /api/auth/me), on real PostgreSQL."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth.service import create_user
from app.main import create_app

pytestmark = pytest.mark.integration
PW = "ism-sinovi-parol-2026"


@pytest.fixture
def users(session):
    create_user(session, "olim@uni.uz", PW, "Olim")
    create_user(session, "lola@uni.uz", PW, "Lola")


def login(email="olim@uni.uz"):
    c = TestClient(create_app())
    assert c.post("/api/auth/login", json={"email": email, "password": PW}).status_code == 200
    return c


def rename(c, name, **headers):
    return c.patch("/api/auth/me", json={"full_name": name}, headers=headers)


def names(session):
    session.rollback()  # see what the API committed
    return dict(session.execute(text("SELECT email, full_name FROM users")).all())


def test_requires_login(users):
    r = rename(TestClient(create_app()), "Begona")
    assert r.status_code == 401 and r.json()["detail"] == "Tizimga kiring."


def test_name_is_trimmed_saved_and_only_the_own_one(users, session):
    c = login()
    r = rename(c, "  Olim\n Karimov\x00 ")
    assert r.status_code == 200, r.text
    assert r.json()["full_name"] == "Olim Karimov"
    assert set(r.json()) == {"id", "email", "full_name", "role"}
    assert c.get("/api/auth/me").json() == r.json()  # the session stays open
    assert names(session) == {"olim@uni.uz": "Olim Karimov", "lola@uni.uz": "Lola"}


def test_empty_name_is_allowed_like_at_registration(users, session):
    r = rename(login(), "   ")
    assert r.status_code == 200 and r.json()["full_name"] == ""
    assert names(session)["olim@uni.uz"] == ""


def test_length_limit_counts_the_trimmed_name(users, session):
    c = login()
    assert rename(c, f"  {'a' * 200}  ").json()["full_name"] == "a" * 200
    assert rename(c, "b" * 201).status_code == 422
    assert names(session)["olim@uni.uz"] == "a" * 200


@pytest.mark.parametrize(
    "extra", [{"role": "admin"}, {"email": "boshqa@uni.uz"}, {"id": 2}, {"is_active": False}]
)
def test_no_other_field_is_accepted(users, session, extra):
    c = login()
    before = c.get("/api/auth/me").json()
    assert c.patch("/api/auth/me", json={"full_name": "Yangi", **extra}).status_code == 422
    assert c.patch("/api/auth/me", json=extra).status_code == 422
    assert c.get("/api/auth/me").json() == before


def test_request_from_another_site_is_refused(users, session):
    c = login()
    assert rename(c, "Hujum", origin="https://evil.example").status_code == 403
    assert rename(c, "Hujum", **{"sec-fetch-site": "cross-site"}).status_code == 403
    assert names(session)["olim@uni.uz"] == "Olim"
