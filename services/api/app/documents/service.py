"""Document lifecycle: upload → parse job (worker) → chunks with embeddings → hybrid retrieval."""

import hashlib
import io
import json
import logging
import re
import uuid
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import ColumnElement, and_, delete, func, or_, select, text
from sqlalchemy.orm import Session

from app.connectors.pdf_text import PdfTextError, read_issue
from app.core.config import Settings, get_settings
from app.db.models import AdminAuditEntry, ChatMessage, Document, DocumentChunk, User
from app.documents.chunker import chunk_blocks, chunk_collection, normalize_for_search
from app.documents.embeddings import EmbeddingError, OllamaEmbedder, chunk_embedding_text, to_pgvector
from app.documents.overview import is_overview_question, overview_chunks
from app.jobs import queue
from app.journals.collection import Article, beginnings
from app.llm.privacy import detect_sensitive_document
from app.storage import get_storage

log = logging.getLogger("econoai.documents")
PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # legacy .doc (and .xls/.ppt) container
UNSUPPORTED = "Faqat PDF va Word (.docx) fayllar qabul qilinadi."
DOCX_MAX_UNPACKED = 20  # × the upload limit: a DOCX that unpacks to more is refused (ZIP bomb guard)
_WORD = re.compile(r"\w{2,}", re.UNICODE)


class DocumentError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def upload_key(doc_id: uuid.UUID, ext: str) -> str:
    """Storage key of an uploaded document (ADR-011 layout: ``<STORAGE_DIR>/uploads/<uuid>.<ext>``)."""
    return f"uploads/{doc_id}.{ext}"


def embedder_from_settings(settings: Settings) -> OllamaEmbedder | None:
    if not settings.embedding_model:
        return None
    return OllamaEmbedder(
        settings.embedding_base_url or settings.llm_ollama_base_url,
        settings.embedding_model,
        batch_size=settings.embedding_batch_size,
        timeout=settings.embedding_timeout_seconds,
        query_timeout=settings.embedding_query_timeout_seconds,
        num_gpu=int(settings.embedding_num_gpu) if settings.embedding_num_gpu else None,
    )


def document_out(d: Document) -> dict[str, Any]:
    return {
        "id": str(d.id),
        "title": d.title,
        "filename": d.filename,
        "size_bytes": d.size_bytes,
        "status": d.status,
        "error": d.error,
        "pages": d.pages,
        "chunks": d.chunks,
        "ocr_pages": d.ocr_pages,
        "articles": d.articles,
        "confidential": d.confidential,
        "confidential_reason": d.confidential_reason,
        "embedding_model": d.embedding_model,
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "parsed_at": d.parsed_at.isoformat() if d.parsed_at else None,
    }


def documents_out(db: Session, docs: list[Document], user_id: int) -> list[dict[str, Any]]:
    """What `user_id` sees. `ahead` is set for a document that waits because the worker is reading another
    file (null: not waiting, or no worker is working). A 553-page book held several small files, and each of
    them said that the reading service might be down (2026-12-29)."""
    waiting = [d.job_id for d in docs if d.status == "queued" and d.job_id is not None]
    ahead = queue.jobs_ahead(db, waiting, get_settings().worker_heartbeat_fresh_seconds)
    return [
        {
            **document_out(d),
            "ahead": ahead.get(d.job_id) if d.job_id else None,
            "shared": d.shared,
            "own": d.user_id == user_id,
        }
        for d in docs
    ]


