"""The document vector path with the REAL local embedding model (no fakes for embeddings).

Deselected by default. Needs PostgreSQL + pgvector (TEST_DATABASE_URL) and a local Ollama with the model:
    EMBEDDING_MODEL=bge-m3 [EMBEDDING_BASE_URL=http://localhost:11434] uv run pytest -q -m ollama
The model name comes only from the environment (ADR-002/009); without it the tests are skipped.
"""

import os
import uuid

import pytest
from sqlalchemy import text

from app.db.models import Document
from app.documents import service
from app.documents.chunker import Block
from app.documents.embeddings import EmbeddingError, OllamaEmbedder
from app.documents.reembed import reembed_documents
from tests.integration import test_documents as td

pytestmark = [pytest.mark.integration, pytest.mark.ollama]
env = td.env  # the same fixture (users d1/d2, empty documents table, temporary STORAGE_DIR)
MODEL = os.environ.get("EMBEDDING_MODEL", "")
BASE_URL = os.environ.get("EMBEDDING_BASE_URL") or "http://localhost:11434"

# Real sentences from demo/docs/src/panel_regressiya.html and pul_massasi_inflyatsiya.html.
BLOCKS = [
    Block("heading", "3. Hausman testi", 1),
    Block(
        "text",
        "FE va RE dan qaysi birini tanlash Hausman spetsifikatsiya testi bilan tekshiriladi. Amaliy qoida: "
        "p-qiymat 0,05 dan kichik bo‘lsa, fiksirlangan ta’sirlar modeli afzal.",
        1,
    ),
    Block("heading", "4. Standart xatolar va vaqt ta’sirlari", 1),
    Block(
        "text",
        "Bir obyektning turli yillardagi xatolari odatda o‘zaro bog‘liq bo‘ladi. Shuning uchun standart "
        "xatolarni obyektlar bo‘yicha klasterlash tavsiya etiladi.",
        1,
    ),
    Block("heading", "1. Miqdoriy pul nazariyasi", 2),
    Block(
        "text",
        "Pul massasi va narxlar darajasi o‘rtasidagi bog‘liqlikni tushuntirishda eng ko‘p qo‘llaniladigan "
        "sxema — almashinuv tenglamasi: M · V = P · Y.",
        2,
    ),
    Block("heading", "3. Pul-kredit siyosatining transmissiya kanallari", 2),
    Block(
        "text",
        "Valyuta kursi kanali: kurs o‘zgarishi import narxlari orqali ichki narxlarga o‘tadi. Kutilmalar "
        "kanali: markaziy bank bayonotlari va ishonchliligi inflyatsion kutilmalarni shakllantiradi.",
        2,
    ),
]


@pytest.fixture
def real_embedder():
    if not MODEL:
        pytest.skip("EMBEDDING_MODEL is not set (e.g. EMBEDDING_MODEL=bge-m3)")
    # batch_size=3 so that the four chunks need two requests (batching is exercised for real)
    return OllamaEmbedder(BASE_URL, MODEL, batch_size=3, timeout=600, query_timeout=300)


def _doc(env, embedder):
    c = td.login("d1@uni.uz")
    d = td.upload(c).json()
    res = service.process_document(
        env["db"], uuid.UUID(d["id"]), parse=td.fake_parse(BLOCKS), embedder=embedder
    )
    doc = env["db"].get(Document, uuid.UUID(d["id"]))
    env["db"].refresh(doc)
    return doc, res


def test_real_model_vectors_are_stored_with_one_dimension_and_model_name(env, real_embedder):
    doc, res = _doc(env, real_embedder)
    assert res["embedded"] is True and res["chunks"] == 4
    assert doc.embedding_model == MODEL
    with env["db"].bind.connect() as conn:
        dims = (
            conn.execute(
                text("SELECT vector_dims(embedding) FROM document_chunks WHERE document_id = :d"),
                {"d": doc.id},
            )
            .scalars()
            .all()
        )
    assert len(dims) == 4 and len(set(dims)) == 1 and dims[0] > 0
    print(f"\n{MODEL}: {dims[0]} dimensions")


@pytest.mark.parametrize(
    ("question", "heading"),
    [
        ("Qat’iy va tasodifiy effektlardan qaysi birini tanlash kerak?", "3. Hausman testi"),
        ("Хаусман тести нима учун керак?", "3. Hausman testi"),  # Uzbek, Cyrillic script
        ("Как выбрать между фиксированными и случайными эффектами?", "3. Hausman testi"),  # Russian
        ("Стандарт хатоларни нима учун кластерлаш керак?", "4. Standart xatolar va vaqt ta’sirlari"),
        ("Что такое уравнение обмена?", "1. Miqdoriy pul nazariyasi"),
    ],
)
def test_real_model_vector_search_across_scripts_and_languages(env, real_embedder, question, heading):
    doc, _ = _doc(env, real_embedder)
    hits = service.retrieve(env["db"], [doc], question, 1, real_embedder)
    assert hits and hits[0].heading == heading


def test_real_model_reembeds_a_document_parsed_without_embeddings(env, real_embedder, monkeypatch):
    # parsed while embeddings were off (EMBEDDING_MODEL is set for this test run, so switch it off here)
    with monkeypatch.context() as m:
        m.setattr(service, "embedder_from_settings", lambda settings: None)
        doc, res = _doc(env, None)
    assert res["embedded"] is False and doc.embedding_model is None
    # Cyrillic question: full-text search finds nothing in a Latin-script document
    assert service.retrieve(env["db"], [doc], "Хаусман тести нима учун керак?", 3, real_embedder) == []
    report = reembed_documents(env["db"], real_embedder, progress=lambda _: None)
    assert report.embedded == [doc.id] and report.chunks == 4 and report.error is None
    env["db"].expire_all()
    doc = env["db"].get(Document, doc.id)
    assert doc.embedding_model == MODEL
    hits = service.retrieve(env["db"], [doc], "Хаусман тести нима учун керак?", 1, real_embedder)
    assert hits and hits[0].heading == "3. Hausman testi"
    assert reembed_documents(env["db"], real_embedder, progress=lambda _: None).candidates == 0


def test_answer_falls_back_to_fulltext_when_the_embedding_server_is_down(env, real_embedder):
    from tests.fakes import FakeProvider

    # the document was embedded by the real model; at question time the server is unreachable
    down = OllamaEmbedder("http://127.0.0.1:9", MODEL, query_timeout=5)
    with pytest.raises(EmbeddingError):
        down.embed_query("savol")
    c = td._client("d1@uni.uz", td._runtime(FakeProvider("ollama", "local", text="Hausman testi [1].")), down)
    td._ready_doc(env, c, blocks=BLOCKS, embedder=real_embedder)
    _, events = td.ask(c, "Hausman testi qachon qo‘llanadi?")
    meta = events[0][1]
    assert meta["retrieval"] == "fulltext"
    assert "Embedding modeli javob bermadi — faqat matnli qidiruv ishlatildi." in meta["notes"]
    assert meta["sources"] and meta["sources"][0]["heading"] == "3. Hausman testi"
    assert events[-1][0] == "done" and events[-1][1]["cited"] == [1]


def test_upload_with_the_embedding_server_down_keeps_the_document(env):
    if not MODEL:
        pytest.skip("EMBEDDING_MODEL is not set")
    doc, res = _doc(env, OllamaEmbedder("http://127.0.0.1:9", MODEL, timeout=5))
    assert doc.status == "ready" and doc.embedding_model is None and res["embedded"] is False
    assert "ConnectError" in res["embedding_error"]
