"""Literature review (SSE) and its report section, on real PostgreSQL with a fake LLM (rule 6)."""

import io

import httpx
import pytest
from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from fastapi.testclient import TestClient

from app.auth.service import create_user
from app.connectors.crossref import CrossrefConnector
from app.core.config import Settings
from app.llm.router import ProviderHealthBook
from app.llm.runtime import LLMRuntime, get_llm_runtime
from app.main import create_app
from app.references.deps import get_crossref
from tests.fakes import FakeProvider
from tests.integration.test_chat import parse_sse

pytestmark = pytest.mark.integration
PW = "rev-test-parol-1"
PROV = {"source": "openalex", "retrieved_at": "2026-12-19T10:00:00Z"}
WORKS = [
    {
        "source_id": "W1",
        "title": "Remittances and household consumption instability",
        "authors": [{"name": "Jean-Louis Combes"}, {"name": "Christian Ebeke"}],
        "year": 2011,
        "venue": "World Development",
        "abstract": "Remittances reduce household consumption instability in 87 developing countries.",
        "provenance": PROV,
    },
    {
        "source_id": "W2",
        "title": "Money supply and inflation in transition economies",
        "authors": [{"name": "Aziz Karimov"}],
        "year": 2019,
        "venue": "Journal of Comparative Economics",
        "abstract": "Broad money growth explains inflation in Central Asia over 1995-2015.",
        "provenance": PROV,
    },
    {"source_id": "W3", "title": "A title without abstract", "year": 2020, "provenance": PROV},
]
REVIEW = (
    "Pul o‘tkazmalari 87 ta rivojlanayotgan mamlakatda iste’mol beqarorligini kamaytiradi [1].\n\n"
    "Markaziy Osiyoda 1995-2015 yillarda pul massasi o‘sishi inflyatsiyani tushuntiradi [2]. "
    "Ta’sir 3.5 baravar [2]."
)


@pytest.fixture
def env(session):
    create_user(session, "v1@uni.uz", PW)
    create_user(session, "v2@uni.uz", PW)


def client(*providers, email="v1@uni.uz") -> TestClient:
    rt = LLMRuntime(
        settings=Settings(_env_file=None),
        providers={p.name: p for p in providers},
        book=ProviderHealthBook(60, 30),
    )
    down = CrossrefConnector(user_agent="t", transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    app = create_app()
    app.dependency_overrides[get_llm_runtime] = lambda: rt
    app.dependency_overrides[get_crossref] = lambda: down
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"email": email, "password": PW}).status_code == 200
    return c


def save_all(c) -> list[str]:
    ids = []
    for w in WORKS:
        r = c.post("/api/library", json={"work": w})
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])
    return ids


def test_review_streams_and_checks_citations(env):
    fake = FakeProvider("ollama", "local", text=REVIEW)
    c = client(fake)
    ids = save_all(c)
    r = c.post("/api/library/review", json={"work_ids": ids, "topic": "Pul massasi va inflyatsiya"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(r.text)
    names = [e for e, _ in events]
    assert names[0] == "meta" and names[1] == "start" and names[-1] == "done"
    meta = events[0][1]
    assert [s["n"] for s in meta["sources"]] == [1, 2, 3]
    assert [s["has_abstract"] for s in meta["sources"]] == [True, True, False]
    text = "".join(d["text"] for e, d in events if e == "delta")
    assert text == REVIEW
    check = events[-1][1]["check"]
    assert check["cited"] == [1, 2] and check["uncited_sources"] == [3]
    assert check["numbers"]["unverified"] == ["3.5"]
    assert check["ok"] is False
    prompt = fake.calls[0][-1].content
    assert "[1] Remittances and household consumption instability" in prompt
    assert "Annotatsiya: (annotatsiya yo‘q)" in prompt


def test_review_validation_and_privacy(env):
    c = client(FakeProvider("anthropic", "cloud", text=REVIEW))
    ids = save_all(c)
    assert c.post("/api/library/review", json={"work_ids": ids[:1]}).status_code == 422
    no_abs = c.post("/api/library/review", json={"work_ids": [ids[2], ids[2]]})
    assert no_abs.status_code == 422
    r = c.post("/api/library/review", json={"work_ids": ids[1:], "topic": "x"})
    assert r.status_code == 200
    other = client(FakeProvider("ollama", "local"), email="v2@uni.uz")
    assert other.post("/api/library/review", json={"work_ids": ids}).status_code == 404
    # sensitive topic -> local only; only a cloud provider is configured -> error event, nothing sent
    cloud = FakeProvider("anthropic", "cloud", text=REVIEW)
    c2 = client(cloud)
    r = c2.post("/api/library/review", json={"work_ids": ids, "topic": "Telefon +998 90 123 45 67 egasi"})
    events = parse_sse(r.text)
    assert events[0][1]["local_only"] is True
    assert events[-1][0] == "error"
    assert cloud.calls == []


def test_review_section_in_gost_report(env):
    c = client(FakeProvider("ollama", "local", text=REVIEW))
    ids = save_all(c)
    spec = {
        "title": "Sharh hisoboti",
        "style": "gost",
        "sections": [
            {
                "kind": "review",
                "text": REVIEW + " Noma’lum manba [9].",
                "work_ids": ids,
                "topic": "inflyatsiya",
            }
        ],
    }
    r = c.post("/api/reports/docx", json=spec)
    assert r.status_code == 200, r.text
    doc = Document(io.BytesIO(r.content))
    body = "\n".join(p.text for p in doc.paragraphs)
    # references sorted: A title without abstract (no author -> title), Combes, Karimov
    idx = [p.text for p in doc.paragraphs].index("Foydalanilgan adabiyotlar")
    refs = [p.text for p in doc.paragraphs[idx + 1 :] if p.text]
    assert [x.split(" ", 2)[1] for x in refs] == ["A", "Combes,", "Karimov,"]
    assert "iste’mol beqarorligini kamaytiradi [2]." in body  # local [1] -> global [2]
    assert "inflyatsiyani tushuntiradi [3]." in body
    assert "ro‘yxatda yo‘q manbaga ishora" in body and "[9]" in body
    assert "manbalar annotatsiyasida yo‘q" in body and "3.5" in body
    marked = [
        x.text for p in doc.paragraphs for x in p.runs if x.font.highlight_color == WD_COLOR_INDEX.YELLOW
    ]
    assert marked == ["3.5", "[9]"]
    other = client(FakeProvider("ollama", "local"), email="v2@uni.uz")
    assert other.post("/api/reports/docx", json=spec).status_code == 404
