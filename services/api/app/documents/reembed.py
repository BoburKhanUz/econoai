"""(Re)compute chunk embeddings of parsed documents for the configured model (`EMBEDDING_MODEL`).

Used by `python -m app.cli reembed-documents`. Documents parsed while embeddings were off, while the
embedding model did not answer, or with another model are searched by full text only; this adds the vectors
without parsing the file again. Idempotent: a document already embedded with the configured model is skipped
unless `force` is set.
"""

import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from app.db.models import Document, DocumentChunk
from app.documents.embeddings import EmbeddingError, chunk_embedding_text, to_pgvector


@dataclass
class ReembedReport:
    model: str
    candidates: int = 0
    embedded: list[uuid.UUID] = field(default_factory=list)
    chunks: int = 0
    skipped_changed: list[uuid.UUID] = field(default_factory=list)  # re-parsed or deleted meanwhile
    error: str | None = None


def pending_documents(
    db: Session, model: str, *, force: bool = False, document_ids: list[uuid.UUID] | None = None
) -> list[Document]:
    stmt = select(Document).where(Document.status == "ready").order_by(Document.created_at, Document.id)
    if not force:
        stmt = stmt.where(or_(Document.embedding_model.is_(None), Document.embedding_model != model))
    if document_ids:
        stmt = stmt.where(Document.id.in_(document_ids))
    return list(db.scalars(stmt))


def reembed_documents(
    db: Session,
    embedder,
    *,
    force: bool = False,
    document_ids: list[uuid.UUID] | None = None,
    dry_run: bool = False,
    progress: Callable[[str], None] = print,
) -> ReembedReport:
    """Embed every pending document, one transaction per document. Stops at the first embedding error
    (the model server is down or the model is missing: the remaining documents would fail the same way);
    documents finished before it keep their vectors."""
    report = ReembedReport(model=embedder.model)
    # Plain values, not ORM objects: the session is rolled back between documents.
    docs = [
        (d.id, d.title, d.embedding_model)
        for d in pending_documents(db, embedder.model, force=force, document_ids=document_ids)
    ]
    report.candidates = len(docs)
    if not docs:
        progress(f"Hamma tayyor hujjatlar «{embedder.model}» bilan embedding qilingan — ish yo‘q.")
        return report
    for n, (doc_id, title, old_model) in enumerate(docs, 1):
        label = f"[{n}/{len(docs)}] {title} ({doc_id})"
        chunks = list(
            db.scalars(
                select(DocumentChunk).where(DocumentChunk.document_id == doc_id).order_by(DocumentChunk.ord)
            )
        )
        if dry_run:
            progress(f"{label}: {len(chunks)} bo‘lak, hozirgi model: {old_model or '—'}")
            continue
        ids = [c.id for c in chunks]
        texts = [chunk_embedding_text(c.heading, c.content) for c in chunks]
        db.rollback()  # no transaction stays open while the model computes (it can take minutes on CPU)
        started = time.monotonic()
        try:
            vectors = embedder.embed(texts)
        except EmbeddingError as e:
            report.error = str(e)
            progress(
                f"{label}: XATO — {e}. To‘xtatildi; qayta ishga tushirilsa, embedding qilinganlari "
                "o‘tkazib yuboriladi (--force siz)."
            )
            return report
        # Lock the document and make sure it was not re-parsed (chunks replaced) or deleted meanwhile.
        locked = db.execute(
            select(Document).where(Document.id == doc_id).with_for_update()
        ).scalar_one_or_none()
        current = (
            sorted(db.scalars(select(DocumentChunk.id).where(DocumentChunk.document_id == doc_id)))
            if locked is not None
            else []
        )
        if locked is None or locked.status != "ready" or current != sorted(ids):
            db.rollback()
            report.skipped_changed.append(doc_id)
            progress(f"{label}: o‘tkazib yuborildi — hujjat shu vaqtda o‘zgardi yoki o‘chirildi.")
            continue
        for cid, vec in zip(ids, vectors, strict=True):
            db.execute(
                text("UPDATE document_chunks SET embedding = CAST(:e AS vector) WHERE id = :id"),
                {"e": to_pgvector(vec), "id": cid},
            )
        locked.embedding_model = embedder.model
        db.commit()
        report.embedded.append(doc_id)
        report.chunks += len(ids)
        progress(f"{label}: {len(ids)} bo‘lak, {time.monotonic() - started:.1f} s — tayyor")
    return report
