"""Documents on real PostgreSQL + pgvector. Docling and the embedder are replaced by test fakes here
(the real Docling parse is covered by tests/unit/test_docling_parser.py)."""

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth.service import create_user
from app.db.models import Document
from app.documents import service
from app.documents.chunker import Block, normalize_for_search
from app.documents.parser import ParsedDocument
from app.jobs import queue
from app.main import create_app
from tests.docx_sample import sample_docx

pytestmark = pytest.mark.integration
PW = "doc-test-parol-1"
PDF = (Path(__file__).resolve().parents[1] / "fixtures" / "documents" / "test_uz_2pages.pdf").read_bytes()
VOCAB = ["inflyatsiya", "otkazma", "hausman", "galla"]


class FakeEmbedder:
    """Deterministic 4-d vectors from keyword counts (test-only)."""

    model = "fake-embed"
    query_timeout = 60.0

    def __init__(self):
        self.calls = 0

    def embed(self, texts, timeout=None):
        self.calls += 1
        out = []
        for t in texts:
            n = normalize_for_search(t)
            out.append([float(n.count(w)) + 0.01 for w in VOCAB])
        return out

    def embed_query(self, text):
        return self.embed([text])[0]


def fake_parse(blocks, pages=2):
    def parse(path, ocr=False):
        assert Path(path).exists()
        return ParsedDocument(pages=pages, blocks=blocks)

    return parse


BLOCKS = [
    Block("heading", "Kirish", 1),
    Block("text", "Pul o‘tkazmalari uy xo‘jaliklari iste’molini barqarorlashtiradi.", 1),
    Block("heading", "Metodologiya", 1),
    Block("text", "Qat’iy effektlar va Hausman testi qo‘llanadi.", 2),
    Block("table", "| Inflyatsiya | -0,10 |", 2),
]


