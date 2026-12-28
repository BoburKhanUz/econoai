"""Reference library endpoints (login required): save works, list them in a citation style, delete."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.deps import CurrentUser
from app.chat.sse import SSE_HEADERS
from app.connectors.crossref import CrossrefConnector
from app.connectors.types import Work
from app.core.config import get_settings
from app.db.session import get_session
from app.llm.runtime import LLMRuntime, get_llm_runtime
from app.references import review as review_mod
from app.references import service
from app.references.deps import get_crossref
from app.references.service import LibraryError
from app.references.styles import Style

router = APIRouter(prefix="/api/library", tags=["library"])
SessionDep = Annotated[Session, Depends(get_session, scope="function")]
CrossrefDep = Annotated[CrossrefConnector, Depends(get_crossref)]
RuntimeDep = Annotated[LLMRuntime, Depends(get_llm_runtime)]


class SaveWorkIn(BaseModel):
    work: Work


class SaveDoiIn(BaseModel):
    doi: str = Field(min_length=4, max_length=300)


class ReviewIn(BaseModel):
    work_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    topic: str = Field(default="", max_length=500)


def _err(e: LibraryError) -> JSONResponse:
    return JSONResponse({"detail": e.detail}, status_code=e.status)


def _saved(row, created: bool, style: Style) -> JSONResponse:
    return JSONResponse(
        {**service.saved_out(row, style), "created": created}, status_code=201 if created else 200
    )


@router.get("")
def list_library(
    user: CurrentUser, db: SessionDep, style: Annotated[Style, Query()] = "apa"
) -> dict[str, Any]:
    return {"style": style, "items": [service.saved_out(r, style) for r in service.list_saved(db, user.id)]}


@router.post("", status_code=201)
async def save_work(
    body: SaveWorkIn,
    user: CurrentUser,
    db: SessionDep,
    crossref: CrossrefDep,
    style: Annotated[Style, Query()] = "apa",
) -> Any:
    try:
        row, created = await service.save_work(
            db, user.id, body.work, crossref, get_settings().search_cache_ttl_hours
        )
    except LibraryError as e:
        return _err(e)
    return _saved(row, created, style)


@router.post("/doi", status_code=201)
async def save_doi(
    body: SaveDoiIn,
    user: CurrentUser,
    db: SessionDep,
    crossref: CrossrefDep,
    style: Annotated[Style, Query()] = "apa",
) -> Any:
    try:
        row, created = await service.save_doi(
            db, user.id, body.doi, crossref, get_settings().search_cache_ttl_hours
        )
    except LibraryError as e:
        return _err(e)
    return _saved(row, created, style)


@router.post("/review", response_model=None)
def literature_review(body: ReviewIn, user: CurrentUser, db: SessionDep, runtime: RuntimeDep) -> Any:
    """AI literature review from saved works (SSE): meta, start, delta, done {check} / error."""
    try:
        prepared = review_mod.prepare(db, user.id, body.work_ids, body.topic)
    except review_mod.ReviewError as e:
        return JSONResponse({"detail": e.detail}, status_code=e.status)
    return StreamingResponse(
        review_mod.stream_review(prepared, runtime), media_type="text/event-stream", headers=SSE_HEADERS
    )


@router.delete("/{item_id}", status_code=204, response_model=None)
def delete_item(item_id: uuid.UUID, user: CurrentUser, db: SessionDep) -> Any:
    try:
        row = service.get_owned(db, user.id, item_id)
    except LibraryError as e:
        return _err(e)
    db.delete(row)
    db.commit()
    return None
