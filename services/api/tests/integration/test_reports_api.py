"""DOCX report API on real PostgreSQL: stored runs + saved works -> .docx, reopened with python-docx.

Data is a synthetic CSV (rule 6). One dataset is relabelled as a World Bank import inside the test DB to
exercise the data-source citation; Crossref answers from recorded fixtures.
"""

import io
import json
from pathlib import Path

import httpx
import numpy as np
import pytest
from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth.service import create_user
from app.connectors.crossref import CrossrefConnector
from app.main import create_app
from app.references.deps import get_crossref

pytestmark = pytest.mark.integration
PW = "rep-test-parol-1"
FIX = Path(__file__).resolve().parents[1] / "fixtures" / "references"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def make_csv() -> bytes:
    rng = np.random.default_rng(5)
    lines = ["yil,pul_massasi,inflyatsiya"]
    for i, year in enumerate(range(2000, 2022)):
        m = 20 + i + rng.normal(0, 1)
        lines.append(f"{year},{m:.4f},{2 + 0.4 * m + rng.normal(0, 0.5):.4f}")
    return "\n".join(lines).encode()


@pytest.fixture
def env(session, migrated_db, tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    from app.core.config import get_settings

    get_settings.cache_clear()
    with migrated_db.begin() as c:
        c.execute(text("TRUNCATE connector_cache"))
    create_user(session, "r1@uni.uz", PW)
    create_user(session, "r2@uni.uz", PW)
    return migrated_db


def crossref_conn() -> CrossrefConnector:
    body = (FIX / "crossref_10_1016_j_worlddev_2010_10_006.json").read_bytes()
    conn = CrossrefConnector(
        user_agent="t", transport=httpx.MockTransport(lambda r: httpx.Response(200, content=body))
    )
    conn.min_interval_seconds = 0
    return conn


def login(email="r1@uni.uz") -> TestClient:
    app = create_app()
    app.dependency_overrides[get_crossref] = crossref_conn
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"email": email, "password": PW}).status_code == 200
    return c


def setup_content(c: TestClient, engine) -> dict:
    r = c.post(
        "/api/datasets",
        params={"filename": "pul.csv", "title": "Pul massasi va inflyatsiya"},
        content=make_csv(),
        headers={"content-type": "application/octet-stream"},
    )
    assert r.status_code == 201, r.text
    ds = r.json()["id"]
    ols = c.post(
        "/api/analysis/runs",
        json={"dataset_id": ds, "tool": "ols", "params": {"y": "inflyatsiya", "x": ["pul_massasi"]}},
    ).json()
    fc = c.post(
        "/api/analysis/runs",
        json={
            "dataset_id": ds,
            "tool": "forecast",
            "params": {"value": "inflyatsiya", "time": "yil", "horizon": 3},
        },
    ).json()
    desc = c.post("/api/analysis/runs", json={"dataset_id": ds, "tool": "describe", "params": {}}).json()
    r2 = ols["result"]["summary"]["r_squared"]
    interp = (
        f"Model **yaxshi** mos keladi: R² = {r2:.2f}. "
        "Pul massasi 1 birlikka oshsa, inflyatsiya 9.99 ga oshadi."
    )
    meta = {
        "provider": "ollama",
        "model": "test-model",
        "locality": "local",
        "check": {"checked": 3, "verified": [f"{r2:.2f}", "1"], "unverified": ["9.99"]},
    }
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE analysis_runs SET interpretation=:t, "
                "interpretation_meta=CAST(:m AS jsonb) WHERE id=:id"
            ),
            {"t": interp, "m": json.dumps(meta), "id": ols["id"]},
        )
        prov = {
            "source": "worldbank",
            "retrieved_at": "2026-12-18T09:00:00+00:00",
            "indicators": {"FP.CPI.TOTL.ZG": "Inflation, consumer prices (annual %)"},
            "countries": ["UZB"],
            "years": [2000, 2021],
            "license": "CC BY 4.0",
            "is_sample": False,
        }
        conn.execute(
            text(
                "UPDATE datasets SET source='worldbank', provenance=CAST(:p AS jsonb) "
                "WHERE id=CAST(:id AS uuid)"
            ),
            {"p": json.dumps(prov), "id": ds},
        )
    saved = c.post("/api/library/doi", json={"doi": "10.1016/j.worlddev.2010.10.006"})
    assert saved.status_code == 201, saved.text
    return {"ds": ds, "ols": ols["id"], "fc": fc["id"], "desc": desc["id"], "ref": saved.json()["id"]}


