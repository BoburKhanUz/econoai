"""API contract: error answers the web client shows to the user (errorFrom in api.ts) are in Uzbek.

Covers the "not found" answer of every resource endpoint, upload size limits, and that each application error
is a JSON object with a string `detail`. Real PostgreSQL; no LLM, no network.
"""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.auth.service import create_user
from app.main import create_app

pytestmark = pytest.mark.integration
PW = "error-test-parol-1"
ENGLISH_DEFAULTS = {"Not Found", "Method Not Allowed", "Internal Server Error", "Unauthorized", "Forbidden"}


@pytest.fixture
def client(session, tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    monkeypatch.setenv("UPLOAD_MAX_MB", "1")
    from app.core.config import get_settings

    get_settings.cache_clear()
    create_user(session, "xato@uni.uz", PW, role="admin")
    c = TestClient(create_app())
    assert c.post("/api/auth/login", json={"email": "xato@uni.uz", "password": PW}).status_code == 200
    return c


def uzbek_detail(r) -> str:
    body = r.json()
    assert isinstance(body, dict) and isinstance(body.get("detail"), str), r.text
    detail = body["detail"]
    assert detail.strip() and detail not in ENGLISH_DEFAULTS, detail
    return detail


MISSING = str(uuid.UUID(int=0))
NOT_FOUND = [
    ("GET", f"/api/datasets/{MISSING}", None, "Ma’lumotlar to‘plami topilmadi."),
    ("PATCH", f"/api/datasets/{MISSING}", {"title": "x"}, "Ma’lumotlar to‘plami topilmadi."),
    ("DELETE", f"/api/datasets/{MISSING}", None, "Ma’lumotlar to‘plami topilmadi."),
    ("GET", f"/api/documents/{MISSING}", None, "Hujjat topilmadi."),
    ("PATCH", f"/api/documents/{MISSING}", {"title": "x"}, "Hujjat topilmadi."),
    ("DELETE", f"/api/documents/{MISSING}", None, "Hujjat topilmadi."),
    ("GET", f"/api/chat/conversations/{MISSING}", None, "Suhbat topilmadi."),
    ("PATCH", f"/api/chat/conversations/{MISSING}", {"title": "x"}, "Suhbat topilmadi."),
    ("DELETE", f"/api/chat/conversations/{MISSING}", None, "Suhbat topilmadi."),
    ("GET", f"/api/research/deep/{MISSING}", None, "Chuqur tadqiqot topilmadi."),
    ("DELETE", f"/api/research/deep/{MISSING}", None, "Chuqur tadqiqot topilmadi."),
    ("DELETE", f"/api/library/{MISSING}", None, "Manba topilmadi."),
    ("GET", "/api/analysis/runs/999999", None, "Tahlil natijasi topilmadi."),
    ("GET", "/api/analysis/runs/999999/chart.svg", None, "Tahlil natijasi topilmadi."),
    ("DELETE", "/api/analysis/runs/999999", None, "Tahlil natijasi topilmadi."),
    ("POST", "/api/analysis/runs", {"dataset_id": MISSING, "tool": "ols"}, "Ma’lumotlar to‘plami topilmadi."),
    ("GET", "/api/jobs/999999", None, "Vazifa topilmadi"),
    ("PATCH", "/api/admin/users/999999", {"is_active": True}, "Foydalanuvchi topilmadi."),
]


@pytest.mark.parametrize(
    ("method", "path", "body", "expected"), NOT_FOUND, ids=[f"{m} {p}" for m, p, *_ in NOT_FOUND]
)
def test_not_found_answers_are_uzbek(client, method, path, body, expected):
    r = client.request(method, path, json=body) if body is not None else client.request(method, path)
    assert r.status_code == 404, r.text
    assert uzbek_detail(r) == expected


@pytest.mark.parametrize("path", ["/api/datasets", "/api/documents"])
def test_upload_size_limit_is_enforced_with_an_uzbek_message(client, path):
    big = b"%PDF-" + b"0" * (1024 * 1024 + 1)
    r = client.post(path, params={"filename": "katta.pdf"}, content=big)
    assert r.status_code == 413
    assert uzbek_detail(r) == "Fayl juda katta (ko‘pi bilan 1 MB)."


def test_unknown_tool_and_bad_upload_type_are_explained_in_uzbek(client):
    r = client.post(
        "/api/datasets",
        params={"filename": "t.csv"},
        content=b"yil,x\n2020,1\n2021,2\n",
        headers={"content-type": "application/octet-stream"},
    )
    assert r.status_code == 201, r.text
    bad_tool = client.post("/api/analysis/runs", json={"dataset_id": r.json()["id"], "tool": "vecm"})
    assert bad_tool.status_code in (400, 422)
    assert uzbek_detail(bad_tool).startswith("Noma’lum tahlil vositasi: vecm.")

    exe = client.post("/api/documents", params={"filename": "x.exe"}, content=b"MZ\x90\x00" * 64)
    assert exe.status_code in (400, 409, 415, 422)
    assert "PDF" in uzbek_detail(exe)


def test_login_errors_are_uzbek_and_carry_a_code(client):
    anon = TestClient(create_app())
    r = anon.post("/api/auth/login", json={"email": "xato@uni.uz", "password": "noto‘g‘ri-parol"})
    assert r.status_code == 401
    body = r.json()
    assert isinstance(body.get("code"), str) and body["code"]
    uzbek_detail(r)