@pytest.fixture
def env(session, migrated_db, tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    monkeypatch.setenv("UPLOAD_MAX_MB", "1")
    from app.core.config import get_settings

    get_settings.cache_clear()
    with migrated_db.begin() as c:
        c.execute(text("TRUNCATE documents CASCADE"))
    a = create_user(session, "d1@uni.uz", PW)
    b = create_user(session, "d2@uni.uz", PW)
    return {"a": a, "b": b, "db": session, "tmp": tmp_path}


def login(email):
    c = TestClient(create_app())
    assert c.post("/api/auth/login", json={"email": email, "password": PW}).status_code == 200
    return c


def upload(c, data=PDF, **params):
    params.setdefault("filename", "test%20hujjat.pdf")
    return c.post("/api/documents", params=params, content=data, headers={"content-type": "application/pdf"})


def test_upload_requires_login(env):
    assert upload(TestClient(create_app())).status_code == 401


def test_upload_stores_file_and_queues_parse_job(env):
    c = login("d1@uni.uz")
    r = upload(c, title="Mening%20maqolam")
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["status"] == "queued" and d["title"] == "Mening maqolam" and d["filename"] == "test hujjat.pdf"
    assert d["size_bytes"] == len(PDF) and d["confidential"] is False
    assert len(list((env["tmp"] / "uploads").glob("*.pdf"))) == 1
    with env["db"].bind.connect() as conn:
        job = conn.execute(text("SELECT type, payload FROM jobs ORDER BY id DESC LIMIT 1")).one()
    assert job.type == "parse_document" and job.payload["document_id"] == d["id"]
    assert [x["id"] for x in c.get("/api/documents").json()] == [d["id"]]


def test_stored_path_equals_the_pre_storage_layout(env):
    """ADR-024: the Storage seam keeps STORAGE_DIR/uploads/<uuid>.<ext> and stores that path in the row."""
    r = upload(login("d1@uni.uz"))
    doc = env["db"].get(Document, uuid.UUID(r.json()["id"]))
    assert doc.storage_path == str(Path(str(env["tmp"])) / "uploads" / f"{doc.id}.pdf")
    assert Path(doc.storage_path).read_bytes() == PDF


def test_upload_validation(env):
    c = login("d1@uni.uz")
    assert upload(c, data=b"not a pdf").status_code == 415
    assert upload(c, data=b"").status_code == 422
    assert upload(c, data=b"%PDF-" + b"0" * (1024 * 1024 + 10)).status_code == 413


def test_docx_upload_is_detected_by_content(env):
    c = login("d1@uni.uz")
    r = upload(c, data=sample_docx(), filename="maqola.docx")
    assert r.status_code == 201, r.text
    assert r.json()["filename"] == "maqola.docx" and r.json()["status"] == "queued"
    doc = env["db"].get(Document, uuid.UUID(r.json()["id"]))
    assert doc.mime == service.DOCX_MIME and doc.storage_path.endswith(".docx")
    # a Word file named .pdf is still stored as DOCX (the name is not trusted)
    renamed = upload(c, data=sample_docx(), filename="nomi.pdf")
    assert env["db"].get(Document, uuid.UUID(renamed.json()["id"])).storage_path.endswith(".docx")


def test_other_office_and_zip_files_are_refused(env):
    import io
    import zipfile

    c = login("d1@uni.uz")
    old_doc = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 100
    r = upload(c, data=old_doc, filename="eski.doc")
    assert r.status_code == 415 and ".docx" in r.json()["detail"]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:  # an XLSX-like package: a ZIP without word/document.xml
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("xl/workbook.xml", "<workbook/>")
    assert upload(c, data=buf.getvalue(), filename="jadval.xlsx").status_code == 415
    assert upload(c, data=b"PK\x03\x04 buzilgan", filename="x.docx").status_code == 415
    bomb = io.BytesIO()  # 21 MB of zeros compress to ~20 KB; the upload limit here is 1 MB (× 20 unpacked)
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", b"\0" * (21 * 1024 * 1024))
    assert len(bomb.getvalue()) < 1024 * 1024
    r = upload(c, data=bomb.getvalue(), filename="katta.docx")
    assert r.status_code == 413 and "ochilganda" in r.json()["detail"]
    assert not list((env["tmp"] / "uploads").glob("*"))


def test_documents_are_private_to_owner(env):
    d = upload(login("d1@uni.uz")).json()
    other = login("d2@uni.uz")
    assert other.get(f"/api/documents/{d['id']}").status_code == 404
    assert other.delete(f"/api/documents/{d['id']}").status_code == 404
    assert other.get("/api/documents").json() == []


def test_process_document_stores_chunks_embeddings_and_fts(env):
    c = login("d1@uni.uz")
    d = upload(c).json()
    emb = FakeEmbedder()
    res = service.process_document(env["db"], uuid.UUID(d["id"]), parse=fake_parse(BLOCKS), embedder=emb)
    assert res == {"pages": 2, "chunks": 3, "ocr_pages": 0, "embedded": True}
    got = c.get(f"/api/documents/{d['id']}").json()
    assert got["status"] == "ready" and got["chunks"] == 3 and got["embedding_model"] == "fake-embed"
    with env["db"].bind.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT kind, heading, page_from, vector_dims(embedding) AS dims FROM document_chunks "
                "WHERE document_id = :d ORDER BY ord"
            ),
            {"d": d["id"]},
        ).all()
    assert [(r.kind, r.heading, r.page_from, r.dims) for r in rows] == [
        ("text", "Kirish", 1, 4),
        ("text", "Metodologiya", 2, 4),
        ("table", "Metodologiya", 2, 4),
    ]
    # re-running replaces, never duplicates
    service.process_document(env["db"], uuid.UUID(d["id"]), parse=fake_parse(BLOCKS), embedder=emb)
    assert c.get(f"/api/documents/{d['id']}").json()["chunks"] == 3


def test_retrieval_hybrid_finds_relevant_chunk_with_page(env):
    c = login("d1@uni.uz")
    d = upload(c).json()
    emb = FakeEmbedder()
    service.process_document(env["db"], uuid.UUID(d["id"]), parse=fake_parse(BLOCKS), embedder=emb)
    doc = env["db"].get(Document, uuid.UUID(d["id"]))
    env["db"].refresh(doc)
    hits = service.retrieve(env["db"], [doc], "Hausman testi nima uchun kerak?", 2, emb)
    assert hits and hits[0].heading == "Metodologiya" and hits[0].page_from == 2
    # full-text alone (no embedder): Uzbek suffix + apostrophe variant still matches via prefix search
    fts = service.retrieve(env["db"], [doc], "o'tkazma", 3, None)
    assert fts and fts[0].heading == "Kirish"


