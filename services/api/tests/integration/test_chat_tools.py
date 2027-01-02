"""Chat turns with tools (ADR-028) on real PostgreSQL. Connectors use recorded responses; Docling and
the model are test fakes; no network."""

import json

import httpx
import pytest
from sqlalchemy import text

from app.api.documents import get_embedder
from app.chat.practice import EXAMPLE
from app.connectors.openalex import OpenAlexConnector
from app.core.config import Settings
from app.db.models import Document
from app.documents import service as documents
from app.documents.embeddings import EmbeddingError
from app.llm.router import ProviderHealthBook
from app.llm.runtime import LLMRuntime, get_llm_runtime
from app.search.deps import get_connectors, get_fulltext_reader
from tests.fakes import FakeProvider
from tests.integration.test_chat import parse_sse
from tests.integration.test_documents import BLOCKS, FakeEmbedder, fake_parse, login, upload
from tests.integration.test_search_api import fixture_transport

pytestmark = pytest.mark.integration
SEARCH = (
    '{"tool": "search", "concepts": [{"name": "pul", "synonyms_en": ["remittances"]}], "years_from": 2010}'
)


@pytest.fixture
def env(session, migrated_db, tmp_path, monkeypatch):
    from app.auth.service import create_user
    from app.core.config import get_settings
    from tests.integration.test_documents import PW

    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    get_settings.cache_clear()
    with migrated_db.begin() as c:
        c.execute(text("TRUNCATE documents, connector_cache CASCADE"))
    create_user(session, "d1@uni.uz", PW)
    create_user(session, "d2@uni.uz", PW)
    return session


class Model:
    """Answers the router, the concept extractor and the writer; remembers what each was asked."""

    def __init__(self, route='{"tool": "chat"}', answer="Javob [1]."):
        self.route, self.answer = route, answer
        self.provider = FakeProvider("ollama", "local", respond=self.respond)

    def respond(self, messages):
        system = messages[0].content
        if "yo‘naltiruvchisiz" in system:
            return self.route
        if "asosiy tushunchalarni" in system or "tushunchalarni ajrating" in system:
            return SEARCH
        return self.answer

    @property
    def writer_calls(self):
        return [c for c in self.provider.calls if "yo‘naltiruvchisiz" not in c[0].content]


def client(model=None, email="d1@uni.uz", transport=None, urls=None):
    c = login(email)
    providers = {"ollama": model.provider} if model else {}
    rt = LLMRuntime(Settings(_env_file=None), providers, ProviderHealthBook(60, 30))
    urls = urls if urls is not None else []
    oa = OpenAlexConnector(
        user_agent="t", transport=transport or fixture_transport("openalex_search.json", urls)
    )
    c.app.dependency_overrides[get_llm_runtime] = lambda: rt
    c.app.dependency_overrides[get_connectors] = lambda: {"openalex": oa}
    c.app.dependency_overrides[get_fulltext_reader] = lambda: None  # no network in tests
    return c


def conversation(c, **body):
    return c.post("/api/chat/conversations", json=body).json()["id"]


def turn(c, conv, content, **body):
    with c.stream("POST", f"/api/chat/conversations/{conv}/turn", json={"content": content, **body}) as r:
        r.read()
        return (r.status_code, parse_sse(r.text)) if r.status_code == 200 else (r.status_code, r.json())


def kinds(events):
    return [k for k, _ in events if k != "delta"]


def stored(c, conv):
    return c.get(f"/api/chat/conversations/{conv}").json()["messages"]


def ready_document(env, c, **params):
    d = upload(c, **params).json()
    documents.process_document(env, d["id"], parse=fake_parse(BLOCKS), embedder=None)
    env.expire_all()
    assert c.get(f"/api/documents/{d['id']}").json()["status"] == "ready"
    return d["id"]


def test_plain_question_is_answered_as_chat(env):
    m = Model(answer="Oddiy javob")
    c = client(m)
    conv = conversation(c)
    status, ev = turn(c, conv, "Panel ma’lumot nima?")
    assert status == 200 and kinds(ev) == ["turn", "route", "start", "done", "saved"]
    assert dict(ev)["route"] == {"tool": "chat", "by": "ai", "note": None}
    user, answer = stored(c, conv)
    assert answer["content"] == "Oddiy javob" and answer["tool"] is None and answer["tool_data"] is None
    assert dict(ev)["saved"]["message_id"] == answer["id"] and answer["provider"] == "ollama"
    # The question is in the prompt once.
    assert [x.content for x in m.writer_calls[-1]].count("Panel ma’lumot nima?") == 1