def detect_kind(data: bytes) -> tuple[str, str]:
    """(extension, mime) from the file content, not its name: PDF, or a DOCX package (ZIP with
    word/document.xml). Anything else, including legacy .doc and other ZIP files (xlsx, pptx), is refused."""
    if data.startswith(b"%PDF-"):
        return "pdf", PDF_MIME
    if data.startswith(_OLE):
        raise DocumentError(
            415, "Eski Word formati (.doc) qabul qilinmaydi. Faylni Word da .docx yoki PDF qilib saqlang."
        )
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                infos = z.infolist()
        except zipfile.BadZipFile as e:
            raise DocumentError(415, "Fayl buzilgan: Word (.docx) sifatida ochilmadi.") from e
        names = {i.filename for i in infos}
        if "word/document.xml" in names and "[Content_Types].xml" in names:
            limit = get_settings().upload_max_mb * 1024 * 1024 * DOCX_MAX_UNPACKED
            if sum(i.file_size for i in infos) > limit:
                raise DocumentError(413, "Word fayli ochilganda juda katta hajmga ega — qabul qilinmaydi.")
            return "docx", DOCX_MIME
    raise DocumentError(415, UNSUPPORTED)


def store_upload(
    db: Session, user_id: int, data: bytes, filename: str, *, title: str = "", confidential: bool = False
) -> Document:
    settings = get_settings()
    if not data:
        raise DocumentError(422, "Fayl bo‘sh.")
    if len(data) > settings.upload_max_mb * 1024 * 1024:
        raise DocumentError(413, f"Fayl juda katta (ko‘pi bilan {settings.upload_max_mb} MB).")
    ext, mime = detect_kind(data)
    filename = (Path(filename).name or f"hujjat.{ext}")[:300]
    doc_id = uuid.uuid4()
    location = get_storage(settings).save(upload_key(doc_id, ext), data)
    doc = Document(
        id=doc_id,
        user_id=user_id,
        title=(title.strip() or Path(filename).stem)[:300],
        filename=filename,
        mime=mime,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        storage_path=location,
        confidential=confidential,
        confidential_reason="user" if confidential else None,
    )
    db.add(doc)
    db.commit()
    doc.job_id = queue.enqueue(db, "parse_document", {"document_id": str(doc_id)}, max_attempts=2)
    db.commit()
    return doc


def get_owned(db: Session, user_id: int, document_id: uuid.UUID) -> Document:
    doc = db.get(Document, document_id)
    if doc is None or doc.user_id != user_id:
        raise DocumentError(404, "Hujjat topilmadi.")
    return doc


def readable_by(user_id: int) -> ColumnElement[bool]:
    """Documents a user may read and ask about: their own, and the books of the shared library (ADR-037). A
    confidential document is never shared, whatever its `shared` column says."""
    in_library = and_(Document.shared.is_(True), Document.confidential.is_(False), Document.status == "ready")
    return or_(Document.user_id == user_id, in_library)


def own_first(user_id: int) -> tuple[Any, ...]:
    return ((Document.user_id == user_id).desc(), Document.created_at.desc())


def get_readable(db: Session, user_id: int, document_id: uuid.UUID) -> Document:
    doc = db.scalar(select(Document).where(Document.id == document_id, readable_by(user_id)))
    if doc is None:
        raise DocumentError(404, "Hujjat topilmadi.")
    return doc


def set_shared(db: Session, admin: User, doc: Document, shared: bool) -> None:
    """Opens a document of the admin to every user, or closes it again (the caller commits)."""
    if shared == doc.shared:
        return
    if shared and doc.confidential:
        raise DocumentError(409, "Maxfiy hujjatni hammaga ochib bo‘lmaydi.")
    doc.shared = shared
    db.add(
        AdminAuditEntry(
            actor_id=admin.id,
            actor_email=admin.email,
            action="document_shared" if shared else "document_unshared",
            target_id=admin.id,
            target_email=admin.email,
            detail={"title": doc.title},
        )
    )


def _forget_in_chat(db: Session, doc: Document) -> None:
    """Chat answers keep excerpts of the documents they cite (ADR-028): deleting a document removes them
    there too, in every user's conversations: the document may have been in the shared library. The answer
    text stays, as after deleting an analysis run."""
    doc_id = str(doc.id)
    rows = db.scalars(
        select(ChatMessage).where(
            ChatMessage.tool == "documents",
            ChatMessage.tool_data.contains({"documents": [{"id": doc_id}]}),
        )
    )
    for m in rows:
        data = dict(m.tool_data or {})
        data["sources"] = [
            {**s, "excerpt": "", "article": None, "deleted": True} if s["document_id"] == doc_id else s
            for s in data["sources"]
        ]
        data["documents"] = [d for d in data["documents"] if d["id"] != doc_id]
        m.tool_data = data