def test_sensitive_content_marks_document_confidential(env):
    c = login("d1@uni.uz")
    d = upload(c).json()
    blocks = [Block("text", "Xodim pasporti AA1234567, maosh ma’lumotlari.", 1)]
    service.process_document(env["db"], uuid.UUID(d["id"]), parse=fake_parse(blocks, 1), embedder=None)
    got = c.get(f"/api/documents/{d['id']}").json()
    assert got["confidential"] is True and got["confidential_reason"] == "sensitive_data"
    assert got["embedding_model"] is None
    # the flag is sticky
    assert c.patch(f"/api/documents/{d['id']}", json={"confidential": False}).status_code == 409


def test_empty_parse_fails_with_uzbek_reason(env):
    c = login("d1@uni.uz")
    d = upload(c).json()
    with pytest.raises(service.DocumentError):
        service.process_document(env["db"], uuid.UUID(d["id"]), parse=fake_parse([], 3), embedder=None)
    got = c.get(f"/api/documents/{d['id']}").json()
    assert got["status"] == "failed" and "matn topilmadi" in got["error"]


def test_ocr_pages_are_stored_and_returned(env):
    """ADR-020: the API says how many pages were read by OCR (the UI shows a warning for those documents)."""
    c = login("d1@uni.uz")
    plain, scanned = upload(c).json(), upload(c).json()
    assert plain["ocr_pages"] is None  # not parsed yet

    def ocr_parse(path, ocr=False):
        assert ocr is True  # OCR is on by default; the parser decides per document whether it is needed
        return ParsedDocument(pages=2, blocks=BLOCKS, ocr_pages=[1, 2])

    service.process_document(env["db"], uuid.UUID(plain["id"]), parse=fake_parse(BLOCKS), embedder=None)
    res = service.process_document(env["db"], uuid.UUID(scanned["id"]), parse=ocr_parse, embedder=None)
    assert res["ocr_pages"] == 2
    assert c.get(f"/api/documents/{plain['id']}").json()["ocr_pages"] == 0
    got = c.get(f"/api/documents/{scanned['id']}").json()
    assert got["status"] == "ready" and got["ocr_pages"] == 2 and got["pages"] == 2


def test_ocr_engine_missing_fails_with_reason_without_retry(env):
    from app.documents.parser import OcrUnavailable

    c = login("d1@uni.uz")
    d = upload(c).json()

    def no_engine(path, ocr=False):
        raise OcrUnavailable("OCR vositasi ishga tushmadi (tesseract; tillar: uzb)")

    with pytest.raises(service.DocumentError):
        service.process_document(env["db"], uuid.UUID(d["id"]), parse=no_engine, embedder=None)
    got = c.get(f"/api/documents/{d['id']}").json()
    # DocumentError = the job is not retried; the reason names the engine for the administrator
    assert got["status"] == "failed" and "tesseract" in got["error"] and "ADR-020" in got["error"]


def test_empty_ocr_result_and_ocr_off_have_their_own_reasons(env, monkeypatch):
    c = login("d1@uni.uz")
    d = upload(c).json()

    def nothing_read(path, ocr=False):
        return ParsedDocument(pages=1, blocks=[], ocr_pages=[1])

    with pytest.raises(service.DocumentError):
        service.process_document(env["db"], uuid.UUID(d["id"]), parse=nothing_read, embedder=None)
    err = c.get(f"/api/documents/{d['id']}").json()["error"]
    assert "matn topilmadi" in err and "OCR orqali ham" in err

    monkeypatch.setenv("DOCS_OCR_ENABLED", "false")
    from app.core.config import get_settings

    get_settings.cache_clear()
    d2 = upload(c).json()
    with pytest.raises(service.DocumentError):
        service.process_document(env["db"], uuid.UUID(d2["id"]), parse=fake_parse([], 1), embedder=None)
    err = c.get(f"/api/documents/{d2['id']}").json()["error"]
    assert "matn topilmadi" in err and "OCR o‘chirilgan" in err


def test_patch_and_delete(env):
    c = login("d1@uni.uz")
    d = upload(c).json()
    r = c.patch(f"/api/documents/{d['id']}", json={"title": "Yangi nom", "confidential": True})
    assert r.json()["title"] == "Yangi nom" and r.json()["confidential_reason"] == "user"
    assert c.delete(f"/api/documents/{d['id']}").status_code == 204
    assert c.get(f"/api/documents/{d['id']}").status_code == 404
    assert list((env["tmp"] / "uploads").glob("*.pdf")) == []