def test_search_answer_keeps_works_provenance_and_check(env):
    urls = []
    m = Model(
        route=SEARCH, answer="Pul o‘tkazmalari iste’molni oshiradi [1]. Boshqa ishda 987654 ta kuzatuv [99]."
    )
    c = client(m, urls=urls)
    conv = conversation(c)
    status, ev = turn(c, conv, "Pul o‘tkazmalari haqida olimlar nima deydi?")
    assert status == 200 and kinds(ev) == ["turn", "route", "tool_data", "start", "done", "saved"]
    data = dict(ev)["tool_data"]["data"]
    assert data["kind"] == "search" and data["query"] == {"search_text": "remittances", "years_from": 2010}
    assert len(urls) == 1 and "remittances" in urls[0]
    assert [w["n"] for w in data["works"]] == list(range(1, len(data["works"]) + 1))
    assert all(w["work"]["provenance"]["is_sample"] is False for w in data["works"])
    assert data["summarized"] <= 6
    check = dict(ev)["done"]["check"]
    assert check["cited"] == [1] and check["invalid_markers"] == ["[99]"]
    assert check["numbers"]["unverified"] == ["987654"]
    answer = stored(c, conv)[1]
    assert answer["tool"] == "search" and answer["tool_data"]["check"] == check
    assert answer["tool_data"]["works"] == data["works"]

    # The next plain question can refer to the numbered works.
    m.route, m.answer = '{"tool": "chat"}', "Ha"
    turn(c, conv, "Birinchisi haqida ayt")
    history = " ".join(x.content for x in m.writer_calls[-1])
    assert f"[1] {data['works'][0]['work']['title']}" in history


class Embedder:
    """Vectors by the topic a text speaks about."""

    model, query_timeout = "fake", 5.0

    def __init__(self, topics, broken=False):
        self.topics, self.broken = topics, broken

    def embed(self, texts, *, timeout=None):
        if self.broken:
            raise EmbeddingError("down")
        return [[float(t in x.lower()) for t in self.topics] + [0.2] for x in texts]


def test_a_finding_given_to_the_wrong_work_gets_its_own_marker(env):
    m = Model(route=SEARCH, answer="Pul o‘tkazmalari iste’molni oshiradi [1].")
    c = client(m)
    conv = conversation(c)
    _, ev = turn(c, conv, "Pul o‘tkazmalari haqida olimlar nima deydi?")
    works = dict(ev)["tool_data"]["data"]["works"]
    assert dict(ev)["done"]["check"]["support"] is None  # no embedding model: not said to be compared

    # A claim in the words of the second work, given to the first one.
    title = works[1]["work"]["title"]
    c.app.dependency_overrides[get_embedder] = lambda: Embedder([title.lower()])
    m.answer = f"{title} [1]. Bu haqda hech bir ishda yozilmagan gap [1]."
    _, ev = turn(c, conv, "Pul o‘tkazmalari haqida yana qanday tadqiqotlar bor?")
    done = dict(ev)["done"]
    assert done["text"].startswith(f"{title} [2].")
    assert [(x["from"], x["to"]) for x in done["check"]["support"]["moved"]] == [([1], 2)]
    answer = stored(c, conv)[3]
    assert answer["content"] == done["text"] and answer["tool_data"]["check"] == done["check"]

    c.app.dependency_overrides[get_embedder] = lambda: Embedder([], broken=True)
    _, ev = turn(c, conv, "Pul o‘tkazmalari haqida so‘nggi tadqiqotlar nima deydi?")
    assert dict(ev)["done"]["check"]["support"] is None and dict(ev)["done"]["text"] == m.answer


def test_works_of_a_person_are_chosen_and_told_by_the_program(env):
    """ADR-038. The recorded answer holds works of other people: none of them may be shown."""
    urls = []
    m = Model(answer="Model javobi")
    c = client(m, urls=urls)
    conv = conversation(c)
    _, ev = turn(c, conv, "Nazarboyeva dilnoza shuni maoqlalarini top")
    assert kinds(ev) == ["turn", "route", "tool_data", "done", "saved"] and m.provider.calls == []
    data = dict(ev)["tool_data"]["data"]
    assert data["author"] == "Dilnoza Nazarboyeva" and data["works"] == []
    assert "raw_author_name.search" in urls[0] and "topilmadi" in dict(ev)["done"]["text"]

    # Somebody the recorded answer does have, and then a question about the years of the list.
    _, ev = turn(c, conv, "Dimitar Eftimoski maqolalarini top")
    data = dict(ev)["tool_data"]["data"]
    assert data["works"] and all("Eftimoski" in str(w["work"]["authors"]) for w in data["works"])
    _, ev = turn(c, conv, "nechinchi yilgachasi chiqyabdi")
    assert dict(ev)["route"]["tool"] == "chat" and "yil chegarasi" in dict(ev)["done"]["text"]
    _, ev = turn(c, conv, "nechinchi yilgachalarni topyabdi bu")  # asked again: the list is still the same
    assert "yil chegarasi" in dict(ev)["done"]["text"]
    assert m.provider.calls == [] and len(urls) == 2