def delete_document(db: Session, doc: Document) -> None:
    get_storage().delete(doc.storage_path)
    _forget_in_chat(db, doc)
    db.delete(doc)
    db.commit()


# --- worker side ------------------------------------------------------------------------------------


def articles_inside(doc: Document, path: Path) -> list[Article]:
    """The articles of a collection of papers; nothing for a book, one article, a scan or a Word file."""
    if doc.mime != PDF_MIME:
        return []
    try:
        return beginnings(read_issue(path.read_bytes()))
    except (PdfTextError, ValueError, OSError) as e:  # the document itself was read: only this is missing
        log.warning("documents.process: %s not checked for articles: %s", doc.id, str(e)[:200])
        return []


def process_document(db: Session, document_id: uuid.UUID, *, parse=None, embedder=None) -> dict[str, Any]:
    """Parse, chunk, flag sensitive content, embed. Idempotent (re-running replaces chunks).

    `parse` and `embedder` are injectable for tests; defaults come from Docling and settings.
    """
    settings = get_settings()
    doc = db.get(Document, document_id)
    if doc is None:
        return {"skipped": "document deleted"}
    doc.status, doc.error = "parsing", None
    db.commit()
    try:
        from app.documents.parser import OcrUnavailable

        if parse is None:
            from app.documents.parser import parse_pdf

            parse = parse_pdf
        try:
            with get_storage(settings).local_path(doc.storage_path) as path:
                parsed = parse(path, ocr=settings.docs_ocr_enabled)
                articles = articles_inside(doc, Path(path))
        except OcrUnavailable as e:
            # A configuration problem of this installation (engine or language file missing): a retry of the
            # same job fails the same way, so the document is marked failed with the reason.
            raise DocumentError(
                422, f"Skanerlangan hujjat: matnni tanib bo‘lmadi — {e} (administrator: ADR-020)."
            ) from e
        ocr_pages = len(getattr(parsed, "ocr_pages", None) or [])
        size = (settings.docs_chunk_chars, settings.docs_chunk_overlap_chars)
        if articles:
            chunks = chunk_collection(parsed.blocks, articles, *size)
        else:
            chunks = chunk_blocks(parsed.blocks, *size)
        if not chunks:
            if ocr_pages:
                reason = (
                    "Hujjatdan matn topilmadi: skanerlangan sahifalar OCR orqali ham o‘qilmadi "
                    "(tasvir sifati past bo‘lishi mumkin)."
                )
            elif not settings.docs_ocr_enabled:
                reason = (
                    "Hujjatdan matn topilmadi (skanerlangan bo‘lishi mumkin; "
                    "OCR o‘chirilgan — DOCS_OCR_ENABLED, ADR-020)."
                )
            else:
                reason = "Hujjatdan matn topilmadi."
            raise DocumentError(422, reason)
        full_text = "\n".join(c.content for c in chunks)
        findings = detect_sensitive_document(full_text)
        if embedder is None:
            embedder = embedder_from_settings(settings)
        vectors: list[list[float]] | None = None
        embedding_error: str | None = None
        if embedder is not None:
            try:
                vectors = embedder.embed([chunk_embedding_text(c.heading, c.content) for c in chunks])
            except EmbeddingError as e:
                # The text is already parsed (Docling can take minutes): keep it searchable by full text
                # instead of failing the document. `python -m app.cli reembed-documents` adds the vectors
                # once the embedding model answers again (the document list shows "faqat matnli qidiruv").
                embedding_error = str(e)[:300]
                log.warning("documents.process: %s stored without embeddings: %s", doc.id, embedding_error)

        db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc.id))
        for i, c in enumerate(chunks):
            db.execute(
                text(
                    "INSERT INTO document_chunks "
                    "(document_id, ord, kind, heading, content, page_from, page_to, fts_text, article, "
                    "embedding) "
                    "VALUES (:d, :o, :k, :h, :c, :pf, :pt, :f, CAST(:a AS jsonb), CAST(:e AS vector))"
                ),
                {
                    "d": doc.id,
                    "o": i,
                    "k": c.kind,
                    "h": c.heading,
                    "c": c.content,
                    "pf": c.page_from,
                    "pt": c.page_to,
                    # with the title and the authors: «what does Karimov write» finds the article
                    "f": normalize_for_search(
                        " ".join([*(c.article.authors if c.article else []), c.heading, c.content])
                    ),
                    "a": json.dumps(
                        {"title": c.article.title, "authors": c.article.authors}, ensure_ascii=False
                    )
                    if c.article
                    else None,
                    "e": to_pgvector(vectors[i]) if vectors else None,
                },
            )
        doc.pages, doc.chunks, doc.ocr_pages = parsed.pages, len(chunks), ocr_pages
        doc.articles = sum(1 for a in articles if a.authors) or None
        doc.embedding_model = embedder.model if vectors is not None else None
        doc.privacy_flags = [f.kind for f in findings]
        if findings and not doc.confidential:
            doc.confidential, doc.confidential_reason = True, "sensitive_data"
            doc.shared = False
        doc.status, doc.parsed_at = "ready", datetime.now(UTC)
        db.commit()
        return {
            "pages": doc.pages,
            "chunks": doc.chunks,
            "ocr_pages": ocr_pages,
            "embedded": vectors is not None,
            **({"articles": doc.articles} if doc.articles else {}),
            **({"embedding_error": embedding_error} if embedding_error else {}),
        }
    except Exception as e:
        db.rollback()
        doc = db.get(Document, document_id)
        if doc is not None:
            if isinstance(e, DocumentError):
                # The file itself is the problem (no text, unreadable): a retry would fail the same way.
                doc.status, doc.error = "failed", e.detail
            else:
                # Possibly transient (a model download refused, out of memory): the job queue retries it.
                # Back to "queued" so the user does not see "failed" while an attempt is still left; the
                # reason is kept, and the job's failed hook (jobs/handlers.py) marks the document failed
                # with this reason once the attempts are used up.
                doc.status, doc.error = "queued", f"{type(e).__name__}: {str(e)[:300]}"
            db.commit()
        raise


