"""API contract: real responses against the TypeScript types the web client declares (apps/web/src/lib/api.ts,
deepResearch.ts — read only). Required fields must be present and literal-union fields must hold a declared
value. Real PostgreSQL; synthetic data generated here (rule 6); the LLM is a test fake; no network.
"""

import json
import re
from io import BytesIO

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.auth.service import create_user
from app.connectors.openalex import OpenAlexConnector
from app.core.config import Settings
from app.llm.router import ProviderHealthBook
from app.llm.runtime import LLMRuntime, get_llm_runtime
from app.main import create_app
from app.search.deps import get_connectors
from tests.contract.ts_types import interface, literal_union, read_lib, shape_errors
from tests.fakes import FakeProvider

pytestmark = pytest.mark.integration
PW = "shape-test-parol-1"
API = read_lib("api.ts")
DEEP = read_lib("deepResearch.ts")
FIX = __import__("pathlib").Path(__file__).resolve().parents[1] / "fixtures"


def no_network(req: httpx.Request) -> httpx.Response:
    raise AssertionError(f"contract tests must not reach the network: {req.url}")


@pytest.fixture
def app(session, tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    from app.core.config import get_settings

    get_settings.cache_clear()
    create_user(session, "shape@uni.uz", PW, "Shakl Tekshiruvchi")
    create_user(session, "boss@uni.uz", PW, "Admin", role="admin")
    rt = LLMRuntime(
        settings=Settings(_env_file=None),
        providers={"ollama": FakeProvider("ollama", "local", text="Namuna javob (test fake).")},
        book=ProviderHealthBook(60, 30),
    )
    openalex = OpenAlexConnector(user_agent="t", transport=httpx.MockTransport(no_network))
    a = create_app()
    a.dependency_overrides[get_llm_runtime] = lambda: rt
    a.dependency_overrides[get_connectors] = lambda: {"openalex": openalex}
    return a


def login(app, email="shape@uni.uz") -> TestClient:
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200, r.text
    return c


def check(obj, iface: str, src: str = API, where: str = "$"):
    errors = shape_errors(obj, interface(src, iface), where)
    assert errors == [], f"{iface}: {errors}"


def series_csv() -> bytes:
    rng = np.random.default_rng(11)
    lines = ["yil,x,y,z"]
    x = y = 0.0
    for year in range(1995, 2025):
        x += rng.normal(0.5, 1)
        y = 2 + 0.8 * x + rng.normal(0, 1)
        lines.append(f"{year},{x:.4f},{y:.4f},{rng.normal(10, 2):.4f}")
    return "\n".join(lines).encode()


def panel_csv() -> bytes:
    rng = np.random.default_rng(12)
    lines = ["hudud,yil,invest,yhm,tajriba"]
    for r in range(6):
        effect = rng.normal(0, 3)
        for year in range(2010, 2020):
            inv = rng.normal(20, 4)
            yhm = 5 + effect + 0.7 * inv + rng.normal(0, 1)
            lines.append(f"H{r},{year},{inv:.3f},{yhm:.3f},{int(r < 3)}")
    return "\n".join(lines).encode()


def upload(c: TestClient, data: bytes, filename: str) -> dict:
    r = c.post(
        "/api/datasets",
        params={"filename": filename},
        content=data,
        headers={"content-type": "application/octet-stream"},
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_auth_and_system_shapes(app):
    anon = TestClient(app)
    assert set(anon.get("/api/auth/config").json()) == {"registration_open"}
    assert anon.get("/api/health").json() == {"status": "ok"}
    check(anon.get("/api/system/status").json(), "SystemStatus")
    status = anon.get("/api/system/status").json()
    states = literal_union(API, "ComponentState")
    assert {status[k]["status"] for k in ("database", "pgvector", "worker")} <= states

    c = TestClient(app)
    r = c.post("/api/auth/login", json={"email": "shape@uni.uz", "password": PW})
    check(r.json(), "User")
    assert set(r.json()) == set(interface(API, "User")), "login returns exactly the User fields (no secrets)"
    check(c.get("/api/auth/me").json(), "User")
    check(c.patch("/api/auth/me", json={"full_name": "Yangi ism"}).json(), "User")
    check(c.get("/api/system/status").json(), "SystemStatus")

    # signed-in only since QA-1
    llm = c.get("/api/system/llm").json()
    check(llm, "LlmStatus")
    assert {p["status"] for p in llm["providers"]} <= literal_union(API, "ProviderState")

    assert c.post("/api/auth/logout").status_code == 204

    # the worker check is for administrators
    boss = login(app, "boss@uni.uz")
    check(boss.get("/api/system/llm").json(), "LlmStatus")
    job_id = boss.post("/api/system/worker-check").json()["job_id"]
    assert isinstance(job_id, int)
    check(boss.get(f"/api/jobs/{job_id}").json(), "JobInfo")


def test_admin_rows(app):
    c = login(app, "boss@uni.uz")
    rows = c.get("/api/admin/users").json()
    for i, row in enumerate(rows):
        check(row, "AdminUserRow", where=f"$[{i}]")
    other = next(r for r in rows if r["email"] == "shape@uni.uz")
    check(c.patch(f"/api/admin/users/{other['id']}", json={"role": "user"}).json(), "AdminUserRow")


def test_admin_panel_views(app):
    c = login(app, "boss@uni.uz")
    other = next(r for r in c.get("/api/admin/users").json() if r["email"] == "shape@uni.uz")
    c.patch(f"/api/admin/users/{other['id']}", json={"role": "admin"})  # one audit entry
    c.post("/api/system/worker-check")  # one job
    overview = c.get("/api/admin/overview").json()
    check(overview, "AdminOverview")
    for i, day in enumerate(overview["activity"]):
        check(day, "AdminActivityDay", where=f"$.activity[{i}]")
    for i, row in enumerate(c.get("/api/admin/usage").json()):
        check(row, "AdminUsageRow", where=f"$[{i}]")
    jobs = c.get("/api/admin/jobs").json()
    assert jobs
    for i, row in enumerate(jobs):
        check(row, "AdminJob", where=f"$[{i}]")
    audit = c.get("/api/admin/audit").json()
    assert audit
    for i, row in enumerate(audit):
        check(row, "AdminAuditEntry", where=f"$[{i}]")


def test_chat_shapes(app):
    c = login(app)
    conv = c.post("/api/chat/conversations", json={"local_only": False}).json()
    check(conv, "Conversation")
    with c.stream("POST", f"/api/chat/conversations/{conv['id']}/messages", json={"content": "Salom"}) as r:
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
        r.read()
    full = c.get(f"/api/chat/conversations/{conv['id']}").json()
    check(full, "Conversation")
    assert [m["role"] for m in full["messages"]] == ["user", "assistant"]
    for i, m in enumerate(full["messages"]):
        check(m, "ChatMessage", where=f"$.messages[{i}]")
    for i, row in enumerate(c.get("/api/chat/conversations").json()):
        check(row, "Conversation", where=f"$[{i}]")
    check(c.patch(f"/api/chat/conversations/{conv['id']}", json={"title": "Yangi"}).json(), "Conversation")


def test_chat_analysis_shapes(app):
    """Analysis turn in a conversation (ADR-027): stored messages carry the dataset and the computed run."""

    def respond(messages):
        if "rejalashtiruvchisisiz" in messages[0].content:
            return '{"tool": "ols", "params": {"y": "y", "x": ["x"]}}'
        return "Natija x va y bog‘liqligini ko‘rsatadi (test fake)."

    rt = LLMRuntime(
        settings=Settings(_env_file=None),
        providers={"ollama": FakeProvider("ollama", "local", respond=respond)},
        book=ProviderHealthBook(60, 30),
    )
    app.dependency_overrides[get_llm_runtime] = lambda: rt
    c = login(app)
    up = c.post(
        "/api/datasets",
        params={"filename": "seriya.csv", "confidential": "false"},
        content=series_csv(),
        headers={"content-type": "application/octet-stream"},
    )
    assert up.status_code == 201, up.text
    conv = c.post("/api/chat/conversations", json={"local_only": False}).json()
    body = {"dataset_id": up.json()["id"], "question": "y ga x qanday ta’sir qiladi?"}
    with c.stream("POST", f"/api/chat/conversations/{conv['id']}/analyze", json=body) as r:
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
        r.read()
    full = c.get(f"/api/chat/conversations/{conv['id']}").json()
    check(full, "Conversation")
    user, answer = full["messages"]
    for i, m in enumerate(full["messages"]):
        check(m, "ChatMessage", where=f"$.messages[{i}]")
    assert user["dataset"] == {"id": up.json()["id"], "title": user["dataset"]["title"]}
    assert answer["status"] == "complete" and answer["analysis_run"] is not None
    check(answer["analysis_run"], "AnalysisRun", where="$.messages[1].analysis_run")


def test_search_sources_shape(app):
    c = login(app)
    names = literal_union(API, "SourceName")
    rows = c.get("/api/search/sources").json()
    for i, row in enumerate(rows):
        check(row, "SourceInfo", where=f"$[{i}]")
        assert row["source"] in names


def test_dataset_and_every_analysis_tool_match_the_client_types(app):
    """The UI renders `summary` values and table cells directly, so they must be scalars."""
    c = login(app)
    ds = upload(c, series_csv(), "seriya.csv")
    panel = upload(c, panel_csv(), "panel.csv")
    for d in (ds, panel):
        check(d, "DatasetInfo")
        assert isinstance(d["preview"], list) and d["preview"]
        for i, col in enumerate(d["columns"]):
            check(col, "DatasetColumn", where=f"$.columns[{i}]")
    for i, row in enumerate(c.get("/api/datasets").json()):
        check(row, "DatasetInfo", where=f"$[{i}]")
    check(c.get(f"/api/datasets/{ds['id']}").json(), "DatasetInfo")
    check(c.patch(f"/api/datasets/{ds['id']}", json={"title": "Seriya"}).json(), "DatasetInfo")

    tool_names = literal_union(API, "ToolName")
    served = {t["name"] for t in c.get("/api/analysis/tools").json()}
    assert served == tool_names, "ToolName in api.ts and the backend tool registry differ"

    calls = {
        "describe": (ds, {}),
        "dynamics": (ds, {"columns": ["x", "y"], "time": "yil", "periods": [2015, 1950]}),
        "correlation": (ds, {"columns": ["x", "y", "z"]}),
        "ols": (ds, {"y": "y", "x": ["x", "z"]}),
        "forecast": (ds, {"value": "y", "time": "yil", "horizon": 3}),
        "unit_root": (ds, {"columns": ["y"], "time": "yil"}),
        "granger": (ds, {"y": "y", "x": "x", "time": "yil", "max_lag": 2}),
        "var": (ds, {"columns": ["x", "y", "z"], "time": "yil"}),
        "irf": (ds, {"columns": ["x", "y"], "time": "yil", "horizon": 4}),
        "cointegration": (ds, {"columns": ["x", "y"], "time": "yil"}),
        "fevd": (ds, {"columns": ["x", "y"], "time": "yil", "horizon": 4}),
        "engle_granger": (ds, {"y": "y", "x": "x", "time": "yil"}),
        "panel": (panel, {"y": "yhm", "x": ["invest"], "entity": "hudud", "time": "yil"}),
        "did": (
            panel,
            {"y": "yhm", "treated": "tajriba", "treatment_start": 2015, "entity": "hudud", "time": "yil"},
        ),
        "profitability": (
            panel,
            {"revenue": "yhm", "costs": ["invest"], "group": "hudud", "time": "yil"},
        ),
    }
    assert set(calls) == tool_names
    scalar = (str, int, float, bool, type(None))
    for tool, (d, params) in calls.items():
        r = c.post("/api/analysis/runs", json={"dataset_id": d["id"], "tool": tool, "params": params})
        assert r.status_code == 201, (tool, r.text)
        run = r.json()
        check(run, "AnalysisRun", where=tool)
        assert run["error"] is None and run["result"] is not None, (tool, run["error"])
        check(run["result"], "AnalysisResult", where=f"{tool}.result")
        bad = {k: type(v).__name__ for k, v in run["result"]["summary"].items() if not isinstance(v, scalar)}
        assert bad == {}, f"{tool}: non-scalar summary values {bad}"
        for t, table in enumerate(run["result"]["tables"]):
            check(table, "ResultTable", where=f"{tool}.tables[{t}]")
            for row in table["rows"]:
                assert len(row) == len(table["columns"]), (tool, table["name"])
                assert all(isinstance(v, scalar) for v in row), (tool, table["name"], row)
        if run["has_chart"]:
            svg = c.get(f"/api/analysis/runs/{run['id']}/chart.svg")
            assert svg.status_code == 200 and svg.headers["content-type"].startswith("image/svg+xml"), tool
    listed = c.get("/api/analysis/runs").json()
    assert len(listed) == len(calls)
    for i, run in enumerate(listed):
        check(run, "AnalysisRun", where=f"$[{i}]")


def test_research_methods_and_hypothesis_test_shapes(app):
    c = login(app)
    methods = c.get("/api/research/methods").json()
    assert methods
    for i, m in enumerate(methods):
        check(m, "ResearchMethod", where=f"$[{i}]")
        for j, ref in enumerate(m["refs"]):
            check(ref, "MethodRef", where=f"$[{i}].refs[{j}]")
    panel = upload(c, panel_csv(), "panel.csv")
    spec = {
        "statement": "Investitsiya YHM ni oshiradi",
        "y": "yhm",
        "x_main": "invest",
        "controls": [],
        "expected_sign": "+",
        "tool": "panel",
        "entity": "hudud",
        "time": "yil",
    }
    r = c.post("/api/research/hypotheses/test", json={**spec, "dataset_id": panel["id"], "alpha": 0.05})
    assert r.status_code == 200, r.text
    out = r.json()
    check(out, "HypothesisTestResult")
    check(out["run"], "AnalysisRun", where="$.run")
    assert out["verdict"]["status"] in literal_union(API, "VerdictStatus")


def test_library_and_report_shapes(app):
    c = login(app)
    work = {
        "source_id": "W-contract-1",
        "title": "Namuna maqola (test fixture)",
        "authors": [{"name": "Test Muallif", "orcid": None}],
        "year": 2020,
        "venue": "Test jurnali",
        "doi": None,
        "url": "https://example.org/namuna",
        "abstract": None,
        "cited_by": None,
        "open_access_url": None,
        "type": "article",
        "provenance": {"source": "openalex", "retrieved_at": "2026-12-20T00:00:00Z", "is_sample": True},
    }
    r = c.post("/api/library", params={"style": "apa"}, json={"work": work})
    assert r.status_code == 201, r.text
    check(r.json(), "SavedWork")
    lib = c.get("/api/library", params={"style": "gost"}).json()
    assert lib["style"] == "gost" and len(lib["items"]) == 1
    check(lib["items"][0], "SavedWork", where="$.items[0]")

    spec = {
        "title": "Hisobot: o‘zbekcha sarlavha",
        "author": "Test",
        "style": "apa",
        "sections": [{"kind": "text", "heading": "Kirish", "body": "Matn."}],
        "references": [lib["items"][0]["id"]],
        "include_software": False,
    }
    r = c.post("/api/reports/docx", json=spec)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    disposition = r.headers["content-disposition"]
    # the web client (api.ts reportDocx) reads filename*=UTF-8'' first, then filename="..."
    star = re.search(r"filename\*=UTF-8''([^;]+)", disposition, re.I)
    plain = re.search(r'filename="([^"]+)"', disposition, re.I)
    assert star and plain, disposition
    from urllib.parse import unquote

    name = unquote(star.group(1))
    assert name.startswith("Hisobot_") and "sarlavha" in name and name.endswith(".docx"), name
    assert plain.group(1).endswith(".docx")
    from docx import Document

    text = "\n".join(p.text for p in Document(BytesIO(r.content)).paragraphs)
    assert "Kirish" in text and "Namuna maqola" in text


def test_deep_research_shapes(app):
    c = login(app)
    r = c.post(
        "/api/research/deep", json={"question": "Pul o‘tkazmalari uy xo‘jaliklari iste’moliga ta’siri"}
    )
    assert r.status_code == 201, r.text
    created = r.json()
    assert set(created) == {"id", "status"} and created["status"] in literal_union(DEEP, "DeepStatus")
    rows = c.get("/api/research/deep").json()
    for i, row in enumerate(rows):
        check(row, "DeepRunSummary", DEEP, where=f"$[{i}]")
    run = c.get(f"/api/research/deep/{created['id']}").json()
    check(run, "DeepRun", DEEP)
    if run["progress"] is not None:
        check(run["progress"], "DeepProgress", DEEP, where="$.progress")
    assert c.delete(f"/api/research/deep/{created['id']}").status_code == 204


def test_document_shapes(app):
    c = login(app)
    pdf = (FIX / "documents" / "test_uz_2pages.pdf").read_bytes()
    r = c.post(
        "/api/documents",
        params={"filename": "maqola.pdf"},
        content=pdf,
        headers={"content-type": "application/pdf"},
    )
    assert r.status_code == 201, r.text
    doc = r.json()
    check(doc, "DocumentInfo")
    for i, row in enumerate(c.get("/api/documents").json()):
        check(row, "DocumentInfo", where=f"$[{i}]")
    check(c.get(f"/api/documents/{doc['id']}").json(), "DocumentInfo")
    check(c.patch(f"/api/documents/{doc['id']}", json={"title": "Maqola"}).json(), "DocumentInfo")


def test_validation_error_shape_the_client_reads(app):
    """errorFrom() in api.ts shows `detail` when it is a string, else `detail[0].msg`."""
    c = login(app)
    r = c.post("/api/research/deep", json={"question": "qisqa"})
    assert r.status_code == 422
    body = r.json()
    assert isinstance(body["detail"], list) and isinstance(body["detail"][0]["msg"], str)
    assert json.dumps(body)  # serialisable as is