def test_a_database_that_is_not_connected_is_said_plainly(env):
    """The answer names it itself: the works come from open databases, not from Scopus."""
    m = Model(route=SEARCH)
    c = client(m)
    conv = conversation(c)
    _, ev = turn(c, conv, "Scopus dan pul o‘tkazmalari bo‘yicha maqolalar top", tool="search")
    assert dict(ev)["done"]
    answer = stored(c, conv)[1]
    assert answer["content"].startswith("Scopus ga ulanmaganman") and answer["content"].endswith("Javob [1].")
    assert "Scopus dan emas" in m.writer_calls[-1][-1].content


def test_open_full_text_is_read_shown_and_used_by_the_check(env):
    import json

    from tests.fakes import FakeReader
    from tests.integration.test_search_api import FIX

    body = json.loads((FIX / "openalex_search.json").read_text())
    last = body["results"][-1]
    last["best_oa_location"] = {"pdf_url": "https://journal.example.org/a.pdf", "license": "cc-by"}
    answered = httpx.MockTransport(lambda req: httpx.Response(200, json=body))
    m = Model(route=SEARCH, answer="Iste’mol 12,5 foizga oshgan [1].")
    c = client(m, transport=answered)
    page = "The results show that remittances raise household consumption by 12.5 percent in the panel. " * 3
    c.app.dependency_overrides[get_fulltext_reader] = lambda: FakeReader(["Title page", page])
    conv = conversation(c)
    _, ev = turn(c, conv, "Pul o‘tkazmalari haqida olimlar nima deydi?")
    assert kinds(ev) == ["turn", "route", "tool_data", "tool_data", "start", "done", "saved"]
    reading, data = (d["data"] for k, d in ev if k == "tool_data")
    assert reading["read"] is None and reading["works"], "works are shown while the text is read"
    assert data["read"] == 1
    first = next(w for w in data["works"] if "fulltext" in w)
    assert first["n"] <= data["summarized"] and first["work"]["title"] == last["display_name"]
    assert first["fulltext"]["license"] == "cc-by" and first["fulltext"]["passages"][0]["page"] == 2
    prompt = m.writer_calls[-1][-1].content
    assert "To‘liq matndan (2-bet)" in prompt and "12.5 percent" in prompt
    assert dict(ev)["done"]["check"]["numbers"]["unverified"] == []
    assert stored(c, conv)[1]["tool_data"]["works"] == data["works"]


def test_an_article_read_once_is_used_for_a_later_question_even_offline(env):
    from app.db.session import get_sessionmaker
    from app.search.memory import ArticleMemory, text_key
    from tests.fakes import FakeReader
    from tests.integration.test_article_memory import full, work

    env.execute(text("TRUNCATE read_articles, jobs"))
    env.commit()
    memory = ArticleMemory(get_sessionmaker())
    w = work(1, "Remittances and rural households")
    page = "The results show that remittances raise household consumption by 12.5 percent in the panel. " * 3
    memory.save(text_key(w), w, full(w, "Title page", page))
    m = Model(route=SEARCH, answer="Iste’mol 12,5 foizga oshgan [1].")
    c = client(m, transport=httpx.MockTransport(lambda req: httpx.Response(503)))
    c.app.dependency_overrides[get_fulltext_reader] = lambda: FakeReader(["x"], memory)
    conv = conversation(c)
    _, ev = turn(c, conv, "Pul o‘tkazmalari haqida olimlar nima deydi?")
    data = [d["data"] for k, d in ev if k == "tool_data"][-1]
    assert data["recalled"] == 1 and data["read"] == 1 and data["sources"][0]["status"] != "ok"
    assert data["works"][0]["work"]["title"] == w.title and data["works"][0]["fulltext"]["remembered"]
    assert "To‘liq matndan (2-bet)" in m.writer_calls[-1][-1].content
    assert dict(ev)["done"]["check"]["numbers"]["unverified"] == []

    # The databases answer again and give the same article: it is shown once.
    c = client(m)
    c.app.dependency_overrides[get_fulltext_reader] = lambda: FakeReader(["x"], memory)
    _, ev = turn(c, conversation(c), "Pul o‘tkazmalari haqida olimlar nima deydi?")
    data = [d["data"] for k, d in ev if k == "tool_data"][-1]
    assert [r["work"]["title"] for r in data["works"]].count(w.title) == 1 and data["recalled"] == 1
    assert c.get("/api/search/memory").json()["total"] == 1


def test_search_without_a_model_still_shows_the_works(env):
    c = client(None)
    conv = conversation(c)
    status, ev = turn(c, conv, "Pul o‘tkazmalari bo‘yicha maqolalarni top")
    assert status == 200 and kinds(ev) == ["turn", "route", "tool_data", "error", "saved"]
    assert dict(ev)["route"]["by"] == "rule" and dict(ev)["tool_data"]["data"]["works"]
    answer = stored(c, conv)[1]
    assert answer["status"] == "error" and answer["error_code"] == "no_provider"
    assert answer["tool_data"]["works"]


