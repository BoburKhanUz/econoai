"""Deep research API and worker job on real PostgreSQL; OpenAlex via MockTransport, a fake LLM (rule 6)."""

import io
import json
import re

import httpx
import pytest
from docx.enum.text import WD_COLOR_INDEX
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app import worker
from app.auth.service import create_user
from app.connectors.openalex import OpenAlexConnector
from app.connectors.scopus import ScopusConnector
from app.core.config import Settings
from app.jobs.handlers import HANDLERS
from app.llm.router import ProviderHealthBook
from app.llm.runtime import LLMRuntime
from app.main import create_app
from app.reports import labels as L
from app.research.deep import prompts as P
from app.research.deep import runs
from app.search.deps import get_connectors
from tests.fakes import FakeProvider

pytestmark = pytest.mark.integration
PW = "deep-test-parol-1"
QUESTION = "Pul o‘tkazmalari uy xo‘jaliklari iste’moli va kambag‘allikka qanday ta’sir qiladi?"
PLAN = json.dumps(
    {
        "sub_questions": [
            {
                "question": "Pul o‘tkazmalari iste’molga qanday ta’sir qiladi?",
                "search_text": "remittances consumption",
            },
            {
                "question": "Pul o‘tkazmalari kambag‘allikni kamaytiradimi?",
                "search_text": "remittances poverty",
            },
        ]
    }
)


def oa_work(i: int, abstract: str | None, doi: str | None = None) -> dict:
    index: dict[str, list[int]] = {}
    for pos, word in enumerate((abstract or "").split()):
        index.setdefault(word, []).append(pos)
    return {
        "id": f"https://openalex.org/W{i}",
        "doi": f"https://doi.org/{doi}" if doi else None,
        "display_name": f"Remittances and welfare {i}",
        "publication_year": 2018 + i,
        "authorships": [{"author": {"display_name": f"Ali Karimov{i}"}}],
        "primary_location": {"source": {"display_name": "World Development"}},
        "abstract_inverted_index": index or None,
        "cited_by_count": 10 * i,
        "type": "article",
    }


BODIES = {
    "remittances consumption": [
        oa_work(1, "Remittances raised household consumption by 12.5 percent."),
        oa_work(2, "Remittances reduce poverty in Central Asia.", doi="10.1000/shared"),
        oa_work(3, None),
    ],
    "remittances poverty": [
        oa_work(2, "Remittances reduce poverty in Central Asia.", doi="10.1000/shared"),
        oa_work(4, "Poverty fell where migrant transfers grew."),
    ],
}


@pytest.fixture
def openalex():
    seen: list[str] = []

    def handler(req: httpx.Request):
        q = req.url.params["search"]
        seen.append(q)
        return httpx.Response(200, json={"meta": {"count": 3}, "results": BODIES.get(q, [])})

    conn = OpenAlexConnector(user_agent="t", transport=httpx.MockTransport(handler))
    conn.seen = seen
    return conn


def respond(messages) -> str:
    system = messages[0].content
    if system == P.PLAN_SYSTEM:
        return PLAN
    if system == P.SECTION_SYSTEM:
        nums = re.search(r"foydalaning: ([\d, ]+)\)", messages[1].content).group(1)
        first = nums.split(",")[0].strip()
        return f"Manbalarga ko‘ra pul o‘tkazmalari farovonlikka ta’sir qiladi [{first}]. Batafsil [{nums}]."
    return "Hisobot pul o‘tkazmalarining iste’mol va kambag‘allikka ta’sirini ko‘rib chiqadi [1, 2]."


def fake_runtime(provider=None) -> LLMRuntime:
    p = provider or FakeProvider("ollama", "local", respond=respond)
    return LLMRuntime(
        settings=Settings(_env_file=None), providers={p.name: p}, book=ProviderHealthBook(60, 30)
    )


@pytest.fixture
def factory(migrated_db):
    with migrated_db.begin() as c:
        c.execute(text("TRUNCATE connector_cache"))
    return sessionmaker(bind=migrated_db, expire_on_commit=False)


@pytest.fixture
def make_client(session, factory):
    create_user(session, "t@uni.uz", PW)
    create_user(session, "boshqa@uni.uz", PW)

    def make(connectors, email="t@uni.uz") -> TestClient:
        app = create_app()
        app.dependency_overrides[get_connectors] = lambda: connectors
        c = TestClient(app)
        assert c.post("/api/auth/login", json={"email": email, "password": PW}).status_code == 200
        return c

    return make


