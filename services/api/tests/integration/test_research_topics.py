"""Topic assistant (A1) SSE on real PostgreSQL; OpenAlex from a fixture, the LLM a test fake (rule 6)."""

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth.service import create_user
from app.connectors.openalex import OpenAlexConnector
from app.core.config import Settings
from app.llm.router import ProviderHealthBook
from app.llm.runtime import LLMRuntime, get_llm_runtime
from app.main import create_app
from app.search import query_builder as qb
from app.search.deps import get_connectors
from tests.fakes import FakeProvider
from tests.integration.test_chat import parse_sse

pytestmark = pytest.mark.integration
PW = "topics-test-parol-1"
FIX = Path(__file__).resolve().parents[1] / "fixtures" / "connectors"
YEAR = datetime.now(UTC).year
CONCEPTS = '{"concepts": [{"name": "Pul o‘tkazmalari", "synonyms_en": ["remittances"]}, {"name": "Iste’mol", "synonyms_en": ["household consumption"]}], "years_from": null}'  # noqa: E501
TOPICS = (
    "Dolzarb muammolar: pul o‘tkazmalari uy xo‘jaliklari iste’molini qo‘llab-quvvatlaydi va moliyaviy "
    "barqarorlikka ta’sir qiladi [1, 3].\n\n"
    "## 1. Pul o‘tkazmalari va iste’mol\n"
    f"Nashrlar {YEAR - 2} yilda 40 taga yetdi; mavzu dolzarb [2].\n"
)


def trend_body() -> dict:
    return {
        "meta": {"count": 115},
        "group_by": [
            {"key": str(YEAR - 5), "count": 20},
            {"key": str(YEAR - 2), "count": 40},
            {"key": str(YEAR - 1), "count": 50},
            {"key": str(YEAR), "count": 5},
        ],
    }


@pytest.fixture
def calls():
    return []


@pytest.fixture
def openalex(calls):
    works = (FIX / "openalex_search.json").read_bytes()

    def handler(req: httpx.Request):
        calls.append(req.url)
        if req.url.params.get("group_by") == "publication_year":
            return httpx.Response(200, json=trend_body())
        assert req.url.params.get("sort") == "cited_by_count:desc"
        return httpx.Response(200, content=works)

    return OpenAlexConnector(user_agent="t", transport=httpx.MockTransport(handler))


@pytest.fixture
def make_client(session, migrated_db):
    with migrated_db.begin() as c:
        c.execute(text("TRUNCATE connector_cache"))
    create_user(session, "t@uni.uz", PW)

    def make(connector, *providers) -> TestClient:
        rt = LLMRuntime(
            settings=Settings(_env_file=None),
            providers={p.name: p for p in providers},
            book=ProviderHealthBook(60, 30),
        )
        app = create_app()
        app.dependency_overrides[get_connectors] = lambda: {"openalex": connector}
        app.dependency_overrides[get_llm_runtime] = lambda: rt
        c = TestClient(app)
        assert c.post("/api/auth/login", json={"email": "t@uni.uz", "password": PW}).status_code == 200
        return c

    return make


def responder(topics_text=TOPICS, concepts=CONCEPTS):
    def respond(messages):
        return concepts if messages[0].content == qb.SYSTEM else topics_text

    return respond


def run(c, payload) -> list[tuple[str, dict]]:
    with c.stream("POST", "/api/research/topics", json=payload) as r:
        assert r.status_code == 200, r.read()
        assert r.headers["content-type"].startswith("text/event-stream")
        return parse_sse(r.read().decode())