def test_databases_down_is_said_plainly(env):
    down = httpx.MockTransport(lambda req: httpx.Response(503))
    c = client(Model(route=SEARCH), transport=down)
    conv = conversation(c)
    _, ev = turn(c, conv, "Pul o‘tkazmalari haqida maqola top")
    data = dict(ev)["tool_data"]["data"]
    assert data["works"] == [] and data["sources"][0]["status"] != "ok"
    assert "javob bermadi" in dict(ev)["done"]["text"] and dict(ev)["done"]["check"] is None


def test_confidential_conversation_sends_nothing_outside(env):
    urls = []
    c = client(Model(answer="Lokal javob"), urls=urls)
    conv = conversation(c, local_only=True)
    _, ev = turn(c, conv, "Inflyatsiya haqida maqola top")
    assert dict(ev)["route"]["tool"] == "chat" and "Maxfiy suhbatda" in dict(ev)["route"]["note"]
    status, body = turn(c, conv, "Inflyatsiya", tool="search")
    assert status == 409 and "Maxfiy suhbatda" in body["detail"]
    status, _ = turn(c, conversation(c), "Karta 8600 1234 5678 9012 haqida", tool="search")
    assert status in (409, 422) and urls == []


def test_attached_document_answer_cites_and_is_stored(env):
    m = Model(answer="Hausman testi qo‘llanadi [1].")
    c = client(m)
    doc, conv = ready_document(env, c, title="Maqola"), conversation(c)
    status, ev = turn(c, conv, "Hausman testi", document_ids=[doc])
    assert status == 200 and kinds(ev) == ["turn", "route", "tool_data", "start", "done", "saved"]
    assert dict(ev)["route"] == {"tool": "documents", "by": "attachment", "note": None}
    data = dict(ev)["tool_data"]["data"]
    assert data["documents"] == [{"id": doc, "title": "Maqola"}] and data["sources"][0]["document_id"] == doc
    assert dict(ev)["done"]["check"]["cited"] == [1]
    user, answer = stored(c, conv)
    assert user["documents"] == [{"id": doc, "title": "Maqola"}] and user["tool_data"] is None
    assert answer["tool"] == "documents" and answer["tool_data"]["sources"] == data["sources"]

    # Deleting the document removes its excerpts from the conversation; the answer text stays.
    assert c.delete(f"/api/documents/{doc}").status_code == 204
    user, answer = stored(c, conv)
    assert user["documents"] is None and answer["content"].startswith("Hausman")
    assert answer["tool_data"]["documents"] == []
    assert all(s["excerpt"] == "" and s["deleted"] for s in answer["tool_data"]["sources"])


def test_no_matching_excerpt_is_answered_without_the_model(env):
    m = Model()
    c = client(m)
    doc, conv = ready_document(env, c), conversation(c)
    _, ev = turn(c, conv, "zzz qqq", document_ids=[doc])
    assert dict(ev)["tool_data"]["data"]["no_sources"] is True and "topilmadi" in dict(ev)["done"]["text"]
    assert m.writer_calls == []


def test_the_ai_reads_only_non_confidential_documents_by_itself(env):
    m = Model(route='{"tool": "documents"}', answer="Javob [1].")
    c = client(m)
    secret = ready_document(env, c, title="Sir", confidential="true")
    conv = conversation(c)
    _, ev = turn(c, conv, "Hausman testi haqida nima yozilgan?")
    assert dict(ev)["route"]["by"] == "fallback"  # nothing to offer: the choice is not accepted
    assert "Sir" not in m.provider.calls[0][0].content

    # Attached by the user: read by the local model, and the conversation stays confidential.
    _, ev = turn(c, conv, "Hausman testi haqida nima yozilgan?", document_ids=[secret])
    assert dict(ev)["turn"]["conversation"]["local_only"] is True and dict(ev)["done"]["check"]["cited"] == [
        1
    ]


def test_the_shared_library_answers_every_user(env):
    """ADR-037: a book an admin opened is read by the AI in anybody's chat, without attaching it."""
    env.execute(text("UPDATE users SET role = 'admin' WHERE email = 'd1@uni.uz'"))
    env.commit()
    m = Model(route='{"tool": "documents"}', answer="Hausman testi qo‘llanadi [1].")
    admin, student = client(m), client(m, "d2@uni.uz")
    book = ready_document(env, admin, title="Darslik")
    conv = conversation(student)
    status, _ = turn(student, conv, "Hausman testi", document_ids=[book])
    assert status == 404  # private until it is shared
    assert admin.patch(f"/api/documents/{book}", json={"shared": True}).status_code == 200

    _, ev = turn(student, conv, "Hausman testi haqida nima yozilgan?")
    assert dict(ev)["route"] == {"tool": "documents", "by": "ai", "note": None}
    data = dict(ev)["tool_data"]["data"]
    assert data["documents"] == [{"id": book, "title": "Darslik"}] and data["sources"]

    # A book deleted by the admin takes its excerpts out of the student's conversation as well.
    assert admin.delete(f"/api/documents/{book}").status_code == 204
    answer = stored(student, conv)[-1]
    assert all(s["excerpt"] == "" and s["deleted"] for s in answer["tool_data"]["sources"])