def job_rows(session):
    return session.execute(text("SELECT type, payload, status, max_attempts FROM jobs ORDER BY id")).all()


def test_create_validates_and_queues(make_client, openalex, session):
    c = make_client({"openalex": openalex})
    assert c.post("/api/research/deep", json={"question": "  qisqa   "}).status_code == 422
    r = c.post("/api/research/deep", json={"question": "Mening pasportim AB1234567, unga oid savol bor"})
    assert r.status_code == 422 and "maxfiy" in r.json()["detail"]
    assert job_rows(session) == []

    r = c.post("/api/research/deep", json={"question": f"  {QUESTION}  "})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "queued" and set(body) == {"id", "status"}
    [(jtype, payload, status, attempts)] = job_rows(session)
    assert (jtype, payload, status, attempts) == ("deep_research", {"run_id": body["id"]}, "queued", 1)

    listed = c.get("/api/research/deep").json()
    assert [(x["id"], x["question"], x["status"]) for x in listed] == [(body["id"], QUESTION, "queued")]
    assert set(listed[0]) == {"id", "question", "status", "created_at"}
    full = c.get(f"/api/research/deep/{body['id']}").json()
    assert full["progress"] == {"node": None, "next": "plan"} and full["result"] is None


def test_active_runs_are_limited_and_scopus_only_is_rejected(make_client, openalex):
    c = make_client({"openalex": openalex})
    for _ in range(runs.MAX_ACTIVE_PER_USER):
        assert c.post("/api/research/deep", json={"question": QUESTION}).status_code == 201
    r = c.post("/api/research/deep", json={"question": QUESTION})
    assert r.status_code == 429 and "kuting" in r.json()["detail"]

    unconfigured = make_client({"scopus": ScopusConnector(api_key="", user_agent="t")}, email="boshqa@uni.uz")
    r = unconfigured.post("/api/research/deep", json={"question": QUESTION})
    assert r.status_code == 503


def test_login_required_and_own_runs_only(make_client, openalex):
    anon = TestClient(create_app())
    assert anon.get("/api/research/deep").status_code == 401
    assert anon.post("/api/research/deep", json={"question": QUESTION}).status_code == 401

    owner = make_client({"openalex": openalex})
    run_id = owner.post("/api/research/deep", json={"question": QUESTION}).json()["id"]
    other = make_client({"openalex": openalex}, email="boshqa@uni.uz")
    assert other.get("/api/research/deep").json() == []
    assert other.get(f"/api/research/deep/{run_id}").status_code == 404
    assert other.delete(f"/api/research/deep/{run_id}").status_code == 404
    assert owner.delete(f"/api/research/deep/{run_id}").status_code == 204
    assert owner.get(f"/api/research/deep/{run_id}").status_code == 404
    assert owner.delete(f"/api/research/deep/{run_id}").status_code == 404


def test_worker_runs_the_job_end_to_end(make_client, openalex, session, monkeypatch):
    llm = FakeProvider("ollama", "local", respond=respond)
    monkeypatch.setattr(runs, "build_runtime", lambda settings: fake_runtime(llm))
    monkeypatch.setattr(runs, "build_connectors", lambda settings: {"openalex": openalex})
    assert HANDLERS["deep_research"].__name__ == "deep_research"

    c = make_client({"openalex": openalex})
    run_id = c.post("/api/research/deep", json={"question": QUESTION}).json()["id"]
    assert worker.run_once(session, "w-test") is True
    [(_, _, status, _)] = job_rows(session)
    assert status == "succeeded"

    full = c.get(f"/api/research/deep/{run_id}").json()
    assert full["status"] == "done" and full["error"] is None, full
    assert full["progress"]["node"] == "assemble" and full["progress"]["next"] is None
    assert full["progress"]["completed"] == ["plan", "search", "write", "synthesize", "check", "assemble"]
    assert full["progress"]["sources"] == 3 and full["progress"]["sub_questions"][1].startswith("Pul")
    result = full["result"]
    assert openalex.seen == ["remittances consumption", "remittances poverty"]
    assert [(s["n"], s["work"]["doi"], s["sub_questions"]) for s in result["sources"]] == [
        (1, None, [0]),
        (2, "10.1000/shared", [0, 1]),
        (3, None, [1]),
    ]
    assert result["sources"][0]["work"]["provenance"]["source"] == "openalex"
    assert result["sources"][0]["work"]["provenance"]["is_sample"] is False
    assert [p["kind"] for p in result["parts"]] == ["intro", "section", "section", "conclusion"]
    assert result["check"]["ok"] is True, result["check"]
    assert result["llm"][0]["provider"] == "ollama"

    # second run: the searches come from the Postgres cache, not from OpenAlex
    run2 = c.post("/api/research/deep", json={"question": QUESTION}).json()["id"]
    runs.run_job({"run_id": run2}, runtime=fake_runtime(), connectors={"openalex": openalex})
    assert openalex.seen == ["remittances consumption", "remittances poverty"]
    assert c.get(f"/api/research/deep/{run2}").json()["status"] == "done"