def test_topics_full_flow_with_query_builder(make_client, openalex, calls):
    llm = FakeProvider("ollama", "local", respond=responder())
    events = run(
        make_client(openalex, llm), {"area": "Pul o‘tkazmalarining uy xo‘jaliklari iste’moliga ta’siri"}
    )
    kinds = [e for e, _ in events]
    assert kinds[0] == "stage" and "query" in kinds and "meta" in kinds and kinds[-1] == "done"
    data = dict(events)
    assert data["query"]["search_text"] == "remittances household consumption"
    assert data["query"]["scopus_query"].startswith("TITLE-ABS-KEY(")
    assert data["query"]["llm"]["provider"] == "ollama"
    assert data["query"]["year_from"] == YEAR - 10

    trend = data["meta"]["trend"]
    assert [y["year"] for y in trend["years"]] == list(range(YEAR - 10, YEAR + 1))
    assert trend["years"][-1] == {"year": YEAR, "count": 5, "partial": True}
    assert trend["total"] == 115
    assert trend["growth"]["to_year"] == YEAR - 1 and trend["growth"]["change_pct"] == 150.0
    assert trend["provenance"]["source"] == "openalex" and trend["provenance"]["cached"] is False
    assert "api_key" not in trend["provenance"]["request_url"]
    sources = data["meta"]["sources"]
    assert [s["n"] for s in sources] == [1, 2, 3]  # both lists return the same works: deduplicated
    assert sources[0]["work"]["provenance"]["source"] == "openalex"

    # the trend numbers and the sources reach the writer prompt
    prompt = llm.calls[-1][1].content
    assert f"{YEAR}: 5 (yil tugamagan)" in prompt and "[1]" in prompt and "Jami: 115" in prompt

    filters = [u.params["filter"] for u in calls]
    assert all(f.startswith("title_and_abstract.search:remittances household consumption,") for f in filters)
    assert f"publication_year:>{YEAR - 3}" in filters[-1]  # recent works: last three years

    check = data["done"]["check"]
    assert check["ok"] is True, check
    assert check["cited"] == [1, 2, 3] and check["numbers"]["unverified"] == []
    assert data["done"]["llm"]["provider"] == "ollama"


def test_search_text_skips_the_llm_query_step_and_responses_are_cached(make_client, openalex, calls):
    llm = FakeProvider("ollama", "local", respond=responder())
    c = make_client(openalex, llm)
    payload = {
        "area": "Pul o‘tkazmalari",
        "search_text": "remittances, household consumption",
        "year_from": YEAR - 3,
    }
    events = run(c, payload)
    data = dict(events)
    assert data["query"] == {
        "search_text": "remittances household consumption",
        "scopus_query": "",
        "year_from": YEAR - 3,
        "llm": None,
    }  # noqa: E501
    assert len(llm.calls) == 1 and len(calls) == 3
    assert [y["year"] for y in data["meta"]["trend"]["years"]] == list(range(YEAR - 3, YEAR + 1))

    again = dict(run(c, payload))
    assert len(calls) == 3  # served from the Postgres cache
    assert again["meta"]["trend"]["provenance"]["cached"] is True
    assert again["meta"]["sources"][0]["work"]["provenance"]["cached"] is True


def test_invalid_markers_and_invented_numbers_fail_the_check(make_client, openalex):
    bad = "## 1. Mavzu\nNashrlar 777 taga yetdi va bu juda muhim yo‘nalish [9]."
    llm = FakeProvider("ollama", "local", respond=responder(topics_text=bad))
    data = dict(run(make_client(openalex, llm), {"area": "Pul o‘tkazmalari", "search_text": "remittances"}))
    check = data["done"]["check"]
    assert check["ok"] is False
    assert check["invalid_markers"] == ["[9]"] and check["no_citations"] is True
    assert "777" in check["numbers"]["unverified"]
    # the fake answers the rewrite request with the same text: still failing, still shown as failing
    assert data["done"]["rewrites"] == 1 and data["done"]["text"] == bad


def test_sensitive_area_is_rejected_before_anything_leaves_the_server(make_client, openalex, calls):
    llm = FakeProvider("ollama", "local", respond=responder())
    r = make_client(openalex, llm).post(
        "/api/research/topics", json={"area": "Talaba AB1234567 pasporti bo‘yicha iste’mol tahlili"}
    )
    assert r.status_code == 422 and "maxfiy" in r.json()["detail"]
    assert calls == [] and llm.calls == []


