"""IMF WEO connector endpoints on real PostgreSQL (ADR-021). The HTTP side is an httpx MockTransport serving
recorded real IMF responses (tests/fixtures/datasources/imf), so no network is used."""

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
from app.datasources import imf_service
from app.datasources.imf import ImfClient
from app.main import create_app

pytestmark = pytest.mark.integration
PW = "imf-test-parol-1"
FIX = Path(__file__).resolve().parents[1] / "fixtures" / "datasources" / "imf"
DATA_RE = re.compile(r"/data/IMF\.RES,WEO/([A-Z+]+)\.([A-Z0-9_]+)\.A$")


@pytest.fixture
def env(session, tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    from app.core.config import get_settings

    get_settings.cache_clear()
    session.execute(text("TRUNCATE connector_cache"))
    session.commit()
    imf_service.clear_memo()
    create_user(session, "imf@uni.uz", PW)
    calls: list[str] = []
    mode = {"down": False}

    def handler(r: httpx.Request):
        calls.append(str(r.url))
        if mode["down"]:
            return httpx.Response(503)
        path = r.url.path
        if path.endswith("/codelist/IMF.RES/CL_WEO_INDICATOR/latest"):
            return httpx.Response(200, content=(FIX / "cl_weo_indicator_trimmed.json").read_bytes())
        if path.endswith("/codelist/IMF.RES/CL_WEO_COUNTRY/latest"):
            return httpx.Response(200, content=(FIX / "cl_weo_country_trimmed.json").read_bytes())
        if "/availableconstraint/IMF.RES,WEO/UZB..A/" in path:
            return httpx.Response(200, content=(FIX / "availability_uzb.json").read_bytes())
        m = DATA_RE.search(path)
        if m:
            f = FIX / f"weo_{m.group(2)}_{m.group(1).replace('+', '-')}.xml"
            if not f.exists():  # what the IMF answers for a key without data: 200 and no series
                f = FIX / "weo_NOTACODE_UZB.xml"
            return httpx.Response(200, content=f.read_bytes())
        return httpx.Response(404)

    fake = ImfClient(user_agent="EconoAI/0.1 (test)", retries=0, transport=httpx.MockTransport(handler))
    monkeypatch.setattr(imf_service, "client_from_settings", lambda: fake)
    yield calls, mode, session
    imf_service.clear_memo()


def login() -> TestClient:
    c = TestClient(create_app())
    assert c.post("/api/auth/login", json={"email": "imf@uni.uz", "password": PW}).status_code == 200
    return c


def expire_cache(session) -> None:
    session.execute(text("UPDATE connector_cache SET expires_at = now() - interval '1 hour'"))
    session.commit()
    imf_service.clear_memo()


BODY = {
    "indicators": ["NGDP_RPCH", "PCPIPCH"],
    "countries": ["UZB", "KAZ"],
    "year_from": 2016,
    "year_to": 2030,
}


def test_requires_login(env):
    c = TestClient(create_app())
    assert c.get("/api/datasets/imf/indicators", params={"q": "gdp"}).status_code == 401
    assert c.get("/api/datasets/imf/indicators/NGDP_RPCH").status_code == 401
    assert c.post("/api/datasets/imf", json=BODY).status_code == 401


def test_search_marks_availability_uses_cache_and_serves_stale(env):
    calls, mode, session = env
    c = login()
    r = c.get("/api/datasets/imf/indicators", params={"q": "unemployment"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["total"] == 1 and d["items"][0]["code"] == "LUR" and d["items"][0]["available"] is True
    assert d["catalog"]["count"] == 9 and d["catalog"]["countries"] == 5 and d["catalog"]["cached"] is False
    assert d["availability"]["country"] == "UZB" and d["availability"]["count"] == 38
    assert len(calls) == 3  # two codelists + availability
    oil = c.get("/api/datasets/imf/indicators", params={"q": "POILBRE"}).json()["items"][0]
    assert oil["code"] == "POILBRE" and oil["available"] is False
    assert len(calls) == 3

    imf_service.clear_memo()  # next request reads the Postgres cache, not the API
    cached = c.get("/api/datasets/imf/indicators", params={"q": "gdp"}).json()
    assert cached["catalog"]["cached"] is True and cached["availability"]["cached"] is True
    assert len(calls) == 3

    expire_cache(session)
    mode["down"] = True
    r = c.get("/api/datasets/imf/indicators", params={"q": "gdp"})
    assert r.status_code == 200 and r.json()["catalog"]["stale"] is True
    assert r.json()["catalog"]["retrieved_at"] == cached["catalog"]["retrieved_at"]  # original date


def test_unknown_availability_is_not_fatal(env):
    r = login().get("/api/datasets/imf/indicators", params={"q": "gdp", "country": "KGZ"})
    assert r.status_code == 200, (
        r.text
    )  # no recorded KGZ availability (404): the mark is unknown, search works
    assert r.json()["availability"] is None and r.json()["items"][0]["available"] is None


def test_search_without_cache_and_api_down_is_502(env):
    _, mode, _ = env
    mode["down"] = True
    r = login().get("/api/datasets/imf/indicators", params={"q": "gdp"})
    assert r.status_code == 502 and "IMF" in r.json()["detail"]


def test_indicator_details_per_country(env):
    r = login().get("/api/datasets/imf/indicators/ngdp_rpch", params={"countries": "UZB,KAZ"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["code"] == "NGDP_RPCH" and d["unit_code"] == "PT" and d["scale_note"] is None
    uzb = next(x for x in d["countries"] if x["iso3"] == "UZB")
    assert (uzb["first_year"], uzb["last_year"], uzb["latest_actual"]) == (1992, 2031, 2025)
    assert uzb["projection_years"] == list(range(2026, 2032)) and uzb["name"] == "Uzbekistan, Republic of"
    assert (
        d["data_version"] == "2026-10-13T02:00:00Z"
        and d["url"] == "https://data.imf.org/en/datasets/IMF.RES:WEO"
    )
    assert d["attribution"] == (
        "Source: International Monetary Fund, World Economic Outlook (WEO), https://data.imf.org/en/datasets/IMF.RES:WEO"
    )
    assert login().get("/api/datasets/imf/indicators/NOTACODE").status_code == 404
    r = login().get("/api/datasets/imf/indicators/NGDP_RPCH", params={"countries": "XXX"})
    assert r.status_code == 422 and "XXX" in r.json()["detail"]


def test_import_creates_dataset_with_imf_provenance_then_uses_cache(env):
    calls, mode, session = env
    c = login()
    r = c.post("/api/datasets/imf", json=BODY)
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["source"] == "imf"
    assert [col["name"] for col in d["columns"]] == [
        "iso3",
        "country",
        "year",
        "imf_NGDP_RPCH",
        "imf_PCPIPCH",
    ]
    # actual data only: KAZ 2016–2024 (9), UZB 2016–2025 (10)
    assert d["rows"] == 19
    assert d["title"] == "IMF WEO: NGDP_RPCH, PCPIPCH (UZB, KAZ, 2016–2025)"
    prov = d["provenance"]
    assert prov["source"] == "imf" and prov["is_sample"] is False and prov["via"] == "imf_sdmx_api"
    assert (
        prov["publisher"] == "International Monetary Fund" and prov["title"] == "World Economic Outlook (WEO)"
    )
    assert prov["url"] == "https://data.imf.org/en/datasets/IMF.RES:WEO"
    assert prov["license_url"] == "https://www.imf.org/en/about/copyright-and-terms"
    assert prov["attribution"].startswith("Source: International Monetary Fund, World Economic Outlook (WEO)")
    assert prov["indicators"]["NGDP_RPCH"] == "Gross domestic product (GDP), Constant prices, Percent change"
    assert prov["request_urls"] == [
        "https://api.imf.org/external/sdmx/2.1/data/IMF.RES,WEO/KAZ+UZB.NGDP_RPCH.A",
        "https://api.imf.org/external/sdmx/2.1/data/IMF.RES,WEO/KAZ+UZB.PCPIPCH.A",
    ]
    meta = prov["indicator_meta"]["NGDP_RPCH"]
    assert meta["column"] == "imf_NGDP_RPCH" and meta["latest_actual"] == {"UZB": 2025, "KAZ": 2024}
    assert meta["projection_years_dropped"] == {"KAZ": "2025–2030", "UZB": "2026–2030"}
    assert prov["include_projections"] is False and prov["years"] == [2016, 2025]
    assert prov["data_version"] == ["2026-10-13T02:00:00Z"] and prov["cached"] is False
    assert re.match(r"^\d{4}-\d{2}-\d{2}T", prov["retrieved_at"])
    assert d["report"][0] == "19 ta qator, 5 ta ustun olindi."
    assert d["report"][1].startswith(
        "Manba: International Monetary Fund, World Economic Outlook (WEO), "
        "https://data.imf.org/en/datasets/IMF.RES:WEO; foydalanish shartlari: "
        "https://www.imf.org/en/about/copyright-and-terms; ko‘rsatkichlar: NGDP_RPCH — "
    )
    assert d["preview"][0][:3] == ["KAZ", "Kazakhstan, Republic of", 2016]

    n = len(calls)
    mode["down"] = True  # same indicators again: from the cache, no request
    r2 = c.post("/api/datasets/imf", json={**BODY, "include_projections": True})
    assert r2.status_code == 201, r2.text
    assert len(calls) == n and r2.json()["provenance"]["cached"] is True
    assert r2.json()["rows"] == 30 and "; keshdan." in r2.json()["report"][1]
    assert r2.json()["provenance"]["indicator_meta"]["NGDP_RPCH"]["projection_years_included"] == {
        "KAZ": "2025–2030",
        "UZB": "2026–2030",
    }

    expire_cache(session)  # expired and API down: the last real copy, clearly flagged
    r3 = c.post("/api/datasets/imf", json=BODY)
    assert r3.status_code == 201, r3.text
    assert r3.json()["provenance"]["stale"] is True and r3.json()["preview"] == d["preview"]
    assert r3.json()["report"][2].startswith("Diqqat: IMF hozir javob bermadi")


def test_import_errors_in_uzbek(env):
    _, mode, _ = env
    c = login()
    r = c.post("/api/datasets/imf", json={"indicators": ["NOTACODE"]})
    assert r.status_code == 404 and "NOTACODE" in r.json()["detail"]
    r = c.post("/api/datasets/imf", json={"indicators": ["NGDP RPCH"]})
    assert r.status_code == 422 and "kodi noto‘g‘ri" in r.json()["detail"]
    r = c.post("/api/datasets/imf", json={"indicators": ["NGDP_RPCH"], "countries": ["XYZ"]})
    assert r.status_code == 422 and "XYZ" in r.json()["detail"]
    r = c.post("/api/datasets/imf", json={"indicators": ["NGDP_RPCH"], "year_from": 2020, "year_to": 2010})
    assert r.status_code == 422 and "yil" in r.json()["detail"]
    r = c.post(
        "/api/datasets/imf",
        json={"indicators": ["NGDP_RPCH"], "countries": ["UZB", "KAZ"], "year_from": 1980, "year_to": 1985},
    )
    assert r.status_code == 404 and "qiymatlar yo‘q" in r.json()["detail"]
    assert c.post("/api/datasets/imf", json={"indicators": ["A", "B", "C", "D", "E", "F"]}).status_code == 422
    assert c.post("/api/datasets/imf", json={"indicators": []}).status_code == 422
    mode["down"] = True  # LUR was never fetched, so there is no cached copy to fall back on
    r = c.post("/api/datasets/imf", json={"indicators": ["LUR"]})
    assert r.status_code == 502 and "IMF" in r.json()["detail"]
    assert c.get("/api/datasets").json() == []


def test_imf_import_is_attributed_in_docx(env):
    """IMF terms: "Source: International Monetary Fund, Database Name, <link>", plus the reference entry."""
    c = login()
    ds = c.post("/api/datasets/imf", json={**BODY, "include_projections": True}).json()
    run = c.post("/api/analysis/runs", json={"dataset_id": ds["id"], "tool": "describe", "params": {}})
    assert run.status_code == 201, run.text
    sections = [{"kind": "run", "run_id": run.json()["id"], "include_interpretation": False}]
    r = c.post("/api/reports/docx", json={"title": "IMF import", "sections": sections})
    assert r.status_code == 200, r.text
    doc = Document(io.BytesIO(r.content))
    body = "\n".join(p.text for p in doc.paragraphs)
    year = ds["provenance"]["retrieved_at"][:4]
    assert (
        "International Monetary Fund, World Economic Outlook (WEO), "
        "https://data.imf.org/en/datasets/IMF.RES:WEO; foydalanish shartlari: "
        f"https://www.imf.org/en/about/copyright-and-terms (International Monetary Fund, {year})."
    ) in body
    assert "Ma’lumot IMF ning ochiq SDMX API sidan (api.imf.org) EconoAI orqali olingan" in body
    assert "Ko‘rsatkichlar: NGDP_RPCH — Gross domestic product (GDP), Constant prices, Percent change" in body
    assert "Mamlakatlar: UZB, KAZ" in body
    assert (
        "IMF xodimlari prognozi (haqiqiy ma’lumot emas) kiritilgan yillar: NGDP_RPCH — KAZ: 2025–2030" in body
    )
    assert "qiymatlar va ularning masshtabi o‘zgartirilmagan" in body
    idx = [p.text for p in doc.paragraphs].index("Foydalanilgan adabiyotlar")
    refs = [p.text for p in doc.paragraphs[idx + 1 :] if p.text]
    assert len(refs) == 1 and refs[0].startswith(
        f"International Monetary Fund. ({year}). World Economic Outlook (WEO) [Data set]."
    )
    assert json.dumps(ds["provenance"])