def test_failure_is_recorded_in_uzbek_and_not_retried(make_client, openalex, session, factory):
    c = make_client({"openalex": openalex})
    run_id = c.post("/api/research/deep", json={"question": QUESTION}).json()["id"]
    broken = FakeProvider("ollama", "local", fail_with="unavailable")
    out = runs.run_job(
        {"run_id": run_id},
        runtime=fake_runtime(broken),
        connectors={"openalex": openalex},
        session_factory=factory,
    )
    assert out == {"run_id": run_id, "status": "failed", "code": "no_provider"}
    full = c.get(f"/api/research/deep/{run_id}").json()
    assert full["status"] == "failed" and "Til modeli" in full["error"] and full["result"] is None

    # no sources: OpenAlex returns nothing with an abstract
    run2 = c.post("/api/research/deep", json={"question": QUESTION}).json()["id"]
    empty = OpenAlexConnector(
        user_agent="t", transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"results": []}))
    )
    out = runs.run_job({"run_id": run2}, runtime=fake_runtime(), connectors={"openalex": empty})
    assert out["code"] == "no_sources"
    assert "manba topilmadi" in c.get(f"/api/research/deep/{run2}").json()["error"]


def test_deleted_run_is_skipped_and_deletion_mid_run_stops(make_client, openalex, factory):
    c = make_client({"openalex": openalex})
    gone = "00000000-0000-0000-0000-000000000000"
    assert runs.run_job({"run_id": gone}, runtime=fake_runtime(), connectors={}) == {
        "run_id": gone,
        "status": "deleted",
    }

    run_id = c.post("/api/research/deep", json={"question": QUESTION}).json()["id"]

    def delete_after_plan(messages):
        if messages[0].content == P.SECTION_SYSTEM:
            with factory() as db:
                db.execute(text("DELETE FROM research_runs WHERE id = :id"), {"id": run_id})
                db.commit()
        return respond(messages)

    llm = FakeProvider("ollama", "local", respond=delete_after_plan)
    out = runs.run_job({"run_id": run_id}, runtime=fake_runtime(llm), connectors={"openalex": openalex})
    assert out == {"run_id": run_id, "status": "deleted"}
    assert c.get(f"/api/research/deep/{run_id}").status_code == 404


def test_heartbeat_keeps_the_job_lock_fresh(make_client, openalex, session, monkeypatch):
    c = make_client({"openalex": openalex})
    run_id = c.post("/api/research/deep", json={"question": QUESTION}).json()["id"]
    session.execute(
        text(
            "UPDATE jobs SET status = 'running', locked_at = now() - interval '1 hour' "
            "WHERE type = 'deep_research'"
        )
    )
    session.commit()
    runs.run_job({"run_id": run_id}, runtime=fake_runtime(), connectors={"openalex": openalex})
    age = session.execute(text("SELECT extract(epoch FROM now() - locked_at) FROM jobs")).scalar()
    assert age < 60


def test_user_deletion_cascades(make_client, openalex, session):
    c = make_client({"openalex": openalex})
    c.post("/api/research/deep", json={"question": QUESTION})
    session.execute(text("DELETE FROM users WHERE email = 't@uni.uz'"))
    session.commit()
    assert session.execute(text("SELECT count(*) FROM research_runs")).scalar() == 0