def test_documents_migration_downgrade_and_upgrade(migrated_db, alembic_cfg):
    from alembic import command

    command.downgrade(alembic_cfg, "0014")  # 0015: documents.shared (ADR-037)
    with migrated_db.connect() as conn:
        cols = conn.execute(
            text("SELECT column_name FROM information_schema.columns WHERE table_name = 'documents'")
        ).scalars()
        assert "shared" not in set(cols)
    command.downgrade(alembic_cfg, "0010")  # 0011: documents.ocr_pages (ADR-020)
    with migrated_db.connect() as conn:
        cols = conn.execute(
            text("SELECT column_name FROM information_schema.columns WHERE table_name = 'documents'")
        ).scalars()
        assert "ocr_pages" not in set(cols)
    command.downgrade(alembic_cfg, "0004")
    with migrated_db.connect() as conn:
        assert conn.execute(text("SELECT to_regclass('documents')")).scalar() is None
    command.upgrade(alembic_cfg, "head")


# --- question answering with citations ----------------------------------------------------------


def _runtime(*providers):
    from app.core.config import Settings
    from app.llm.router import ProviderHealthBook
    from app.llm.runtime import LLMRuntime

    return LLMRuntime(
        settings=Settings(_env_file=None),
        providers={p.name: p for p in providers},
        book=ProviderHealthBook(60, 30),
    )


def _client(email, rt, embedder=None):
    from app.api.documents import get_embedder
    from app.llm.runtime import get_llm_runtime

    app = create_app()
    app.dependency_overrides[get_llm_runtime] = lambda: rt
    app.dependency_overrides[get_embedder] = lambda: embedder
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"email": email, "password": PW}).status_code == 200
    return c


def _ready_doc(env, c, blocks=BLOCKS, embedder=None, **params):
    d = upload(c, **params).json()
    service.process_document(env["db"], uuid.UUID(d["id"]), parse=fake_parse(blocks), embedder=embedder)
    return d


def ask(c, question, **kw):
    from tests.integration.test_chat import parse_sse

    with c.stream("POST", "/api/documents/ask", json={"question": question, **kw}) as r:
        if r.status_code != 200:
            r.read()
            return r.status_code, r.json()
        return 200, parse_sse(r.read().decode())


def test_ask_answers_with_numbered_sources_and_pages(env):
    from tests.fakes import FakeProvider

    emb = FakeEmbedder()
    local = FakeProvider("ollama", "local", text="Hausman testi qo‘llanadi [1].")
    c = _client("d1@uni.uz", _runtime(local), emb)
    _ready_doc(env, c, embedder=emb)
    status, events = ask(c, "Qaysi test qo‘llanadi? Hausman")
    assert status == 200
    kinds = [e for e, _ in events]
    assert kinds[0] == "meta" and kinds[1] == "start" and kinds[-1] == "done"
    meta = events[0][1]
    assert meta["retrieval"] == "hybrid" and meta["persisted"] is False and meta["local_only"] is False
    first = meta["sources"][0]
    assert first["n"] == 1 and first["heading"] == "Metodologiya" and first["page_label"] == "2-bet"
    # the whole passage of a source can be read, by its owner only
    passage = f"/api/documents/{first['document_id']}/chunks/{first['chunk_id']}"
    body = c.get(passage).json()
    assert body["content"].startswith(first["excerpt"].rstrip("…")) and body["page_label"] == "2-bet"
    assert body["heading"] == "Metodologiya" and body["document_title"] == "test hujjat"
    assert c.get(f"/api/documents/{first['document_id']}/chunks/999999999").status_code == 404
    other = login("d2@uni.uz")
    assert other.get(passage).status_code == 404
    assert other.get(f"/api/documents/{first['document_id']}/sections").status_code == 404
    assert c.get(f"/api/documents/{first['document_id']}/sections").json() == []  # too short to have topics
    # the prompt carries numbered sources with section and page
    prompt = local.calls[0][-1].content
    assert "[1] «test hujjat», bo‘lim: Metodologiya, 2-bet" in prompt and "Savol:" in prompt
    done = events[-1][1]
    assert done["cited"] == [1] and done["uncited"] is False