def test_a_question_about_a_confidential_document_says_how_to_read_it(env):
    """Real model, 2026-12-28: «Menga kitob matni berilmadi», though the user had uploaded the book."""
    m = Model(route='{"tool": "chat"}', answer="Menga kitob berilmadi.")
    c = client(m)
    secret = ready_document(env, c, title="Sir", confidential="true")
    conv = conversation(c)
    _, ev = turn(c, conv, "Kitobda suv resurslari haqida nima deyilgan?")
    text_ = dict(ev)["done"]["text"]
    assert "«Sir»" in text_ and "biriktiring" in text_ and m.provider.calls == []
    assert dict(ev)["turn"]["conversation"]["local_only"] is False
    # an open document beside it is read, and the answer says that the other one was not
    m.route = '{"tool": "documents"}'
    ready_document(env, c, title="Ochiq")
    _, ev = turn(c, conv, "Hujjatlarimda Hausman testi haqida nima yozilgan?")
    data = dict(ev)["tool_data"]["data"]
    assert data["kind"] == "documents" and [d["title"] for d in data["documents"]] == ["Ochiq"]
    assert any("«Sir»" in n for n in data["notes"])
    assert secret not in [d["id"] for d in data["documents"]]


def embedded(env, c, **params):
    d = upload(c, **params).json()
    documents.process_document(env, d["id"], parse=fake_parse(BLOCKS), embedder=FakeEmbedder())
    env.expire_all()
    return d["id"]


def test_a_book_on_the_subject_is_read_before_the_ai_answers_from_memory(env):
    """ADR-049: the router chose plain chat, but an uploaded book is about what was asked."""
    answer = "Hausman testi qo‘llanadi [1].\n\n**Umumiy bilimdan qo‘shimcha**\nU ikki modelni solishtiradi."
    m = Model(answer=answer)
    c = client(m)
    c.app.dependency_overrides[get_embedder] = FakeEmbedder
    book = embedded(env, c, title="Darslik")
    conv = conversation(c)
    _, ev = turn(c, conv, "Hausman testi nima?")
    assert dict(ev)["route"] == {"tool": "documents", "by": "books", "note": None}
    data = dict(ev)["tool_data"]["data"]
    assert data["documents"] == [{"id": book, "title": "Darslik"}] and data["sources"]
    assert dict(ev)["done"]["text"] == answer and dict(ev)["done"]["check"]["cited"] == [1]
    assert "".join(d["text"] for k, d in ev if k == "delta") == answer
    assert "Umumiy bilimdan qo‘shimcha" in m.writer_calls[-1][0].content
    assert stored(c, conv)[1]["tool"] == "documents"

    # Another subject, or the plain chat chosen by the user: the book is left alone.
    m.answer = "Oddiy javob"
    _, ev = turn(c, conv, "Lizing nima?")
    assert dict(ev)["route"] == {"tool": "chat", "by": "ai", "note": None}
    _, ev = turn(c, conv, "Hausman testi nima?", tool="chat")
    assert dict(ev)["route"]["by"] == "user" and "tool_data" not in dict(ev)


def test_a_book_without_the_answer_gives_way_to_general_knowledge(env):
    class Silent(Model):
        def respond(self, messages):
            if "Parchalar:" in messages[-1].content:
                return "Yuklangan hujjatlarda bu savolga javob topilmadi."
            return super().respond(messages)

    c = client(Silent(answer="Umumiy javob."))
    c.app.dependency_overrides[get_embedder] = FakeEmbedder
    embedded(env, c, title="Darslik")
    conv = conversation(c)
    _, ev = turn(c, conv, "Hausman testini kim o‘ylab topgan?")
    routes = [d for k, d in ev if k == "route"]
    assert [(r["tool"], r["by"]) for r in routes] == [("documents", "books"), ("chat", "books")]
    assert "topilmadi" in routes[1]["note"]
    assert "".join(d["text"] for k, d in ev if k == "delta") == "Umumiy javob."  # the refusal is not shown
    answer = stored(c, conv)[1]
    assert answer["content"] == "Umumiy javob." and answer["tool"] is None and answer["tool_data"] is None


def test_a_confidential_book_on_the_subject_is_named_but_not_opened(env):
    m = Model(answer="Oddiy javob")
    c = client(m)
    c.app.dependency_overrides[get_embedder] = FakeEmbedder
    embedded(env, c, title="Sir", confidential="true")
    conv = conversation(c)
    _, ev = turn(c, conv, "Hausman testi nima?")
    route = dict(ev)["route"]
    assert route["tool"] == "chat" and "«Sir»" in route["note"] and "biriktiring" in route["note"]
    assert all("Qat’iy effektlar" not in x.content for call in m.provider.calls for x in call)
    _, ev = turn(c, conv, "Lizing nima?")
    assert dict(ev)["route"]["note"] is None

    # Beside an open book it is named under the answer only when it is on the subject too.
    m.answer = "Hausman testi qo‘llanadi [1]."
    embedded(env, c, title="Ochiq")
    _, ev = turn(c, conv, "Hausman testi nima?")
    assert [d["title"] for d in dict(ev)["tool_data"]["data"]["documents"]] == ["Ochiq"]
    assert any("«Sir»" in n for n in dict(ev)["tool_data"]["data"]["notes"])
    env.execute(
        text(
            "UPDATE document_chunks SET embedding = NULL FROM documents d "
            "WHERE d.id = document_id AND d.title = 'Sir'"
        )
    )
    env.commit()
    _, ev = turn(c, conv, "Hausman testi nima?")
    assert dict(ev)["tool_data"]["data"]["notes"] == []


