"""World Bank import endpoint on real PostgreSQL; the HTTP side is an httpx MockTransport serving a
recorded Data360 response (tests/fixtures/datasources), so no network is used."""

import asyncio
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth.service import create_user
from app.datasources import service as wb_service
from app.datasources.worldbank import WorldBankClient
from app.main import create_app

pytestmark = pytest.mark.integration
PW = "wb-test-parol-1"
FIX = Path(__file__).parent.parent / "fixtures" / "datasources"
DATA360 = json.loads((FIX / "wb_data360_cpi_uzb_kaz.json").read_text())
V2_INDICATOR = json.loads((FIX / "wb_v2_indicator_cpi.json").read_text())


@pytest.fixture
def env(session, tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    from app.core.config import get_settings

    get_settings.cache_clear()
    session.execute(text("TRUNCATE connector_cache"))
    session.commit()
    create_user(session, "wb@uni.uz", PW)
    calls: list[str] = []
    mode = {"down": False}

    def handler(r: httpx.Request):
        calls.append(str(r.url))
        if mode["down"]:
            return httpx.Response(503)
        if r.url.host == "api.worldbank.org" and "/country/" in r.url.path:
            return httpx.Response(502, text="<html>bad gateway</html>")
        if r.url.host == "api.worldbank.org":
            return httpx.Response(200, json=V2_INDICATOR)
        return httpx.Response(200, json=DATA360)

    fake = WorldBankClient(user_agent="EconoAI/0.1 (test)", retries=0, transport=httpx.MockTransport(handler))
    monkeypatch.setattr(wb_service, "client_from_settings", lambda: fake)
    return calls, mode


def login():
    c = TestClient(create_app())
    assert c.post("/api/auth/login", json={"email": "wb@uni.uz", "password": PW}).status_code == 200
    return c


BODY = {"indicators": ["fp.cpi.totl.zg"], "countries": ["uzb", "KAZ"], "year_from": 2015, "year_to": 2020}


def test_requires_login(env):
    assert TestClient(create_app()).post("/api/datasets/worldbank", json=BODY).status_code == 401


def test_import_creates_dataset_with_provenance_then_uses_cache(env):
    calls, mode = env
    c = login()
    r = c.post("/api/datasets/worldbank", json=BODY)
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["source"] == "worldbank" and d["rows"] == 12
    assert [col["name"] for col in d["columns"]] == ["iso3", "country", "year", "FP.CPI.TOTL.ZG"]
    prov = d["provenance"]
    assert prov["is_sample"] is False and prov["endpoints"] == ["data360"] and prov["license"] == "CC BY 4.0"
    assert (
        prov["cached"] is False
        and prov["stale"] is False
        and prov["indicators"] == {"FP.CPI.TOTL.ZG": "Inflation, consumer prices (annual %)"}
    )
    assert any("World Bank" in line and "CC BY 4.0" in line for line in d["report"])
    first = next(row for row in d["preview"] if row[0] == "KAZ")
    assert first[2] == 2015

    # Second identical import is served from the Postgres cache, even with the API down.
    n = len(calls)
    mode["down"] = True
    r2 = c.post("/api/datasets/worldbank", json=BODY)
    assert r2.status_code == 201, r2.text
    assert len(calls) == n and r2.json()["provenance"]["cached"] is True
    # A fresh cache entry is not stale: no warning.
    assert r2.json()["provenance"]["stale"] is False
    assert not any(line.startswith("Diqqat: World Bank") for line in r2.json()["report"])
    assert r2.json()["preview"] == d["preview"]


def test_service_down_returns_502_in_uzbek(env):
    _, mode = env
    mode["down"] = True
    r = login().post("/api/datasets/worldbank", json=BODY)
    assert r.status_code == 502 and "World Bank" in r.json()["detail"]


def test_bad_inputs(env):
    c = login()
    assert c.post("/api/datasets/worldbank", json={**BODY, "countries": ["UZ"]}).status_code == 422
    assert c.post("/api/datasets/worldbank", json={**BODY, "year_from": 2021}).status_code == 422
    assert c.post("/api/datasets/worldbank", json={**BODY, "indicators": ["A.B"] * 6}).status_code == 422


@pytest.fixture
def filtering_env(session, tmp_path, monkeypatch):
    """Data360 stand-in that answers only what was asked (country / years / indicator) from the recorded
    response, so a cache-key collision would show up as wrong rows in the dataset."""
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    from app.core.config import get_settings

    get_settings.cache_clear()
    session.execute(text("TRUNCATE connector_cache"))
    session.commit()
    create_user(session, "wb@uni.uz", PW)
    calls: list[str] = []

    def handler(r: httpx.Request):
        calls.append(str(r.url))
        if r.url.host == "api.worldbank.org" and "/country/" in r.url.path:
            return httpx.Response(502)
        if r.url.host == "api.worldbank.org":
            return httpx.Response(200, json=V2_INDICATOR)
        q = r.url.params
        areas = set(q["REF_AREA"].split(","))
        y1, y2 = int(q["timePeriodFrom"]), int(q["timePeriodTo"])
        rows = [
            v
            for v in DATA360["value"]
            if v["INDICATOR"] == q["INDICATOR"]
            and v["REF_AREA"] in areas
            and y1 <= int(v["TIME_PERIOD"]) <= y2
        ]
        return httpx.Response(200, json={**DATA360, "count": len(rows), "value": rows})

    fake = WorldBankClient(user_agent="EconoAI/0.1 (test)", retries=0, transport=httpx.MockTransport(handler))
    monkeypatch.setattr(wb_service, "client_from_settings", lambda: fake)
    return calls


def values(d):
    return sorted((row[0], row[2], row[3]) for row in d["preview"])


def test_cache_keys_never_collide_and_repeats_are_identical(filtering_env, session):
    calls = filtering_env
    c = login()
    expected = {(v["REF_AREA"], int(v["TIME_PERIOD"])): float(v["OBS_VALUE"]) for v in DATA360["value"]}
    uzb = c.post("/api/datasets/worldbank", json={**BODY, "countries": ["UZB"]}).json()
    kaz = c.post("/api/datasets/worldbank", json={**BODY, "countries": ["KAZ"]}).json()
    short = c.post("/api/datasets/worldbank", json={**BODY, "year_from": 2018}).json()
    both = c.post("/api/datasets/worldbank", json={**BODY, "countries": ["KAZ", "UZB"]}).json()
    assert {r[0] for r in uzb["preview"]} == {"UZB"} and {r[0] for r in kaz["preview"]} == {"KAZ"}
    assert {r[2] for r in short["preview"]} == {2018, 2019, 2020}
    for d in (uzb, kaz, short, both):
        assert d["provenance"]["cached"] is False
        assert all(v == pytest.approx(expected[(iso, y)]) for iso, y, v in values(d))
    assert session.execute(text("SELECT count(*) FROM connector_cache")).scalar() == 4

    # Same request again (country order and case differ): served from cache, identical values.
    n = len(calls)
    again = c.post("/api/datasets/worldbank", json={**BODY, "countries": ["kaz", "UZB"]}).json()
    assert len(calls) == n and again["provenance"]["cached"] is True
    assert values(again) == values(both)


def test_provenance_records_indicator_metadata_and_coverage(filtering_env):
    c = login()
    body = {**BODY, "countries": ["UZB", "TJK"], "year_from": 2014, "year_to": 2020}
    r = c.post("/api/datasets/worldbank", json=body)
    assert r.status_code == 201, r.text
    d = r.json()
    meta = d["provenance"]["indicator_meta"]["FP.CPI.TOTL.ZG"]
    assert meta["endpoint"] == "data360" and meta["unit_code"] == "PC_A" and meta["cached"] is False
    assert meta["source_id"] == "2" and meta["retrieved_at"].startswith("20")
    assert meta["source_organization"].startswith("International Financial Statistics")
    report = "\n".join(d["report"])
    assert "umuman qiymat yo‘q: TJK" in report  # requested country without data is not silently dropped
    assert "UZB: 2014" in report  # year outside the recorded data is reported, not filled
    col = next(x for x in d["columns"] if x["name"] == "FP.CPI.TOTL.ZG")
    assert col["note"] == "Inflation, consumer prices (annual %) [PC_A]"


@pytest.fixture
def hanging_env(session, tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    from app.core.config import get_settings

    get_settings.cache_clear()
    session.execute(text("TRUNCATE connector_cache"))
    session.commit()
    create_user(session, "wb@uni.uz", PW)
    mode = {"hang": False}

    async def handler(r: httpx.Request):
        if mode["hang"]:
            await asyncio.sleep(5)  # World Bank accepts the connection and never answers in time
        if r.url.host == "api.worldbank.org" and "/country/" in r.url.path:
            return httpx.Response(502)
        if r.url.host == "api.worldbank.org":
            return httpx.Response(200, json=V2_INDICATOR)
        return httpx.Response(200, json=DATA360)

    fake = WorldBankClient(user_agent="EconoAI/0.1 (test)", retries=0, transport=httpx.MockTransport(handler))
    monkeypatch.setattr(wb_service, "client_from_settings", lambda: fake)
    monkeypatch.setattr(wb_service, "IMPORT_DEADLINE_SECONDS", 0.5)
    return mode


def test_hanging_world_bank_hits_the_import_deadline_then_stale_cache_is_used(hanging_env, session):
    mode = hanging_env
    c = login()
    mode["hang"] = True
    r = c.post("/api/datasets/worldbank", json=BODY)
    assert r.status_code == 502 and "soniya ichida javob bermadi" in r.json()["detail"]

    mode["hang"] = False
    first = c.post("/api/datasets/worldbank", json=BODY).json()
    session.execute(text("UPDATE connector_cache SET expires_at = now() - interval '1 hour'"))
    session.commit()
    mode["hang"] = True
    r = c.post("/api/datasets/worldbank", json=BODY)
    assert r.status_code == 201, r.text  # expired but real response, served because the live call timed out
    assert r.json()["provenance"]["cached"] is True and r.json()["preview"] == first["preview"]
    assert r.json()["provenance"]["stale"] is True