def test_ask_flags_answers_without_citations(env):
    from tests.fakes import FakeProvider

    c = _client("d1@uni.uz", _runtime(FakeProvider("ollama", "local", text="Javob [9].")))
    _ready_doc(env, c)
    _, events = ask(c, "Hausman testi")
    assert events[0][1]["retrieval"] == "fulltext"
    assert events[-1][1]["cited"] == [] and events[-1][1]["uncited"] is True  # [9] is not a real source
    assert events[-1][1]["invalid_markers"] == ["[9]"]


def test_ask_confidential_document_never_goes_to_cloud(env):
    from tests.fakes import FakeProvider

    cloud = FakeProvider("anthropic", "cloud", text="bulut")
    c = _client("d1@uni.uz", _runtime(cloud))
    _ready_doc(env, c, confidential="true")
    _, events = ask(c, "Hausman testi")
    assert events[0][1]["local_only"] is True and events[0][1]["route_reason"] == "conversation_local_only"
    assert events[-1][0] == "error" and events[-1][1]["code"] == "local_required"
    assert cloud.calls == []


def test_ask_sensitive_question_is_local_only(env):
    from tests.fakes import FakeProvider

    cloud, local = FakeProvider("anthropic", "cloud"), FakeProvider("ollama", "local", text="ok [1]")
    c = _client("d1@uni.uz", _runtime(cloud, local))
    _ready_doc(env, c)
    _, events = ask(c, "Hausman testi, pasport AA1234567")
    assert events[0][1]["route_reason"] == "privacy_sensitive_data" and events[0][1]["privacy_findings"]
    assert cloud.calls == [] and len(local.calls) == 1


def test_ask_without_match_does_not_call_llm(env):
    from tests.fakes import FakeProvider

    local = FakeProvider("ollama", "local")
    c = _client("d1@uni.uz", _runtime(local))
    _ready_doc(env, c)
    _, events = ask(c, "kriptovalyuta blokcheyn")
    assert [e for e, _ in events] == ["meta", "delta", "done"]
    assert events[-1][1]["no_sources"] is True and local.calls == []


def test_ask_requires_ready_owned_documents(env):
    from tests.fakes import FakeProvider

    rt = _runtime(FakeProvider("ollama", "local"))
    a = _client("d1@uni.uz", rt)
    status, body = ask(a, "Hausman testi")
    assert status == 409 and "(PDF yoki DOCX) yuklang" in body["detail"]
    d = _ready_doc(env, a)
    b = _client("d2@uni.uz", rt)
    assert ask(b, "Hausman testi", document_ids=[d["id"]])[0] == 404
    assert ask(b, "Hausman testi")[0] == 409
    assert TestClient(create_app()).post("/api/documents/ask", json={"question": "xx"}).status_code == 401


def test_ask_falls_back_to_fulltext_when_embedder_fails(env):
    from app.documents.embeddings import EmbeddingError
    from tests.fakes import FakeProvider

    class Broken(FakeEmbedder):
        def embed(self, texts):
            if self.calls:
                raise EmbeddingError("down")
            return super().embed(texts)

    emb = Broken()
    c = _client("d1@uni.uz", _runtime(FakeProvider("ollama", "local", text="ok [1]")), emb)
    _ready_doc(env, c, embedder=emb)
    _, events = ask(c, "Hausman testi")
    assert events[0][1]["retrieval"] == "fulltext" and events[0][1]["notes"]
    assert events[-1][1]["cited"] == [1]


# --- embedding model unavailable, documents without vectors, re-embedding (ADR-022) ---------------------


class DownEmbedder(FakeEmbedder):
    def embed(self, texts):
        from app.documents.embeddings import EmbeddingError

        self.calls += 1
        raise EmbeddingError("Ollama embed: ConnectError")


def _dims(db, doc_id):
    with db.bind.connect() as conn:
        return (
            conn.execute(
                text(
                    "SELECT vector_dims(embedding) FROM document_chunks WHERE document_id = :d ORDER BY ord"
                ),
                {"d": str(doc_id)},
            )
            .scalars()
            .all()
        )