def test_a_book_that_only_touches_the_subject_is_named_beside_a_general_answer(env, monkeypatch):
    """Real model, 2027-01-02: a question on exchange rates was answered from a book on digital currencies."""
    monkeypatch.setattr("app.chat.tool_turn.ABOUT", 1.1)
    c = client(Model(answer="Oddiy javob"))
    c.app.dependency_overrides[get_embedder] = FakeEmbedder
    embedded(env, c, title="Darslik")
    conv = conversation(c)
    _, ev = turn(c, conv, "Hausman testi nima?")
    route = dict(ev)["route"]
    assert route["tool"] == "chat" and "«Darslik»" in route["note"] and "«kitobda»" in route["note"]
    _, ev = turn(c, conv, "Kitobda Hausman testi haqida nima deyilgan?")
    assert dict(ev)["route"] == {"tool": "documents", "by": "rule", "note": None}


def test_the_chat_answers_when_the_books_can_not_be_compared(env):
    class Down(FakeEmbedder):
        def embed(self, texts):
            raise EmbeddingError("down")

    c = client(Model(answer="Oddiy javob"))
    c.app.dependency_overrides[get_embedder] = Down
    embedded(env, c, title="Darslik")
    _, ev = turn(c, conversation(c), "Hausman testi nima?")
    assert dict(ev)["route"]["tool"] == "chat" and dict(ev)["done"]["text"] == "Oddiy javob"


def test_refusals(env):
    c, other = client(Model()), client(Model(), email="d2@uni.uz")
    doc, conv = ready_document(env, c), conversation(c)
    assert turn(c, conv, "  ")[0] == 422
    assert turn(other, conv, "Salom")[0] == 404
    assert turn(other, conversation(other), "Salom", document_ids=[doc])[0] == 404
    assert turn(other, conversation(other), "Salom", tool="documents")[0] == 409
    assert turn(c, conv, "Salom", tool="shell")[0] == 422
    assert env.get(Document, __import__("uuid").UUID(doc)) is not None


def test_interrupted_answer_is_kept_as_partial(env):
    m = Model(answer="Uzun javob matni")
    m.provider.fail_after = 4
    c = client(m)
    conv = conversation(c)
    _, ev = turn(c, conv, "Savol", tool="chat")
    assert kinds(ev)[-2:] == ["error", "saved"]
    answer = stored(c, conv)[1]
    assert answer["status"] == "partial" and answer["content"] == "Uzun"


def test_supply_and_demand_is_solved_without_a_model(env):
    m = Model()
    c = client(m)
    conv = conversation(c, local_only=True)
    status, ev = turn(c, conv, "Talab Qd = 100 - 4P, taklif Qs = 10 + 5P. Muvozanat narxini toping")
    assert status == 200 and kinds(ev) == ["turn", "route", "tool_data", "done", "saved"]
    assert dict(ev)["route"] == {"tool": "market", "by": "rule", "note": None}
    turn(c, conv, "narx 15 bo‘lsa-chi?")
    _, first, _, second = stored(c, conv)
    assert first["tool"] == "market" and first["provider"] is None and first["status"] == "complete"
    assert first["tool_data"]["equilibrium"] == [{"price": 10.0, "quantity": 60.0}]
    assert second["tool_data"]["prices"][0]["gap"] == 45 and "ortiqcha taklif" in second["content"]
    assert m.provider.calls == []
    r = c.post(f"/api/reports/conversations/{conv}", json={})
    assert r.status_code == 200 and len(r.content) > 5000


TANNARX = "Amaliy mashg‘ulot uchun «Mahsulot tannarxi» mavzusida 3 ta misol kerak"


def test_practice_problems_are_made_without_a_model(env):
    m = Model()
    c = client(m)
    conv = conversation(c, local_only=True)
    status, ev = turn(c, conv, TANNARX)
    assert status == 200 and kinds(ev) == ["turn", "route", "tool_data", "done", "saved"]
    assert dict(ev)["route"] == {"tool": "practice", "by": "rule", "note": None}
    turn(c, conv, "yana 3 ta")
    _, first, _, second = stored(c, conv)
    assert first["tool"] == "practice" and first["provider"] is None and first["status"] == "complete"
    assert first["tool_data"]["by"] == "program" and len(first["tool_data"]["problems"]) == 3
    titles = {p["title"] for x in (first, second) for p in x["tool_data"]["problems"]}
    assert len(titles) == 6 and "shartli" in first["content"] and "### 3-masala yechimi" in first["content"]
    assert m.provider.calls == []
    r = c.post(f"/api/reports/conversations/{conv}", json={})
    assert r.status_code == 200 and len(r.content) > 5000