def test_openalex_failure_is_reported_in_uzbek(make_client):
    down = OpenAlexConnector(user_agent="t", transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    llm = FakeProvider("ollama", "local", respond=responder())
    events = run(make_client(down, llm), {"area": "Inflyatsiya", "search_text": "inflation"})
    assert events[-1] == (
        "error",
        {
            "code": "source_unavailable",
            "message": "OpenAlex hozir javob bermayapti. Birozdan keyin qayta urinib ko‘ring.",
        },
    )
    assert llm.calls == []


def test_no_results_stops_before_the_writer(make_client):
    def handler(req):
        if req.url.params.get("group_by"):
            return httpx.Response(200, json={"group_by": []})
        return httpx.Response(200, json={"meta": {"count": 0}, "results": []})

    empty = OpenAlexConnector(user_agent="t", transport=httpx.MockTransport(handler))
    llm = FakeProvider("ollama", "local", respond=responder())
    events = run(make_client(empty, llm), {"area": "Juda tor mavzu", "search_text": "zzzz"})
    assert events[-1][0] == "error" and events[-1][1]["code"] == "no_results"
    assert dict(events)["meta"]["trend"]["total"] == 0 and llm.calls == []


def test_unparseable_concepts_ask_for_keywords(make_client, openalex, calls):
    llm = FakeProvider("ollama", "local", respond=responder(concepts="kechirasiz, tushunmadim"))
    events = run(make_client(openalex, llm), {"area": "Inflyatsiya omillari"})
    assert events[-1][0] == "error" and events[-1][1]["code"] == "query_failed"
    assert len(llm.calls) == 2 and calls == []


def test_no_llm_for_the_writer_after_sources(make_client, openalex):
    down = FakeProvider("ollama", "local", fail_with="unavailable")
    events = run(make_client(openalex, down), {"area": "Inflyatsiya", "search_text": "inflation"})
    kinds = [e for e, _ in events]
    assert "meta" in kinds and kinds[-1] == "error" and "done" not in kinds


def test_a_failing_draft_is_rewritten_once_and_done_carries_the_checked_text(make_client, openalex):
    roadmap = (
        "Ushbu tahlil sohadagi dolzarb muammolar, ularning sabablari va istiqbolli tadqiqot mavzularini "
        "batafsil ko‘rib chiqadi hamda keyingi ishlar uchun yo‘nalishlarni belgilaydi."
    )
    draft = f"{roadmap}\n\n{TOPICS}"

    def respond(messages):
        if messages[0].content == qb.SYSTEM:
            return CONCEPTS
        return TOPICS if "Dastur tekshiruvi" in messages[-1].content else draft

    llm = FakeProvider("ollama", "local", respond=respond)
    events = run(make_client(openalex, llm), {"area": "Pul o‘tkazmalari", "search_text": "remittances"})
    kinds = [e for e, _ in events]
    assert kinds.count("rewrite") == 1 and kinds[-1] == "done"
    rewrite = dict(events)["rewrite"]
    assert any(roadmap[:60] in p for p in rewrite["problems"])
    done = dict(events)["done"]
    assert done["first_check"]["ok"] is False and len(done["first_check"]["paragraphs_without_citation"]) == 1
    assert done["text"] == TOPICS and done["check"]["ok"] is True
    assert done["rewrites"] == 1 and done["rewrite_kept"] is True and done["rewrite_error"] is None
    assert len(llm.calls) == 2  # draft + one rewrite (search_text given: no query step)


def test_a_passing_draft_is_not_rewritten(make_client, openalex):
    llm = FakeProvider("ollama", "local", respond=responder())
    done = dict(run(make_client(openalex, llm), {"area": "Pul o‘tkazmalari", "search_text": "remittances"}))[
        "done"
    ]
    assert done["rewrites"] == 0 and done["first_check"] is None and done["text"] == TOPICS
    assert len(llm.calls) == 1