# ---------------------------------------------------------------- DOCX report section "research"


def _finished_run(c, openalex) -> str:
    run_id = c.post("/api/research/deep", json={"question": QUESTION}).json()["id"]
    runs.run_job({"run_id": run_id}, runtime=fake_runtime(), connectors={"openalex": openalex})
    assert c.get(f"/api/research/deep/{run_id}").json()["status"] == "done"
    return run_id


def _report(c, run_id: str, style: str = "apa", heading: str = ""):
    spec = {
        "title": "Chuqur tadqiqot hisoboti",
        "style": style,
        "sections": [{"kind": "research", "run_id": run_id, "heading": heading}],
    }
    return c.post("/api/reports/docx", json=spec)


def _paragraphs(r) -> list:
    from docx import Document

    assert r.status_code == 200, r.text
    return Document(io.BytesIO(r.content)).paragraphs


def test_research_section_in_docx_report(make_client, openalex, session):
    c = make_client({"openalex": openalex})
    run_id = _finished_run(c, openalex)

    paras = _paragraphs(_report(c, run_id))
    texts = [p.text for p in paras]
    h1 = [p.text for p in paras if p.style.name == "Heading 1"]
    h2 = [p.text for p in paras if p.style.name == "Heading 2"]
    assert h1 == [f"1. {QUESTION}", "Foydalanilgan adabiyotlar"]
    assert h2 == [
        "Kirish",
        "Pul o‘tkazmalari iste’molga qanday ta’sir qiladi?",
        "Pul o‘tkazmalari kambag‘allikni kamaytiradimi?",
        "Xulosa",
    ]
    body = "\n".join(texts)
    assert "AI yaratgan chuqur tadqiqot" in body and "Dastur tekshirdi: havolalar" in body
    assert "Model: ollama / ollama-model (lokal)" in body  # which model wrote the AI text
    # APA: [n] markers become (Author, year); every source is in the reference list
    section = texts[texts.index(h2[1]) + 1]
    assert "[" not in section and "(Karimov1, 2019)" in section
    refs = texts[texts.index("Foydalanilgan adabiyotlar") + 1 :]
    assert len([x for x in refs if x]) == 3
    assert any("https://doi.org/10.1000/shared" in x for x in refs)

    # Numbers of this report come from papers, so the title page does not call them computed
    assert L.SOURCES_NOTE in body and L.METHOD_NOTE not in body

    # GOST: global numbers of the bibliography; custom heading
    gost = [p.text for p in _paragraphs(_report(c, run_id, "gost", heading="Adabiyotlar tahlili"))]
    assert "1. Adabiyotlar tahlili" in gost
    assert any(re.search(r"\[\d\]", t) for t in gost[gost.index("Kirish") : gost.index("Xulosa")])


def test_research_section_check_is_recomputed_from_stored_text(make_client, openalex, session):
    c = make_client({"openalex": openalex})
    run_id = _finished_run(c, openalex)
    # a stored text edited afterwards (invented number, marker to another part's source) is never trusted
    session.execute(
        text(
            "UPDATE research_runs SET result = jsonb_set(result, '{parts,1,text}', "
            "to_jsonb('Iste’mol 99.9 foizga oshgan [1]. Kambag‘allik kamaygan [3].'::text))"
        )
    )
    session.commit()
    paras = _paragraphs(_report(c, run_id))
    body = "\n".join(p.text for p in paras)
    assert "ba’zi qismlar tekshiruvdan o‘tmadi" in body
    assert "99.9" in body and "bu qismga berilmagan manbaga ishora (sariq rangda): [3]" in body
    highlighted = [r.text for p in paras for r in p.runs if r.font.highlight_color == WD_COLOR_INDEX.YELLOW]
    assert highlighted == ["99.9", "[3]"]