def test_embedding_outage_at_parse_keeps_document_searchable_by_full_text(env):
    c = login("d1@uni.uz")
    d = upload(c).json()
    res = service.process_document(
        env["db"], uuid.UUID(d["id"]), parse=fake_parse(BLOCKS), embedder=DownEmbedder()
    )
    assert res["embedded"] is False and "ConnectError" in res["embedding_error"] and res["chunks"] == 3
    got = c.get(f"/api/documents/{d['id']}").json()
    assert got["status"] == "ready" and got["error"] is None and got["embedding_model"] is None
    assert _dims(env["db"], d["id"]) == [None, None, None]
    doc = env["db"].get(Document, uuid.UUID(d["id"]))
    assert service.retrieve(env["db"], [doc], "Hausman testi", 2, None)[0].heading == "Metodologiya"


def test_ask_reports_fulltext_for_documents_without_vectors_then_hybrid_after_reembed(env):
    from app.documents.reembed import reembed_documents
    from tests.fakes import FakeProvider

    emb = FakeEmbedder()
    c = _client("d1@uni.uz", _runtime(FakeProvider("ollama", "local", text="ok [1]")), emb)
    _ready_doc(env, c, embedder=None)  # parsed before embeddings were enabled
    _, events = ask(c, "Hausman testi")
    meta = events[0][1]
    assert meta["retrieval"] == "fulltext" and emb.calls == 0  # the question is not embedded for nothing
    assert any("1 ta hujjat uchun embedding hali hisoblanmagan" in n for n in meta["notes"])
    report = reembed_documents(env["db"], emb, progress=lambda _: None)
    assert len(report.embedded) == 1 and report.chunks == 3 and report.error is None
    env["db"].expire_all()
    _, events = ask(c, "Hausman testi")
    assert events[0][1]["retrieval"] == "hybrid" and events[0][1]["notes"] == []


def test_reembed_is_idempotent_resumable_and_handles_model_change(env):
    from app.documents.reembed import pending_documents, reembed_documents

    c = login("d1@uni.uz")
    a = _ready_doc(env, c, embedder=None)
    b = _ready_doc(env, c, embedder=FakeEmbedder())  # already has fake-embed vectors
    out: list[str] = []
    db = env["db"]

    # dry run changes nothing
    r = reembed_documents(db, FakeEmbedder(), dry_run=True, progress=out.append)
    assert r.candidates == 1 and r.embedded == [] and _dims(db, a["id"]) == [None, None, None]
    assert "[1/1]" in out[0] and "3 bo‘lak" in out[0]

    # the embedding model is down: stops with the error, nothing half-written
    r = reembed_documents(db, DownEmbedder(), progress=out.append)
    assert r.error and r.embedded == [] and "XATO" in out[-1]
    assert db.get(Document, uuid.UUID(a["id"])).embedding_model is None

    emb = FakeEmbedder()
    r = reembed_documents(db, emb, progress=out.append)
    assert r.embedded == [uuid.UUID(a["id"])] and emb.calls == 1 and "tayyor" in out[-1]
    assert _dims(db, a["id"]) == [4, 4, 4]
    assert db.get(Document, uuid.UUID(a["id"])).embedding_model == "fake-embed"

    # second run: nothing to do
    r = reembed_documents(db, emb, progress=out.append)
    assert r.candidates == 0 and emb.calls == 1 and "ish yo‘q" in out[-1]

    # another configured model: both documents are pending again; --force re-embeds the same model
    class Other(FakeEmbedder):
        model = "other-embed"

    assert len(pending_documents(db, "other-embed")) == 2
    assert reembed_documents(db, Other(), document_ids=[uuid.UUID(b["id"])], progress=out.append).chunks == 3
    db.expire_all()
    assert db.get(Document, uuid.UUID(b["id"])).embedding_model == "other-embed"
    assert len(reembed_documents(db, emb, force=True, progress=out.append).embedded) == 2


def test_reembed_skips_a_document_reparsed_meanwhile(env):
    from app.documents.reembed import reembed_documents

    c = login("d1@uni.uz")
    d = _ready_doc(env, c, embedder=None)

    class Reparsing(FakeEmbedder):
        def embed(self, texts):
            # the worker replaces the chunks while the model computes
            service.process_document(env["db"], uuid.UUID(d["id"]), parse=fake_parse(BLOCKS), embedder=None)
            return super().embed(texts)

    r = reembed_documents(env["db"], Reparsing(), progress=lambda _: None)
    assert r.skipped_changed == [uuid.UUID(d["id"])] and r.embedded == []
    env["db"].expire_all()
    assert env["db"].get(Document, uuid.UUID(d["id"])).embedding_model is None