def spec(ids: dict, style="apa") -> dict:
    return {
        "title": "Inflyatsiya va pul massasi",
        "author": "Tadqiqotchi",
        "style": style,
        "sections": [
            {
                "kind": "text",
                "heading": "Kirish",
                "body": "Maqsad: bog‘liqlikni baholash.\n\n- birinchi\n- ikkinchi",
            },
            {"kind": "run", "run_id": ids["ols"]},
            {"kind": "run", "run_id": ids["fc"], "heading": "Prognoz"},
            {"kind": "run", "run_id": ids["desc"], "include_interpretation": False},
        ],
        "references": [ids["ref"]],
    }


def text_of(doc) -> str:
    return "\n".join(p.text for p in doc.paragraphs)


def test_docx_report_contents_apa(env):
    c = login()
    ids = setup_content(c, env)
    r = c.post("/api/reports/docx", json=spec(ids))
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == DOCX
    assert "attachment;" in r.headers["content-disposition"] and ".docx" in r.headers["content-disposition"]
    doc = Document(io.BytesIO(r.content))
    body = text_of(doc)
    assert doc.core_properties.title == "Inflyatsiya va pul massasi"
    headings = [p.text for p in doc.paragraphs if p.style.name.startswith("Heading 1")]
    assert headings[:3] == ["1. Kirish", "2. OLS regressiya: Pul massasi va inflyatsiya", "3. Prognoz"]
    assert headings[-1] == "Foydalanilgan adabiyotlar"
    assert len(doc.inline_shapes) == 2  # OLS scatter + forecast; describe has no chart
    assert "1-rasm. Kuzatuvlar va OLS chizig‘i" in body and "2-rasm. Prognoz va ishonch oralig‘i" in body
    assert "1-jadval. Asosiy ko‘rsatkichlar" in body
    assert len(doc.tables) >= 6
    # World Bank provenance and in-text citation, AI interpretation marked and checked
    assert "World Bank, World Development Indicators (CC BY 4.0) (World Bank, 2026)." in body
    assert "AI sharhi (avtomatik yaratilgan)" in body
    assert "Model: ollama / test-model (lokal)" in body
    assert "ularga ishonmang" in body and "9.99" in body
    highlighted = [
        r.text for p in doc.paragraphs for r in p.runs if r.font.highlight_color == WD_COLOR_INDEX.YELLOW
    ]
    assert highlighted == ["9.99"]
    bold = [r.text for p in doc.paragraphs for r in p.runs if r.bold and r.text == "yaxshi"]
    assert bold == ["yaxshi"]
    # reference list: alphabetical, APA, includes data source and software
    idx = [p.text for p in doc.paragraphs].index("Foydalanilgan adabiyotlar")
    refs = [p.text for p in doc.paragraphs[idx + 1 :] if p.text]
    assert [x.split(",")[0].split(".")[0] for x in refs] == ["Combes", "Seabold", "World Bank"]
    assert refs[0].endswith("https://doi.org/10.1016/j.worlddev.2010.10.006")
    assert refs[2].startswith(
        "World Bank. (2026). World Development Indicators [Data set]. Retrieved December 18"
    )


def test_docx_report_gost_numbered_and_citation_number(env):
    c = login()
    ids = setup_content(c, env)
    r = c.post("/api/reports/docx", json=spec(ids, "gost"))
    assert r.status_code == 200, r.text
    doc = Document(io.BytesIO(r.content))
    body = text_of(doc)
    idx = [p.text for p in doc.paragraphs].index("Foydalanilgan adabiyotlar")
    refs = [p.text for p in doc.paragraphs[idx + 1 :] if p.text]
    assert refs[0].startswith("1. Combes, J.-L. Remittances")
    assert refs[2].startswith("3. World Development Indicators : [Data set] / World Bank.")
    assert "(CC BY 4.0) [3]." in body


def test_report_errors_and_ownership(env):
    c = login()
    ids = setup_content(c, env)
    other = login("r2@uni.uz")
    assert other.post("/api/reports/docx", json=spec(ids)).status_code == 404
    bad = spec(ids)
    bad["sections"] = [{"kind": "run", "run_id": 999999}]
    r = c.post("/api/reports/docx", json=bad)
    assert r.status_code == 404 and "#999999" in r.json()["detail"]
    bad = spec(ids)
    bad["references"] = ["00000000-0000-0000-0000-000000000000"]
    assert c.post("/api/reports/docx", json=bad).status_code == 404
    bad = spec(ids)
    bad["sections"] = [{"kind": "run", "run_id": ids["ols"]}] * 21
    assert c.post("/api/reports/docx", json=bad).status_code == 422
    assert c.post("/api/reports/docx", json={**spec(ids), "sections": []}).status_code == 422
    assert TestClient(create_app()).post("/api/reports/docx", json=spec(ids)).status_code == 401


