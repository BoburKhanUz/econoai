"""Search API on real PostgreSQL. Connectors use recorded fixtures; the LLM is a test fake."""

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth.service import create_user
from app.connectors.arxiv import ArxivConnector
from app.connectors.openalex import OpenAlexConnector
from app.connectors.scopus import ScopusConnector
from app.core.config import Settings
from app.llm.router import ProviderHealthBook
from app.llm.runtime import LLMRuntime, get_llm_runtime
from app.main import create_app
from app.search.deps import get_connectors
from tests.fakes import FakeProvider

pytestmark = pytest.mark.integration
PW = "search-test-parol-1"
FIX = Path(__file__).resolve().parents[1] / "fixtures" / "connectors"
GOOD = '{"concepts": [{"name": "Pul o‘tkazmalari", "synonyms_en": ["remittances"]}, {"name": "O‘zbekiston", "synonyms_en": ["Uzbekistan"]}], "years_from": 2015}'  # noqa: E501


def fixture_transport(name: str, calls: list[str]):
    body = (FIX / name).read_bytes()

    def handler(req):
        calls.append(str(req.url))
        return httpx.Response(200, content=body)

    return httpx.MockTransport(handler)


@pytest.fixture
def calls():
    return []


@pytest.fixture
def client(session, migrated_db, calls):
    with migrated_db.begin() as c:
        c.execute(text("TRUNCATE connector_cache"))
    create_user(session, "s@uni.uz", PW)
    ax = ArxivConnector(user_agent="t", transport=fixture_transport("arxiv_search.xml", calls))
    ax.min_interval_seconds = 0
    connectors = {
        "openalex": OpenAlexConnector(
            user_agent="t", transport=fixture_transport("openalex_search.json", calls)
        ),
        "arxiv": ax,
        "scopus": ScopusConnector(user_agent="t"),
    }
    app = create_app()
    app.dependency_overrides[get_connectors] = lambda: connectors
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"email": "s@uni.uz", "password": PW}).status_code == 200
    c.app_ref = app
    return c


def with_llm(client, *providers):
    rt = LLMRuntime(
        settings=Settings(_env_file=None),
        providers={p.name: p for p in providers},
        book=ProviderHealthBook(60, 30),
    )
    client.app_ref.dependency_overrides[get_llm_runtime] = lambda: rt
    return providers


def test_search_requires_login(session):
    assert TestClient(create_app()).post("/api/search", json={"text": "inflation"}).status_code == 401


def test_search_merges_sources_with_provenance(client, calls):
    r = client.post("/api/search", json={"text": "remittances household consumption", "limit": 3})
    assert r.status_code == 200, r.text
    body = r.json()
    status = {s["source"]: s["status"] for s in body["sources"]}
    assert status == {"openalex": "ok", "arxiv": "ok", "scopus": "not_configured"}
    assert len(body["works"]) == 6
    assert {m["work"]["provenance"]["source"] for m in body["works"]} == {"openalex", "arxiv"}
    assert all(m["work"]["provenance"]["is_sample"] is False for m in body["works"])
    assert len(calls) == 2  # scopus sent nothing
    # second identical search is served from the cache
    again = client.post("/api/search", json={"text": "remittances household consumption", "limit": 3}).json()
    assert all(s["cached"] for s in again["sources"] if s["status"] == "ok") and len(calls) == 2


def test_search_source_subset_and_unknown_source(client, calls):
    r = client.post("/api/search", json={"text": "inflation targeting", "sources": ["arxiv"]})
    assert [s["source"] for s in r.json()["sources"]] == ["arxiv"]
    r = client.post("/api/search", json={"text": "inflation targeting", "sources": ["crossref"]})
    assert r.status_code == 422


def test_search_refuses_sensitive_query_without_calling_anyone(client, calls):
    r = client.post("/api/search", json={"text": "AA1234567 pasport egasi daromadi"})
    assert r.status_code == 422 and "maxfiy" in r.json()["detail"]
    assert calls == []


def test_sources_endpoint(client):
    r = client.get("/api/search/sources")
    by = {s["source"]: s["status"] for s in r.json()}
    assert by == {"openalex": "configured", "arxiv": "configured", "scopus": "not_configured"}


def test_query_builder_builds_deterministic_queries(client):
    (local,) = with_llm(client, FakeProvider("ollama", "local", text=f"```json\n{GOOD}\n```"))
    r = client.post(
        "/api/search/query-builder", json={"question": "O‘zbekistonda pul o‘tkazmalari 2015 yildan"}
    )
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["search_text"] == "remittances Uzbekistan"
    assert (
        b["scopus_query"]
        == 'TITLE-ABS-KEY(("remittances") AND ("Uzbekistan")) AND PUBYEAR > 2014 AND SUBJAREA(ECON)'
    )
    assert b["llm"]["locality"] == "local" and b["years_from"] == 2015


def test_query_builder_keeps_sensitive_question_local(client):
    local, cloud = with_llm(
        client,
        FakeProvider("ollama", "local", fail_with="unreachable"),
        FakeProvider("anthropic", "cloud", text=GOOD),
    )
    r = client.post("/api/search/query-builder", json={"question": "maxfiy hisobot: inflyatsiya va ish haqi"})
    assert r.status_code == 503
    assert cloud.calls == []  # never sent to the cloud


def test_query_builder_bad_model_output(client):
    with_llm(client, FakeProvider("ollama", "local", text="kechirasiz, bilmayman"))
    r = client.post("/api/search/query-builder", json={"question": "inflyatsiya va ishsizlik"})
    assert r.status_code == 502


def test_system_status_lists_connectors(client):
    r = client.get("/api/system/status")
    assert r.json()["connectors"]["scopus"] == "not_configured"