# --- retrieval -------------------------------------------------------------------------------------


@dataclass
class Retrieved:
    chunk_id: int
    document_id: uuid.UUID
    document_title: str
    heading: str
    content: str
    page_from: int | None
    page_to: int | None
    kind: str
    score: float
    article: dict[str, Any] | None = None  # title and authors, in a collection of papers


# Words of the question itself («Kitobda ... haqida nima deyilgan?»): as search words they only find noise.
_QUESTION_WORDS = re.compile(
    r"(?:kitob|hujjat|maqola|matn|fayl)(?:im)?(?:lar)?(?:im)?(?:da|dagi|ning|ni|dan|ga)?|haqida|togrisida|boyicha|"
    r"nima(?:lar)?|qanday|qanaqa|qancha|qaysi|deyilgan(?:mi)?|yozilgan(?:mi)?|aytilgan(?:mi)?|keltirilgan(?:mi)?|"
    r"bormi|bolim(?:i)?(?:da|ning)?|va|bilan|uchun|bu|shu|the|what|does|about|say|says|book|document|and|of|in|is|are|how|"
    r"что|как|какие|какой|книге|документе|сказано|написано|говорится|о|об|и|в"
)
# Sections that name works or pages instead of saying something. A question about water found the entries of
# the bibliography with «Water» in the title, and the answer was a list of books (real book, 2026-12-28).
_LISTING_HEADING = re.compile(
    r"^\W*(?:[0-9ivx]+[.)]?\s+)?(?:"
    r"bibliography|references|works cited|literature cited|(?:table of )?contents|mundarija|"
    r"(?:foydalanilgan\s+)?adabiyotlar(?:\s+(?:royxati|royhati))?|содержание|оглавление|"
    r"(?:список\s+)?(?:использованн\w+\s+)?(?:литератур\w+|источников)(?:\s+и\s+источников)?"
    r")\W*$"
)
# A table of contents often carries no such heading on its later pages, but its lines give it away:
# «Kreditlash metodologiyasi ........ 642». It names every topic of a journal issue, so it matched any
# question and pushed out the text of the article itself (found on a real article, 2026-12-30).
_CONTENTS_LINE = re.compile(r"(?:(?:\.\s?){5,}|(?:…\s?){2,})[\s|]*\d{1,4}\b")
_CHARS_PER_LINE = 400  # a title, its authors and the dots; with less than a line in this much it is a text