def test_text_only_report_without_software_citations(env):
    c = login()
    r = c.post(
        "/api/reports/docx",
        json={"title": "Faqat matn", "sections": [{"kind": "text", "heading": "Xulosa", "body": "Matn."}]},
    )
    assert r.status_code == 200
    doc = Document(io.BytesIO(r.content))
    assert "Foydalanilgan adabiyotlar" not in text_of(doc)
    assert len(doc.inline_shapes) == 0


def test_time_series_tests_cite_statsmodels(env):
    """ADF (unit_root) and Granger are computed with statsmodels, so a report with only those runs must cite
    it too (it used to be cited only for ols/forecast)."""
    c = login()
    r = c.post(
        "/api/datasets",
        params={"filename": "pul.csv", "title": "Pul massasi va inflyatsiya"},
        content=make_csv(),
        headers={"content-type": "application/octet-stream"},
    )
    ds = r.json()["id"]
    adf = c.post(
        "/api/analysis/runs",
        json={"dataset_id": ds, "tool": "unit_root", "params": {"columns": ["inflyatsiya"], "time": "yil"}},
    )
    assert adf.status_code == 201, adf.text
    gr = c.post(
        "/api/analysis/runs",
        json={
            "dataset_id": ds,
            "tool": "granger",
            "params": {"y": "inflyatsiya", "x": "pul_massasi", "time": "yil", "max_lag": 1},
        },
    )
    assert gr.status_code == 201, gr.text
    for run_id in (adf.json()["id"], gr.json()["id"]):
        body = {"title": "Vaqt qatorlari", "sections": [{"kind": "run", "run_id": run_id}]}
        doc = Document(io.BytesIO(c.post("/api/reports/docx", json=body).content))
        assert "Seabold, S., & Perktold, J. (2010)" in text_of(doc)
        body["include_software"] = False
        doc = Document(io.BytesIO(c.post("/api/reports/docx", json=body).content))
        assert "Seabold" not in text_of(doc)


def test_var_irf_and_johansen_runs_appear_as_tables_and_chart(env):
    """VAR, IRF and Johansen results are rendered like the other tools: Uzbek table captions and column
    headers, the IRF chart as a picture, statsmodels cited (22 annual observations of the fixture)."""
    c = login()
    ds = c.post(
        "/api/datasets",
        params={"filename": "pul.csv", "title": "Pul massasi va inflyatsiya"},
        content=make_csv(),
        headers={"content-type": "application/octet-stream"},
    ).json()["id"]
    cols = ["pul_massasi", "inflyatsiya"]
    calls = {
        "var": {"columns": cols, "time": "yil"},
        "irf": {"columns": cols, "time": "yil", "horizon": 4},
        "cointegration": {"columns": cols, "time": "yil"},
    }
    ids = {}
    for tool, params in calls.items():
        r = c.post("/api/analysis/runs", json={"dataset_id": ds, "tool": tool, "params": params})
        assert r.status_code == 201, r.text
        ids[tool] = r.json()["id"]
    body = {"title": "VAR", "sections": [{"kind": "run", "run_id": i} for i in ids.values()]}
    r = c.post("/api/reports/docx", json=body)
    assert r.status_code == 200, r.text
    doc = Document(io.BytesIO(r.content))
    text = text_of(doc)
    for caption in (
        "VAR koeffitsientlari (tenglamalar bo‘yicha)",
        "VAR barqarorligi: xarakteristik ildizlar",
        "Lag tanlash: axborot mezonlari",
        "Impuls javoblari: qisqacha",
        "Johansen testi: trace",
        "Johansen testi: maksimal xos qiymat",
        "Impuls javoblari va 95% ishonch oralig‘i",
    ):
        assert caption in text, caption
    headers = {cell.text for t in doc.tables for cell in t.rows[0].cells}
    assert {"Tenglama", "Zarba (impuls)", "Javob", "Xos qiymat", "Kritik 5%"} <= headers
    assert not {"impulse", "equation", "eigenvalue", "rank_trace"} & headers
    assert len(doc.inline_shapes) == 1  # only the IRF run has a chart
    assert "Seabold, S., & Perktold, J. (2010)" in text