def test_practice_problems_on_another_topic_are_written_by_the_model_and_checked(env):
    good = json.dumps(EXAMPLE, ensure_ascii=False)
    m = Model(answer=good)
    replies = iter(["Mana masala", good, *["{}"] * 3])  # the first is written again, the second never passes
    m.respond_problem = lambda: next(replies)
    m.provider.respond = lambda messages: m.respond_problem()
    c = client(m)
    conv = conversation(c)
    _, ev = turn(c, conv, "Mehnat unumdorligi mavzusida 2 ta masala tuz")
    assert kinds(ev) == ["turn", "route", "tool_data", "done", "saved"]
    answer = stored(c, conv)[1]
    assert answer["status"] == "complete" and answer["provider"] == "ollama"
    data = answer["tool_data"]
    assert data["by"] == "ai" and data["asked"] == 2 and len(data["problems"]) == 1
    assert data["problems"][0]["results"][-1]["value"] == 25
    assert "≈" not in answer["content"] and "**25%**" in answer["content"]
    assert "2 ta so‘ralgan edi, 1 tasi tuzildi" in answer["content"]
    assert len(m.provider.calls) == 5


def test_an_answer_written_again_takes_the_place_of_the_old_one(env):
    m = Model(answer="Birinchi javob")
    c = client(m)
    conv = conversation(c)
    turn(c, conv, "Kirish savoli", tool="chat")
    turn(c, conv, "Panel nima?", tool="chat")
    before = stored(c, conv)
    m.answer = "Ikkinchi javob"
    status, ev = turn(c, conv, "Panel nima?", tool="chat", replace=True)
    assert status == 200 and dict(ev)["done"]["text"] == "Ikkinchi javob"
    after = stored(c, conv)
    assert [x["content"] for x in after] == [
        "Kirish savoli",
        "Birinchi javob",
        "Panel nima?",
        "Ikkinchi javob",
    ]
    assert [x["id"] for x in after] == [x["id"] for x in before]
    assert dict(ev)["turn"]["user_message_id"] == after[2]["id"]
    assert dict(ev)["saved"]["message_id"] == after[3]["id"]
    # The model sees the conversation before the question, not its own old answer to it.
    seen = [x.content for x in m.writer_calls[-1]][1:]
    assert seen == ["Kirish savoli", "Birinchi javob", "Panel nima?"]


def test_a_search_written_again_forgets_the_works_of_the_old_answer(env):
    m = Model(answer="Topildi [1].")
    c = client(m)
    conv = conversation(c)
    turn(c, conv, "Pul o‘tkazmalari", tool="search")
    assert stored(c, conv)[1]["tool_data"]["works"]
    m.answer = "Oddiy javob"
    turn(c, conv, "Pul o‘tkazmalari", tool="chat", replace=True)
    answer = stored(c, conv)[1]
    assert answer["content"] == "Oddiy javob" and answer["tool"] is None and answer["tool_data"] is None


