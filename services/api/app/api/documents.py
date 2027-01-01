"""Document endpoints (login required). Upload body is the raw PDF or DOCX (no multipart dependency)."""

import uuid
from typing import Annotated, Any
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import CurrentUser
from app.chat.sse import SSE_HEADERS
from app.core.config import get_settings
from app.db.models import Document
from app.db.session import get_session
from app.documents import service
from app.documents.embeddings import OllamaEmbedder
from app.documents.qa import page_label, prepare_ask, stream_ask
from app.documents.service import DocumentError
from app.llm.runtime import LLMRuntime, get_llm_runtime

router = APIRouter(prefix="/api/documents", tags=["documents"])
SessionDep = Annotated[Session, Depends(get_session, scope="function")]
RuntimeDep = Annotated[LLMRuntime, Depends(get_llm_runtime)]


def get_embedder() -> OllamaEmbedder | None:
    return service.embedder_from_settings(get_settings())


EmbedderDep = Annotated[OllamaEmbedder | None, Depends(get_embedder)]


LIST_LIMIT = 300


class DocumentPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    confidential: bool | None = None
    shared: bool | None = None  # admins only: open the document to every user (ADR-037)


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=4000)
    document_ids: list[uuid.UUID] | None = Field(default=None, max_length=50)


def _err(e: DocumentError) -> JSONResponse:
    return JSONResponse({"detail": e.detail}, status_code=e.status)


@router.post("", status_code=201)
async def upload(
    request: Request,
    user: CurrentUser,
    db: SessionDep,
    filename: Annotated[str, Query(max_length=300)] = "hujjat.pdf",
    title: Annotated[str, Query(max_length=300)] = "",
    confidential: bool = False,
) -> Any:
    limit = get_settings().upload_max_mb * 1024 * 1024
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        return _err(DocumentError(413, f"Fayl juda katta (ko‘pi bilan {get_settings().upload_max_mb} MB)."))
    data = bytearray()
    async for part in request.stream():
        data.extend(part)
        if len(data) > limit:
            return _err(
                DocumentError(413, f"Fayl juda katta (ko‘pi bilan {get_settings().upload_max_mb} MB).")
            )
    try:
        # Content check (DOCX zip listing), SHA-256, file write and DB commits are blocking: off the event
        # loop, so SSE streams and health checks are not frozen while a large file is stored (F-04).
        # The session is used by one thread at a time: this request awaits the call.
        doc = await run_in_threadpool(
            service.store_upload,
            db,
            user.id,
            bytes(data),
            unquote(filename),
            title=unquote(title),
            confidential=confidential,
        )
    except DocumentError as e:
        return _err(e)
    return service.documents_out(db, [doc], user.id)[0]


@router.get("")
def list_documents(user: CurrentUser, db: SessionDep) -> list[dict[str, Any]]:
    """The user's documents and, after them, the books of the shared library."""
    rows = db.scalars(
        select(Document)
        .where(service.readable_by(user.id))
        .order_by(*service.own_first(user.id))
        .limit(LIST_LIMIT)
    )
    return service.documents_out(db, list(rows), user.id)


@router.get("/{document_id}")
def get_document(document_id: uuid.UUID, user: CurrentUser, db: SessionDep) -> Any:
    try:
        return service.documents_out(db, [service.get_readable(db, user.id, document_id)], user.id)[0]
    except DocumentError as e:
        return _err(e)


@router.get("/{document_id}/sections")
def get_sections(document_id: uuid.UUID, user: CurrentUser, db: SessionDep) -> Any:
    """Headings of the main sections: the page offers questions about them."""
    try:
        return service.topic_sections(db, service.get_readable(db, user.id, document_id))
    except DocumentError as e:
        return _err(e)


@router.get("/{document_id}/chunks/{chunk_id}")
def get_chunk(document_id: uuid.UUID, chunk_id: int, user: CurrentUser, db: SessionDep) -> Any:
    """The whole passage a source of an answer comes from (an answer carries only its first lines)."""
    try:
        doc = service.get_readable(db, user.id, document_id)
        chunk = service.get_chunk(db, doc, chunk_id)
    except DocumentError as e:
        return _err(e)
    return {
        "document_title": doc.title,
        "article": chunk.article,
        "heading": chunk.heading,
        "page_label": page_label(chunk),
        "kind": chunk.kind,
        "content": chunk.content,
    }


@router.patch("/{document_id}")
def patch_document(document_id: uuid.UUID, body: DocumentPatch, user: CurrentUser, db: SessionDep) -> Any:
    try:
        doc = service.get_owned(db, user.id, document_id)
    except DocumentError as e:
        return _err(e)
    if body.title is not None:
        doc.title = body.title.strip()
    if body.confidential is not None:
        if body.confidential is False and doc.confidential:
            return _err(
                DocumentError(409, "Maxfiy belgisi olib tashlanmaydi: hujjat faqat lokal modelda qoladi.")
            )
        if body.confidential and not doc.confidential:
            doc.confidential, doc.confidential_reason = True, "user"
            service.set_shared(db, user, doc, False)
    if body.shared is not None:
        if body.shared and user.role != "admin":
            return _err(DocumentError(403, "Hujjatni hammaga faqat administrator ochadi."))
        try:
            service.set_shared(db, user, doc, body.shared)
        except DocumentError as e:
            return _err(e)
    db.commit()
    return service.documents_out(db, [doc], user.id)[0]


@router.delete("/{document_id}", status_code=204, response_model=None)
def delete_document(document_id: uuid.UUID, user: CurrentUser, db: SessionDep) -> Any:
    try:
        service.delete_document(db, service.get_owned(db, user.id, document_id))
    except DocumentError as e:
        return _err(e)
    return None


@router.post("/ask", response_model=None)
def ask(body: AskIn, user: CurrentUser, db: SessionDep, runtime: RuntimeDep, embedder: EmbedderDep) -> Any:
    """Answer from the user's ready documents and the shared library, with [n] citations (SSE). Answers are
    not stored (MVP)."""
    try:
        prepared = prepare_ask(
            db, runtime, user.id, body.question, body.document_ids, get_settings().docs_retrieval_k, embedder
        )
    except DocumentError as e:
        return _err(e)
    return StreamingResponse(
        stream_ask(prepared, runtime), media_type="text/event-stream", headers=SSE_HEADERS
    )