def is_contents(content: str) -> bool:
    """Whether a chunk is mostly lines of a table of contents."""
    lines = len(_CONTENTS_LINE.findall(content))
    # the padding and rules of a table say nothing about how much text there is
    return bool(lines) and len(re.sub(r"[\s|-]+", " ", content)) <= lines * _CHARS_PER_LINE


_ASKS_LISTING = re.compile(
    r"adabiyot|bibliogr|manbalar royxati|mundarija|\breferences\b|\bcontents\b|литератур|оглавлени|содержани"
)


# Sections worth offering as a question: not a caption, a list or a page of the front matter.
_NOT_A_TOPIC = re.compile(
    r"^\W*(?:figure|table|box|annex|appendix|rasm|jadval|ilova|рис|табл|приложение)\b|"
    r"summary|abstract|introduction|conclusion|acronym|abbreviation|acknowledge|foreword|preface|"
    r"annotatsiya|kirish|xulosa|qisqartma|sozboshi|аннотация|введение|заключение|сокращени"
)
_NUMBERED = re.compile(r"^\s*\d+(?:\.\d+)*\.?\s+")


def topic_sections(db: Session, doc: Document, limit: int = 3) -> list[str]:
    """Headings of the longest sections, to ask about; numbered ones first (they are surely sections)."""
    size = func.sum(func.length(DocumentChunk.content))
    rows = db.scalars(
        select(DocumentChunk.heading)
        .where(DocumentChunk.document_id == doc.id, DocumentChunk.kind == "text")
        .group_by(DocumentChunk.heading)
        .having(func.count() > 1)
        .order_by(size.desc(), DocumentChunk.heading)
    )
    names = [
        h
        for h in rows
        if not _LISTING_HEADING.match(normalize_for_search(h))
        and not _NOT_A_TOPIC.search(normalize_for_search(h))
    ]
    names.sort(key=lambda h: _NUMBERED.match(h) is None)
    topics = [_NUMBERED.sub("", h).strip() for h in names]
    return [t for t in dict.fromkeys(topics) if 8 <= len(t) <= 60][:limit]


def get_chunk(db: Session, doc: Document, chunk_id: int) -> DocumentChunk:
    chunk = db.scalar(
        select(DocumentChunk).where(DocumentChunk.id == chunk_id, DocumentChunk.document_id == doc.id)
    )
    if chunk is None:
        raise DocumentError(404, "Hujjatning bu joyi topilmadi.")
    return chunk


def fts_query(question: str) -> str | None:
    words = list(dict.fromkeys(_WORD.findall(normalize_for_search(question))))[:16]
    words = [w for w in words if not _QUESTION_WORDS.fullmatch(w)] or words
    return " | ".join(f"{w}:*" for w in words) or None


