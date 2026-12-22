"""SIAT connector endpoints on real PostgreSQL (ADR-019). The HTTP side is an httpx MockTransport serving
recorded, trimmed real SIAT responses (tests/fixtures/datasources/siat), so no network is used."""

import io
import json
import re
from pathlib import Path

import httpx
import pytest
from docx import Document
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth.service import create_user
from app.datasources import siat_service
from app.datasources.siat import SiatClient
from app.main import create_app

pytestmark = pytest.mark.integration
PW = "siat-test-parol-1"
FIX = Path(__file__).resolve().parents[1] / "fixtures" / "datasources" / "siat"
DATA_RE = re.compile(r"/media/uploads/sdmx/sdmx_data_(\d+)\.json$")


@pytest.fixture
def env(session, tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    from app.core.config import get_settings

    get_settings.cache_clear()
    session.execute(text("TRUNCATE connector_cache"))
    session.commit()
    siat_service.clear_memo()
    create_user(session, "siat@uni.uz", PW)
    calls: list[str] = []
    mode = {"down": False}

    def handler(r: httpx.Request):
        calls.append(str(r.url))
        if mode["down"]:
            return httpx.Response(503)
        if r.url.path == "/sdmx/json/":
            return httpx.Response(200, content=(FIX / "catalog_trimmed.json").read_bytes())
        m = DATA_RE.search(r.url.path)
        f = FIX / f"sdmx_data_{m.group(1)}_trimmed.json" if m else None
        if f is None or not f.exists():
            return httpx.Response(404, text="<html>Not Found</html>")
        return httpx.Response(200, content=f.read_bytes())

    fake = SiatClient(user_agent="EconoAI/0.1 (test)", retries=0, transport=httpx.MockTransport(handler))
    monkeypatch.setattr(siat_service, "client_from_settings", lambda: fake)
    yield calls, mode, session
    siat_service.clear_memo()


def login() -> TestClient:
    c = TestClient(create_app())
    assert c.post("/api/auth/login", json={"email": "siat@uni.uz", "password": PW}).status_code == 200
    return c


def expire_cache(session) -> None:
    session.execute(text("UPDATE connector_cache SET expires_at = now() - interval '1 hour'"))
    session.commit()
    siat_service.clear_memo()


BODY = {"indicators": [246], "year_from": 2016, "year_to": 2019}


def test_requires_login(env):
    c = TestClient(create_app())
    assert c.get("/api/datasets/siat/indicators", params={"q": "aholi"}).status_code == 401
    assert c.get("/api/datasets/siat/indicators/246").status_code == 401
    assert c.post("/api/datasets/siat", json=BODY).status_code == 401


def test_search_uses_cache_and_serves_stale_when_portal_is_down(env):
    calls, mode, session = env
    c = login()
    r = c.get("/api/datasets/siat/indicators", params={"q": "doimiy aholi"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["total"] == 2 and [i["id"] for i in d["items"]] == [246, 245]
    first = d["items"][0]
    assert first["name"] == "Doimiy aholi soni (jami)" and first["frequency"] == "A"
    assert first["page_url"] == "https://siat.stat.uz/data/246/" and first["code"] == "2.01.02.0001"
    cat = d["catalog"]
    assert cat["count"] == 8 and cat["cached"] is False and cat["stale"] is False
    assert cat["source_url"] == "https://api.siat.stat.uz/sdmx/json/"
    assert len(calls) == 1

    siat_service.clear_memo()  # next request reads the Postgres cache, not the portal
    cached = c.get("/api/datasets/siat/indicators", params={"q": "246"}).json()["catalog"]
    assert cached["cached"] is True and cached["retrieved_at"][:16] == cat["retrieved_at"][:16]
    assert len(calls) == 1

    expire_cache(session)
    mode["down"] = True
    r = c.get("/api/datasets/siat/indicators", params={"q": "aholi"})
    assert r.status_code == 200 and r.json()["catalog"]["stale"] is True
    assert r.json()["catalog"]["retrieved_at"] == cached["retrieved_at"]  # original date, not "now"


def test_search_without_cache_and_portal_down_is_502(env):
    _, mode, _ = env
    mode["down"] = True
    r = login().get("/api/datasets/siat/indicators", params={"q": "aholi"})
    assert r.status_code == 502 and "SIAT" in r.json()["detail"]


def test_indicator_details(env):
    r = login().get("/api/datasets/siat/indicators/246")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["name"] == "Doimiy aholi soni (jami)" and d["unit"] == "ming kishi"
    assert d["frequency"] == "A" and d["territorial"] is True
    assert (d["first_period"], d["last_period"], d["periods"]) == ("2015", "2022", 8)
    assert {i["code"] for i in d["items"]} == {"1700", "1703", "1706", "1735"}
    assert d["license"] == "CC BY 4.0" and d["page_url"] == "https://siat.stat.uz/data/246/"
    assert login().get("/api/datasets/siat/indicators/999999").status_code == 404


def test_import_creates_dataset_with_siat_provenance_then_uses_cache(env):
    calls, mode, session = env
    c = login()
    r = c.post("/api/datasets/siat", json=BODY)
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["source"] == "siat" and d["rows"] == 12
    assert [col["name"] for col in d["columns"]] == ["Hudud", "Yil", "siat_246"]
    assert d["title"] == "SIAT: Doimiy aholi soni (jami) (3 hudud, 2016–2019)"
    prov = d["provenance"]
    # the keys the web SiatProvenance type and the DOCX SIAT attribution already render
    assert prov["source"] == "siat" and prov["is_sample"] is False
    assert prov["publisher"] == "O‘zbekiston Respublikasi Statistika agentligi"
    assert prov["title"] == "SIAT portali" and prov["url"] == "https://siat.stat.uz"
    assert prov["license"] == "CC BY 4.0"
    assert prov["license_url"] == "https://creativecommons.org/licenses/by/4.0/"
    assert prov["indicators"] == {"2.01.02.0001": "Doimiy aholi soni (jami)"}
    assert prov["pages"] == ["https://siat.stat.uz/data/246/"]
    assert prov["request_urls"] == ["https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_246.json"]
    assert "declared_in" not in prov and prov["via"] == "siat_api"
    assert prov["cached"] is False and prov["stale"] is False and prov["data_version"] == ["2026-11-12"]
    assert prov["level"] == "regions" and prov["items"] == ["1703", "1706", "1735"]
    assert prov["indicator_meta"]["246"]["unit"] == "ming kishi"
    assert re.match(r"^\d{4}-\d{2}-\d{2}T", prov["retrieved_at"])
    assert d["report"][0] == "12 ta qator, 3 ta ustun olindi."
    assert d["report"][1].startswith(
        "Manba: O‘zbekiston Respublikasi Statistika agentligi, SIAT portali (https://siat.stat.uz), "
        "litsenziya CC BY 4.0; ko‘rsatkichlar: 246 — Doimiy aholi soni (jami); olingan: "
    )
    assert d["preview"][0] == ["Andijon viloyati", 2016, 2903.3]

    n = len(calls)
    mode["down"] = True  # same indicator again: from the cache, no request
    r2 = c.post("/api/datasets/siat", json={**BODY, "regions": ["1735"]})
    assert r2.status_code == 201, r2.text
    assert len(calls) == n and r2.json()["provenance"]["cached"] is True
    assert r2.json()["preview"][0][0] == "Qoraqalpog‘iston Respublikasi"
    assert "; keshdan." in r2.json()["report"][1]

    expire_cache(session)  # expired and portal down: the last real copy, clearly flagged
    r3 = c.post("/api/datasets/siat", json=BODY)
    assert r3.status_code == 201, r3.text
    assert r3.json()["provenance"]["stale"] is True and r3.json()["preview"] == d["preview"]
    assert r3.json()["report"][2].startswith("Diqqat: SIAT hozir javob bermadi")

    listed = c.get("/api/datasets").json()
    assert {x["source"] for x in listed} == {"siat"} and len(listed) == 3


def test_import_merges_regional_and_national_indicators(env):
    r = login().post("/api/datasets/siat", json={"indicators": [246, 582], "title": " Aholi va YaIM "})
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["title"] == "Aholi va YaIM"
    assert [col["name"] for col in d["columns"]] == ["Yil", "siat_246", "siat_582"]
    assert d["rows"] == 8 and d["provenance"]["level"] == "republic"
    assert len(d["provenance"]["pages"]) == 2 and len(d["provenance"]["request_urls"]) == 2
    assert any("faqat respublika darajasida" in line for line in d["report"])


def test_import_errors_in_uzbek(env):
    _, mode, _ = env
    c = login()
    r = c.post("/api/datasets/siat", json={"indicators": [999999]})
    assert r.status_code == 404 and "999999" in r.json()["detail"]
    r = c.post("/api/datasets/siat", json={"indicators": [246, 1582]})
    assert r.status_code == 422 and "Turli davriylikdagi" in r.json()["detail"]
    r = c.post("/api/datasets/siat", json={"indicators": [246], "regions": ["Toshkent"]})
    assert r.status_code == 422 and "Hudud kodi" in r.json()["detail"]
    r = c.post("/api/datasets/siat", json={**BODY, "year_from": 2020})
    assert r.status_code == 422 and "yil" in r.json()["detail"]
    assert c.post("/api/datasets/siat", json={"indicators": [1, 2, 3, 4, 5, 6]}).status_code == 422
    assert c.post("/api/datasets/siat", json={"indicators": []}).status_code == 422
    mode["down"] = True  # 582 was never fetched, so there is no cached copy to fall back on
    r = c.post("/api/datasets/siat", json={"indicators": [582]})
    assert r.status_code == 502 and "SIAT" in r.json()["detail"]
    assert c.get("/api/datasets").json() == []


def test_siat_import_is_attributed_in_docx(env):
    """CC BY 4.0: an imported SIAT dataset gets the SIAT source line, the API note and the reference entry."""
    c = login()
    ds = c.post("/api/datasets/siat", json=BODY).json()
    run = c.post("/api/analysis/runs", json={"dataset_id": ds["id"], "tool": "describe", "params": {}})
    assert run.status_code == 201, run.text
    sections = [{"kind": "run", "run_id": run.json()["id"], "include_interpretation": False}]
    r = c.post("/api/reports/docx", json={"title": "SIAT import", "sections": sections})
    assert r.status_code == 200, r.text
    doc = Document(io.BytesIO(r.content))
    body = "\n".join(p.text for p in doc.paragraphs)
    year = ds["provenance"]["retrieved_at"][:4]
    assert (
        "O‘zbekiston Respublikasi Statistika agentligi, SIAT portali (https://siat.stat.uz); litsenziya: "
        f"CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/) (O‘zbekiston Respublikasi Statistika "
        f"agentligi, {year})."
    ) in body
    assert "Ma’lumot SIAT portali e’lon qilgan ochiq JSON fayllardan EconoAI orqali olingan" in body
    assert "Ko‘rsatkichlar: 2.01.02.0001 — Doimiy aholi soni (jami)" in body
    assert "Ko‘rsatkich sahifalari: https://siat.stat.uz/data/246/" in body
    assert "yuklangan fayldagi" not in body
    idx = [p.text for p in doc.paragraphs].index("Foydalanilgan adabiyotlar")
    refs = [p.text for p in doc.paragraphs[idx + 1 :] if p.text]
    assert len(refs) == 1 and refs[0].startswith(
        f"O‘zbekiston Respublikasi Statistika agentligi. ({year}). SIAT portali [Data set]."
    )
    assert json.dumps(ds["provenance"])  # provenance stays plain JSON
