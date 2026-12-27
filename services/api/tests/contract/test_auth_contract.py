"""API contract: which endpoints need a login, which need the admin role, and that every path the web client
calls exists in the OpenAPI schema. Runs on real PostgreSQL; no LLM, no network.

The operation list comes from the live OpenAPI schema, so a new endpoint is covered automatically: it must
either answer 401 without a session or be added to PUBLIC below on purpose (and reviewed).
"""

import re
import uuid

import pytest
from fastapi.testclient import TestClient

from app.auth.service import create_user
from app.main import create_app
from tests.contract.ts_types import client_paths

pytestmark = pytest.mark.integration
PW = "contract-test-parol-1"

# Endpoints that answer without a session (reviewed 2026-12-20, overnight QA; narrowed by QA-1, finding F1 in
# docs/audit/overnight/qa.md). /api/system/status stays public for the home page status panel and the smoke
# test's pre-login checks; it shows component states only (connectors need a login).
# worker-check, jobs/{job_id} and system/llm need a session (the first two the admin role).
PUBLIC = {
    ("GET", "/api/health"),
    ("GET", "/api/auth/config"),
    ("POST", "/api/auth/register"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
    ("GET", "/api/system/status"),
}


def operations() -> list[tuple[str, str, dict]]:
    schema = create_app().openapi()
    return [(m.upper(), path, op) for path, ops in schema["paths"].items() for m, op in ops.items()]


def concrete(path: str, op: dict) -> str:
    """Fill path parameters with well-formed values of their declared type (int or uuid)."""
    types = {p["name"]: p.get("schema", {}) for p in op.get("parameters", []) if p.get("in") == "path"}

    def value(m: re.Match) -> str:
        schema = types.get(m.group(1), {})
        return "1" if schema.get("type") == "integer" else str(uuid.uuid4())

    return re.sub(r"\{(\w+)\}", value, path)


def call(client: TestClient, method: str, url: str):
    if method in ("POST", "PATCH", "PUT"):
        return client.request(method, url, json={})
    return client.request(method, url)


@pytest.fixture
def users(session):
    create_user(session, "admin@uni.uz", PW, "Admin", role="admin")
    create_user(session, "talaba@uni.uz", PW, "Talaba")


def login(email: str) -> TestClient:
    c = TestClient(create_app())
    assert c.post("/api/auth/login", json={"email": email, "password": PW}).status_code == 200
    return c


def test_openapi_schema_is_served_and_every_operation_is_tagged(session):
    r = TestClient(create_app()).get("/api/openapi.json")
    assert r.status_code == 200
    schema = r.json()
    assert schema["info"]["title"] == "EconoAI API"
    untagged = [(m, p) for m, p, op in operations() if not op.get("tags")]
    assert untagged == []


def test_every_non_public_endpoint_requires_login(session):
    anon = TestClient(create_app())
    wrong = []
    for method, path, op in operations():
        if (method, path) in PUBLIC:
            continue
        r = call(anon, method, concrete(path, op))
        if r.status_code != 401 or r.json().get("detail") != "Tizimga kiring.":
            wrong.append((method, path, r.status_code, r.text[:120]))
    assert wrong == [], "endpoints reachable without a session (add auth or list them in PUBLIC)"


def test_public_list_matches_the_schema(session):
    """PUBLIC must not name endpoints that no longer exist, and each one really answers without a session."""
    ops = {(m, p): op for m, p, op in operations()}
    assert PUBLIC <= set(ops), sorted(PUBLIC - set(ops))
    anon = TestClient(create_app())
    for method, path in sorted(PUBLIC):
        r = call(anon, method, concrete(path, ops[(method, path)]))
        assert r.status_code != 401, (method, path, r.text)


SYSTEM_PRIVATE = [
    ("POST", "/api/system/worker-check"),
    ("GET", "/api/jobs/1"),
    ("GET", "/api/system/llm"),
]


@pytest.mark.parametrize(("method", "url"), SYSTEM_PRIVATE, ids=[f"{m} {u}" for m, u in SYSTEM_PRIVATE])
def test_system_endpoints_refuse_anonymous_callers(session, method, url):
    """QA-1 / F1: through the public web proxy an anonymous caller could queue jobs, read job results and see
    the LLM provider set-up."""
    r = TestClient(create_app()).request(method, url)
    assert r.status_code == 401 and r.json()["detail"] == "Tizimga kiring."


def test_anonymous_worker_check_queues_nothing(session):
    from sqlalchemy import text

    assert TestClient(create_app()).post("/api/system/worker-check").status_code == 401
    assert session.execute(text("SELECT count(*) FROM jobs")).scalar() == 0


def test_system_endpoints_for_a_signed_in_user_and_an_admin(users):
    c = login("talaba@uni.uz")
    r = c.post("/api/system/worker-check")
    assert r.status_code == 403 and r.json()["detail"] == "Bu amal faqat administrator uchun."
    assert c.get("/api/jobs/1").status_code == 403
    llm = c.get("/api/system/llm")
    assert llm.status_code == 200 and llm.json()["providers"]
    assert all(p["model"] is None and p["detail"] is None for p in llm.json()["providers"])
    assert "connectors" in c.get("/api/system/status").json()

    admin = login("admin@uni.uz")
    r = admin.post("/api/system/worker-check")
    assert r.status_code == 202, r.text
    job = admin.get(f"/api/jobs/{r.json()['job_id']}")
    assert job.status_code == 200 and job.json()["type"] == "ping"


def test_public_system_status_shows_component_states_only(session):
    body = TestClient(create_app()).get("/api/system/status").json()
    assert {"database", "pgvector", "worker"} <= set(body)
    assert "connectors" not in body  # which sources have a key (Scopus) is for signed-in users


def test_invalid_session_cookie_is_rejected(session):
    c = TestClient(create_app())
    c.cookies.set("econoai_session", "not-a-real-token")
    r = c.get("/api/auth/me")
    assert r.status_code == 401 and r.json()["detail"] == "Tizimga kiring."


def test_every_admin_endpoint_refuses_a_normal_user(users):
    student = login("talaba@uni.uz")
    admin = login("admin@uni.uz")
    admin_ops = [(m, p, op) for m, p, op in operations() if p.startswith("/api/admin")]
    assert admin_ops, "no admin endpoints found"
    for method, path, op in admin_ops:
        url = concrete(path, op)
        r = call(student, method, url)
        assert r.status_code == 403, (method, path, r.status_code)
        assert r.json()["detail"] == "Bu amal faqat administrator uchun."
        assert call(admin, method, url).status_code != 403, (method, path)


def test_admin_role_grants_nothing_outside_admin_endpoints_for_other_users_data(users, tmp_path, monkeypatch):
    """An admin manages accounts; it does not read another user's datasets (ownership still applies)."""
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    from app.core.config import get_settings

    get_settings.cache_clear()
    student = login("talaba@uni.uz")
    r = student.post(
        "/api/datasets",
        params={"filename": "t.csv"},
        content=b"yil,x\n2020,1\n2021,2\n2022,3\n",
        headers={"content-type": "application/octet-stream"},
    )
    assert r.status_code == 201, r.text
    admin = login("admin@uni.uz")
    assert admin.get(f"/api/datasets/{r.json()['id']}").status_code == 404
    assert admin.get("/api/datasets").json() == []


def test_cross_site_state_change_is_refused_on_every_mutating_endpoint(users):
    """CSRF middleware (app/core/csrf.py) covers every POST/PATCH/DELETE, including public ones."""
    c = login("talaba@uni.uz")
    for method, path, op in operations():
        if method in ("GET", "HEAD", "OPTIONS"):
            continue
        r = c.request(
            method,
            concrete(path, op),
            json={},
            headers={"Origin": "https://evil.example", "Host": "localhost:3000"},
        )
        assert r.status_code == 403, (method, path, r.status_code)
        assert r.json()["detail"] == "So‘rov rad etildi: boshqa saytdan yuborilgan."
    # the session survived: refused requests changed nothing
    assert c.get("/api/auth/me").status_code == 200


def _template(path: str) -> str:
    return re.sub(r"\{\w+\}", "{}", path)


def test_every_path_the_web_client_calls_exists(session):
    """apps/web/src/lib/*.ts (read only) against the OpenAPI schema: a renamed route fails here, not in the
    browser."""
    server = {_template(p) for _, p, _ in operations()}
    called = client_paths()
    assert called, "no /api/ paths found in apps/web/src/lib"
    missing = sorted(p for p in called if p not in server)
    assert missing == []


def test_web_client_methods_match_the_schema(session):
    """Method of each `request<...>(path, json("METHOD") | {method: "X"})` call in api.ts (default GET)."""
    from tests.contract.ts_types import read_lib

    src = read_lib("api.ts")
    server = {(m, _template(p)) for m, p, _ in operations()}
    pattern = re.compile(
        r'request<[^>]*>\(\s*["`](/api/[^"`]*)["`]\s*(?:,\s*(?:\{\s*\.\.\.)?json\("(\w+)"|,\s*\{\s*method:\s*"(\w+)")?'
    )
    found = []
    for m in pattern.finditer(src):
        path = re.sub(r"\$\{[^}]*\}", "{}", m.group(1).split("?", 1)[0])
        method = m.group(2) or m.group(3) or "GET"
        found.append((method, path))
        assert (method, path) in server, (method, path)
    assert len(found) >= 30, found  # sanity: the parser still sees the client's calls