def _search(
    db: Session, documents: list[Document], question: str, embedder: OllamaEmbedder | None, listing: set[int]
) -> list[tuple[int, float]]:
    """Chunk ids with their fused rank, best first."""
    ids = [d.id for d in documents]
    ranked: dict[int, float] = {}
    tsq = fts_query(question)
    if tsq:
        rows = db.execute(
            text(
                "SELECT id FROM document_chunks, to_tsquery('simple', :q) q "
                "WHERE document_id = ANY(:ids) AND tsv @@ q "
                "AND id <> ALL(:skip) ORDER BY ts_rank(tsv, q) DESC LIMIT 30"
            ),
            {"q": tsq, "ids": ids, "skip": list(listing)},
        ).scalars()
        for rank, cid in enumerate(rows):
            ranked[cid] = ranked.get(cid, 0.0) + 1.0 / (60 + rank)
    model_docs = [d.id for d in documents if embedder is not None and d.embedding_model == embedder.model]
    if model_docs and embedder is not None:
        vec = to_pgvector(embedder.embed_query(question))
        rows = db.execute(
            text(
                "SELECT id FROM document_chunks WHERE document_id = ANY(:ids) AND embedding IS NOT NULL "
                "AND id <> ALL(:skip) "
                "ORDER BY embedding <=> CAST(:v AS vector) LIMIT 30"
            ),
            {"v": vec, "ids": model_docs, "skip": list(listing)},
        ).scalars()
        for rank, cid in enumerate(rows):
            ranked[cid] = ranked.get(cid, 0.0) + 1.0 / (60 + rank)
    return sorted(ranked.items(), key=lambda kv: kv[1], reverse=True)


def about(
    db: Session, documents: list[Document], question: str, embedder: OllamaEmbedder | None
) -> dict[uuid.UUID, float]:
    """How close in meaning the nearest part of each document is to the question (cosine, 1 = the same).
    Empty when closeness can not be told: no embedding model, or no document with its vectors."""
    ids = [d.id for d in documents if embedder is not None and d.embedding_model == embedder.model]
    if not ids or embedder is None:
        return {}
    rows = db.execute(
        text(
            "SELECT document_id, 1 - min(embedding <=> CAST(:v AS vector)) FROM document_chunks "
            "WHERE document_id = ANY(:ids) AND embedding IS NOT NULL GROUP BY document_id"
        ),
        {"v": to_pgvector(embedder.embed_query(question)), "ids": ids},
    )
    return {doc_id: float(near) for doc_id, near in rows}


def retrieve(
    db: Session,
    documents: list[Document],
    question: str,
    k: int,
    embedder: OllamaEmbedder | None,
) -> list[Retrieved]:
    """Hybrid retrieval: full-text (prefix match for Uzbek suffixes) + vector cosine, rank-fused.
    A question about the document as a whole is answered from its summary instead (`overview`)."""
    ids = [d.id for d in documents]
    if not ids:
        return []
    listing = set()
    if not _ASKS_LISTING.search(normalize_for_search(question)):
        headings = db.execute(
            select(DocumentChunk.id, DocumentChunk.heading).where(DocumentChunk.document_id.in_(ids))
        )
        listing = {cid for cid, h in headings if _LISTING_HEADING.match(normalize_for_search(h))}
        dotted = db.execute(
            select(DocumentChunk.id, DocumentChunk.content).where(
                DocumentChunk.document_id.in_(ids),
                or_(
                    DocumentChunk.content.contains("...."),
                    DocumentChunk.content.contains(". . . ."),
                    DocumentChunk.content.contains("……"),
                ),
            )
        )
        listing |= {cid for cid, content in dotted if is_contents(content)}
    if is_overview_question(question):
        top = [(cid, 0.0) for cid in overview_chunks(db, ids, question, k, listing)]
    else:
        top = _search(db, documents, question, embedder, listing)[:k]
    if not top:
        return []
    titles = {d.id: d.title for d in documents}
    chunks = {
        c.id: c for c in db.scalars(select(DocumentChunk).where(DocumentChunk.id.in_([c for c, _ in top])))
    }
    return [
        Retrieved(
            chunk_id=cid,
            document_id=chunks[cid].document_id,
            document_title=titles[chunks[cid].document_id],
            heading=chunks[cid].heading,
            content=chunks[cid].content,
            page_from=chunks[cid].page_from,
            page_to=chunks[cid].page_to,
            kind=chunks[cid].kind,
            score=round(score, 5),
            article=chunks[cid].article,
        )
        for cid, score in top
    ]