def test_cli_reembed_documents(env, monkeypatch, capsys):
    from app.cli import main as cli_main

    c = login("d1@uni.uz")
    d = _ready_doc(env, c, embedder=None)
    monkeypatch.setenv("EMBEDDING_MODEL", "")
    from app.core.config import get_settings

    get_settings.cache_clear()
    assert cli_main(["reembed-documents"]) == 2
    assert "EMBEDDING_MODEL bo‘sh" in capsys.readouterr().err

    monkeypatch.setattr(service, "embedder_from_settings", lambda s: FakeEmbedder())
    assert cli_main(["reembed-documents", "--document", "not-a-uuid"]) == 2
    assert cli_main(["reembed-documents", "--dry-run"]) == 0
    assert "[dry-run]" in capsys.readouterr().out
    assert cli_main(["reembed-documents", "--document", d["id"]]) == 0
    out = capsys.readouterr().out
    assert "embedding qilindi: 1 (3 bo‘lak)" in out
    monkeypatch.setattr(service, "embedder_from_settings", lambda s: DownEmbedder())
    assert cli_main(["reembed-documents", "--force"]) == 1


def test_cli_delete_user_removes_uploaded_files(env):
    """delete-user: the rows cascade, and the uploaded file is removed too (it used to stay on disk)."""
    from app.cli import main as cli_main

    r = upload(login("d1@uni.uz"))
    doc = env["db"].get(Document, uuid.UUID(r.json()["id"]))
    path = Path(doc.storage_path)
    assert path.exists()
    env["db"].expire_all()
    assert cli_main(["delete-user", "--email", "d1@uni.uz"]) == 0
    assert not path.exists()


def test_a_waiting_document_says_how_many_are_before_it(env):
    c = login("d1@uni.uz")
    first, second = upload(c).json(), upload(c).json()
    assert first["ahead"] is None and second["ahead"] is None  # no worker is working yet
    queue.claim(env["db"], "w1")
    env["db"].commit()
    assert c.get(f"/api/documents/{second['id']}").json()["ahead"] == 1
    assert {d["id"]: d["ahead"] for d in c.get("/api/documents").json()}[second["id"]] == 1


# --- the shared library (ADR-037) ---------------------------------------------------------------


@pytest.fixture
def library(env):
    """d1 is an admin with one ready book; d2 is an ordinary user."""
    env["a"].role = "admin"
    env["db"].commit()
    admin, user = login("d1@uni.uz"), login("d2@uni.uz")
    book = upload(admin, title="Kitob").json()["id"]
    service.process_document(env["db"], uuid.UUID(book), parse=fake_parse(BLOCKS), embedder=FakeEmbedder())
    return {"admin": admin, "user": user, "book": book, **env}


def share(c, doc_id, value=True):
    return c.patch(f"/api/documents/{doc_id}", json={"shared": value})


def test_a_document_is_private_until_an_admin_shares_it(library):
    admin, user, book = library["admin"], library["user"], library["book"]
    assert user.get("/api/documents").json() == []
    assert user.get(f"/api/documents/{book}").status_code == 404
    r = share(admin, book)
    assert r.status_code == 200 and r.json()["shared"] is True and r.json()["own"] is True
    [seen] = user.get("/api/documents").json()
    assert seen["id"] == book and seen["own"] is False and seen["shared"] is True
    assert user.get(f"/api/documents/{book}/sections").status_code == 200
    chunk = library["db"].execute(text("SELECT id FROM document_chunks ORDER BY id LIMIT 1")).scalar()
    assert user.get(f"/api/documents/{book}/chunks/{chunk}").status_code == 200
    # reading is all a reader may do
    assert user.delete(f"/api/documents/{book}").status_code == 404
    assert user.patch(f"/api/documents/{book}", json={"title": "Boshqa"}).status_code == 404
    assert share(user, book, False).status_code == 404
    # and it can be closed again
    assert share(admin, book, False).json()["shared"] is False
    assert user.get("/api/documents").json() == []
    assert user.get(f"/api/documents/{book}/chunks/{chunk}").status_code == 404