def siat_workbook() -> bytes:
    """Synthetic table (rule 6) in a workbook that declares SIAT / CC BY 4.0 in a «Manba» sheet (R-5)."""
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Respublika"
    ws.append(["yil", "pul_massasi", "inflyatsiya"])
    for line in make_csv().decode().splitlines()[1:]:
        y, m, i = line.split(",")
        ws.append([int(y), float(m), float(i)])
    ms = wb.create_sheet("Manba")
    for row in [
        ("Maydon", "Qiymat"),
        ("Manba", "O‘zbekiston Respublikasi Statistika agentligi, SIAT portali (https://siat.stat.uz)"),
        ("Litsenziya", "CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)"),
        ("Yuklab olingan sana", "2026-12-19"),
        ("inflyatsiya: nomi", "Sinov ko‘rsatkichi"),
        ("inflyatsiya: kodi", "9.99.99.0001"),
        ("inflyatsiya: sahifa", "https://siat.stat.uz/data/1/"),
    ]:
        ms.append(list(row))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_siat_dataset_is_cited_with_cc_by_attribution(env):
    """R-5: a report on a dataset whose file declares SIAT lists SIAT (title, URL, CC BY 4.0, changes) in the
    source line and in the reference list; a plain upload in the same report keeps its old source line."""
    c = login()
    r = c.post(
        "/api/datasets",
        params={"filename": "respublika.xlsx", "title": "Respublika"},
        content=siat_workbook(),
        headers={"content-type": "application/octet-stream"},
    )
    assert r.status_code == 201, r.text
    ds = r.json()
    assert ds["source"] == "upload" and ds["provenance"]["source"] == "siat"
    assert ds["provenance"]["license"] == "CC BY 4.0" and ds["provenance"]["long_format"] is False
    assert ds["report"][0].startswith("Manba: O‘zbekiston Respublikasi Statistika agentligi, SIAT portali")
    plain = c.post(
        "/api/datasets",
        params={"filename": "pul.csv", "title": "Pul"},
        content=make_csv(),
        headers={"content-type": "application/octet-stream"},
    ).json()
    assert plain["provenance"] is None
    runs = []
    for d in (ds["id"], plain["id"]):
        run = c.post("/api/analysis/runs", json={"dataset_id": d, "tool": "describe", "params": {}})
        assert run.status_code == 201, run.text
        runs.append(run.json()["id"])
    sections = [{"kind": "run", "run_id": x, "include_interpretation": False} for x in runs]

    doc = Document(
        io.BytesIO(c.post("/api/reports/docx", json={"title": "SIAT", "sections": sections}).content)
    )
    body = text_of(doc)
    assert (
        "SIAT portali (https://siat.stat.uz); litsenziya: CC BY 4.0 "
        "(https://creativecommons.org/licenses/by/4.0/) "
        "(O‘zbekiston Respublikasi Statistika agentligi, 2026)."
    ) in body
    assert "Manba yuklangan fayldagi «Manba» varag‘ida ko‘rsatilgan (fayl: respublika.xlsx)" in body
    assert "Ko‘rsatkichlar: 9.99.99.0001 — Sinov ko‘rsatkichi" in body
    assert "O‘zgartirishlar: EconoAI faylni o‘qib tozalagan" in body
    assert "Foydalanuvchi yuklagan fayl: pul.csv." in body  # the plain upload is unchanged
    idx = [p.text for p in doc.paragraphs].index("Foydalanilgan adabiyotlar")
    refs = [p.text for p in doc.paragraphs[idx + 1 :] if p.text]
    assert refs == [
        "O‘zbekiston Respublikasi Statistika agentligi. (2026). SIAT portali [Data set]. "
        "Retrieved December 19, 2026, from https://siat.stat.uz"
    ]

    gost = {"title": "SIAT", "style": "gost", "sections": sections}
    doc = Document(io.BytesIO(c.post("/api/reports/docx", json=gost).content))
    idx = [p.text for p in doc.paragraphs].index("Foydalanilgan adabiyotlar")
    refs = [p.text for p in doc.paragraphs[idx + 1 :] if p.text]
    assert refs == [
        "1. SIAT portali : [Data set] / O‘zbekiston Respublikasi Statistika agentligi. – Toshkent : "
        "O‘zbekiston Respublikasi Statistika agentligi, 2026. – URL: https://siat.stat.uz "
        "(murojaat sanasi: 19.12.2026)."
    ]
    assert "(https://creativecommons.org/licenses/by/4.0/) [1]." in text_of(doc)