def test_uncited_source_is_not_in_the_reference_list(make_client, openalex, session):
    c = make_client({"openalex": openalex})
    run_id = _finished_run(c, openalex)

    def references() -> list[str]:
        texts = [p.text for p in _paragraphs(_report(c, run_id))]
        return [x for x in texts[texts.index("Foydalanilgan adabiyotlar") + 1 :] if x]

    before = references()
    session.execute(
        text(
            "UPDATE research_runs SET result = jsonb_set(result, '{parts}', CAST(:parts AS jsonb))"
        ).bindparams(
            parts=json.dumps(
                [
                    {**p, "text": re.sub(r"\[[\d, –-]+\]", "[1]", p["text"])}
                    for p in session.execute(text("SELECT result->'parts' FROM research_runs")).scalar_one()
                    if 1 in p["sources"]
                ]
            )
        )
    )
    session.commit()
    after = references()
    assert len(before) == 3 and len(after) == 1 and after[0] in before


def test_research_section_errors(make_client, openalex):
    c = make_client({"openalex": openalex})
    queued = c.post("/api/research/deep", json={"question": QUESTION}).json()["id"]
    r = _report(c, queued)
    assert r.status_code == 422 and "tugamagan" in r.json()["detail"]
    other = make_client({"openalex": openalex}, email="boshqa@uni.uz")
    assert _report(other, queued).status_code == 404
    assert _report(c, "00000000-0000-0000-0000-000000000000").status_code == 404


# ---------------------------------------------------------------- job lifecycle edge cases


def test_run_whose_job_ended_without_finishing_it_is_marked_failed(make_client, openalex, session):
    """A run stays queued/running only while its job is queued/running; otherwise it is an orphan (the
    handler died before touching it) and must not poll forever or block new runs (MAX_ACTIVE_PER_USER)."""
    c = make_client({"openalex": openalex})
    a = c.post("/api/research/deep", json={"question": QUESTION}).json()["id"]
    b = c.post("/api/research/deep", json={"question": QUESTION + " (2)"}).json()["id"]
    assert c.post("/api/research/deep", json={"question": QUESTION + " (3)"}).status_code == 429
    # job of run a failed outside run_job (e.g. the worker could not import the handler)
    session.execute(text("UPDATE jobs SET status = 'failed' WHERE payload->>'run_id' = :id"), {"id": a})
    session.commit()
    full = c.get(f"/api/research/deep/{a}").json()
    assert full["status"] == "failed" and full["error"] == runs.ORPHANED_ERROR
    assert c.get(f"/api/research/deep/{b}").json()["status"] == "queued"  # its job is still queued
    assert c.post("/api/research/deep", json={"question": QUESTION + " (3)"}).status_code == 201
    # a stale-requeued job (worker crash) keeps its run active
    session.execute(text("UPDATE jobs SET status = 'queued' WHERE payload->>'run_id' = :id"), {"id": b})
    session.commit()
    assert {r["id"]: r["status"] for r in c.get("/api/research/deep").json()}[b] == "queued"


def test_configuration_error_fails_the_run_instead_of_leaving_it_queued(
    make_client, openalex, session, monkeypatch
):
    def broken(settings):
        raise RuntimeError("bad LLM configuration")

    monkeypatch.setattr(runs, "build_runtime", broken)
    c = make_client({"openalex": openalex})
    run_id = c.post("/api/research/deep", json={"question": QUESTION}).json()["id"]
    out = runs.run_job({"run_id": run_id}, connectors={"openalex": openalex})
    assert out == {"run_id": run_id, "status": "failed", "code": "internal"}
    full = c.get(f"/api/research/deep/{run_id}").json()
    assert full["status"] == "failed" and full["error"] == runs.INTERNAL_ERROR


def test_deletion_stops_the_run_at_the_next_llm_call(make_client, openalex, factory):
    """Deleting a running run stops it after the current LLM call, not after the whole node: no further
    section is written."""
    c = make_client({"openalex": openalex})
    run_id = c.post("/api/research/deep", json={"question": QUESTION}).json()["id"]
    sections: list[str] = []

    def delete_during_first_section(messages):
        if messages[0].content == P.SECTION_SYSTEM:
            sections.append(messages[1].content)
            if len(sections) == 1:
                with factory() as db:
                    db.execute(text("DELETE FROM research_runs WHERE id = :id"), {"id": run_id})
                    db.commit()
        return respond(messages)

    llm = FakeProvider("ollama", "local", respond=delete_during_first_section)
    out = runs.run_job({"run_id": run_id}, runtime=fake_runtime(llm), connectors={"openalex": openalex})
    assert out == {"run_id": run_id, "status": "deleted"}
    assert len(sections) == 1  # the second section (same write node) was never requested