def test_a_failed_new_answer_leaves_the_old_one(env):
    m = Model(answer="Uzun javob matni")
    c = client(m)
    conv = conversation(c)
    turn(c, conv, "Savol", tool="chat")
    old = stored(c, conv)
    m.provider.fail_after = 4
    _, ev = turn(c, conv, "Savol", tool="chat", replace=True)
    assert kinds(ev)[-2:] == ["error", "saved"] and dict(ev)["saved"]["message_id"] is None
    assert stored(c, conv) == old
    # The databases are down: the works found before are not lost either.
    m.provider.fail_after = None
    turn(c, conv, "Pul o‘tkazmalari", tool="search")
    old = stored(c, conv)
    down = client(m, transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    with env.bind.begin() as db:
        db.execute(text("TRUNCATE connector_cache"))
    _, ev = turn(down, conv, "Pul o‘tkazmalari", tool="search", replace=True)
    assert dict(ev)["error"]["code"] == "nothing_found"
    assert stored(c, conv) == old


def test_a_failed_answer_is_replaced_by_a_new_one(env):
    m = Model(answer="Uzun javob matni")
    m.provider.fail_after = 4
    c = client(m)
    conv = conversation(c)
    turn(c, conv, "Savol", tool="chat")
    m.provider.fail_after = 0  # brings nothing: the part written before stays
    turn(c, conv, "Savol", tool="chat", replace=True)
    assert [x["content"] for x in stored(c, conv)] == ["Savol", "Uzun"]
    m.provider.fail_after = None
    turn(c, conv, "Savol", tool="chat", replace=True)
    question, answer = stored(c, conv)
    assert (answer["content"], answer["status"], answer["error_code"]) == (
        "Uzun javob matni",
        "complete",
        None,
    )


def test_only_the_last_question_with_its_files_is_answered_again(env):
    c = client(Model())
    conv = conversation(c)
    assert turn(c, conv, "Savol", replace=True)[0] == 409  # nothing asked yet
    turn(c, conv, "Savol", tool="chat")
    assert turn(c, conv, "Boshqa savol", tool="chat", replace=True)[0] == 409
    assert turn(client(Model(), email="d2@uni.uz"), conv, "Savol", replace=True)[0] == 404
    doc = ready_document(env, c)
    turn(c, conv, "Pul o‘tkazmalari iste’molga qanday ta’sir qiladi?", document_ids=[doc])
    status, body = turn(c, conv, "Pul o‘tkazmalari iste’molga qanday ta’sir qiladi?", replace=True)
    assert status == 409 and "fayl" in body["detail"]
    n = len(stored(c, conv))
    question = "Pul o‘tkazmalari iste’molga qanday ta’sir qiladi?"
    assert turn(c, conv, question, document_ids=[doc], replace=True)[0] == 200
    assert len(stored(c, conv)) == n


def remembered(env, c, *works):
    """Articles read before (ADR-043), about the methods FakeEmbedder knows."""
    from app.db.session import get_sessionmaker
    from app.search.memory import ArticleMemory, text_key
    from tests.fakes import FakeReader
    from tests.integration.test_article_memory import full

    env.execute(text("TRUNCATE read_articles"))
    env.commit()
    memory = ArticleMemory(get_sessionmaker())
    for w in works:
        page = "Natijalar: Hausman testi panel ma’lumotlarda 12,5 foizga aniqroq tanlov beradi. " * 4
        memory.save(text_key(w), w, full(w, "Title page", page))
    c.app.dependency_overrides[get_fulltext_reader] = lambda: FakeReader(["x"], memory)
    c.app.dependency_overrides[get_embedder] = FakeEmbedder


def test_articles_read_before_answer_a_question_that_did_not_ask_for_them(env):
    """ADR-050: no document is on the subject, but an article the program has read is."""
    from tests.integration.test_article_memory import work

    answer = "Aniqlik 12,5 foizga oshgan [1].\n\n**Umumiy bilimdan qo‘shimcha**\nIkki modelni solishtiradi."
    m = Model(answer=answer)
    c = client(m, transport=httpx.MockTransport(lambda req: pytest.fail("no database is asked")))
    remembered(env, c, work(1, "Hausman testi haqida"))
    conv = conversation(c)
    _, ev = turn(c, conv, "Hausman testi nima?")
    assert dict(ev)["route"] == {"tool": "search", "by": "articles", "note": None}
    shown, data = (d["data"] for k, d in ev if k == "tool_data")
    assert shown["read"] is None and shown["works"][0]["work"]["title"] == "Hausman testi haqida"
    assert data["memory"] and data["read"] == data["recalled"] == 1 and data["sources"] == []
    assert data["works"][0]["fulltext"]["remembered"]
    system, asked = (x.content for x in m.writer_calls[-1])
    assert "Umumiy bilimdan qo‘shimcha" in system and "To‘liq matndan (2-bet)" in asked
    done = dict(ev)["done"]
    assert done["text"] == answer and done["check"]["cited"] == [1]
    assert done["check"]["numbers"]["unverified"] == []
    assert stored(c, conv)[1]["tool"] == "search" and stored(c, conv)[1]["tool_data"]["memory"]

    # The user's own book goes first; another subject and the plain chat leave the articles alone.
    _, ev = turn(c, conv, "Lizing nima?")
    assert dict(ev)["route"] == {"tool": "chat", "by": "ai", "note": None}
    _, ev = turn(c, conv, "Hausman testi nima?", tool="chat")
    assert dict(ev)["route"]["by"] == "user" and "tool_data" not in dict(ev)
    embedded(env, c, title="Darslik")
    _, ev = turn(c, conv, "Hausman testi nima?")
    assert dict(ev)["route"]["by"] == "books"


def test_articles_that_do_not_answer_give_way_to_general_knowledge(env):
    from app.chat.tool_turn import ARTICLES_SILENT
    from tests.integration.test_article_memory import work

    class Silent(Model):
        def respond(self, messages):
            if "Ishlarning hech birida" in messages[0].content:
                return ARTICLES_SILENT
            return super().respond(messages)

    c = client(Silent(answer="Oddiy javob"))
    remembered(env, c, work(1, "Hausman testi haqida"))
    conv = conversation(c)
    _, ev = turn(c, conv, "Hausman testi nima?")
    routes = [d for k, d in ev if k == "route"]
    assert [r["tool"] for r in routes] == ["search", "chat"]
    assert routes[1] == {"tool": "chat", "by": "articles", "note": ARTICLES_SILENT}
    assert "".join(d["text"] for k, d in ev if k == "delta") == "Oddiy javob"
    kept = stored(c, conv)[1]
    assert kept["tool"] is None and kept["content"] == "Oddiy javob" and kept["tool_data"] is None