def test_only_an_admin_shares_and_never_a_confidential_document(library):
    admin, user, book = library["admin"], library["user"], library["book"]
    own = upload(user).json()["id"]
    assert share(user, own).status_code == 403
    assert share(admin, own).status_code == 404  # an admin does not open other people's documents
    assert share(admin, upload(admin, confidential=True).json()["id"]).status_code == 409
    share(admin, book)
    closed = admin.patch(f"/api/documents/{book}", json={"confidential": True}).json()
    assert closed["confidential"] is True and closed["shared"] is False
    assert user.get("/api/documents").status_code == 200 and book not in {
        d["id"] for d in user.get("/api/documents").json()
    }


def test_a_confidential_row_is_not_readable_even_when_shared_is_set(library):
    library["db"].execute(text("UPDATE documents SET shared = true, confidential = true"))
    library["db"].commit()
    assert library["user"].get("/api/documents").json() == []


def test_a_shared_file_appears_when_it_is_read_and_own_documents_come_first(library):
    admin, user, book = library["admin"], library["user"], library["book"]
    share(admin, book)
    share(admin, upload(admin, title="O‘qilmagan").json()["id"])
    own = upload(user, title="Meniki").json()["id"]
    share(admin, book)
    assert [d["id"] for d in user.get("/api/documents").json()] == [own, book]


def test_sharing_is_written_to_the_audit_log(library):
    admin, book = library["admin"], library["book"]
    share(admin, book)
    share(admin, book)  # nothing changes: no second entry
    share(admin, book, False)
    log = [(e["action"], e["detail"]) for e in admin.get("/api/admin/audit").json()]
    assert log[:2] == [("document_unshared", {"title": "Kitob"}), ("document_shared", {"title": "Kitob"})]
    assert [a for a, _ in log].count("document_shared") == 1


def test_a_collection_of_papers_is_cited_by_the_author_of_each_article(env, monkeypatch):
    from app.documents.qa import build_messages, source_out
    from app.reports.conversation import _excerpt
    from tests.unit.test_collection import ISSUE, blocks_of

    c = login("d1@uni.uz")
    doc_id = upload(c, title="Konferensiya").json()["id"]
    monkeypatch.setattr(service, "read_issue", lambda data: ISSUE)
    done = service.process_document(env["db"], doc_id, parse=fake_parse(blocks_of(ISSUE), 6), embedder=None)
    assert done["articles"] == 3
    shown = c.get(f"/api/documents/{doc_id}").json()
    assert shown["status"] == "ready" and shown["articles"] == 3
    doc = env["db"].get(Document, uuid.UUID(doc_id))
    # found by what the article says, and by its author
    for question in ("Kooperatsiya daromadga qanday ta’sir qiladi?", "Karimov nima degan?"):
        hits = service.retrieve(env["db"], [doc], question, 3, None)
        assert hits and {h.article["authors"][0] for h in hits} == {"Karimov Anvar Salim o‘g‘li"}
    s = source_out(1, hits[0])
    assert s["document_title"] == "Konferensiya" and s["article"]["title"].startswith("DEHQON")
    prompt = build_messages("?", hits)[1].content
    assert "[1] maqola: Karimov Anvar Salim o‘g‘li. DEHQON" in prompt and "«Konferensiya»" in prompt
    assert _excerpt(1, s).startswith("[1] Karimov Anvar Salim o‘g‘li. DEHQON")
    passage = c.get(f"/api/documents/{doc_id}/chunks/{hits[0].chunk_id}").json()
    assert passage["article"] == s["article"]


def test_a_file_that_is_not_a_collection_or_can_not_be_checked_is_read_as_before(env, monkeypatch):
    from app.connectors.pdf_text import PdfTextError

    def broken(data):
        raise PdfTextError("exit 1")

    c = login("d1@uni.uz")
    for read in (None, broken):
        if read:
            monkeypatch.setattr(service, "read_issue", read)
        doc_id = upload(c).json()["id"]
        done = service.process_document(env["db"], doc_id, parse=fake_parse(BLOCKS), embedder=None)
        shown = c.get(f"/api/documents/{doc_id}").json()
        assert "articles" not in done and shown["articles"] is None and shown["status"] == "ready"
