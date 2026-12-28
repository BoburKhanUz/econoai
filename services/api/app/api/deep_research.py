"""Deep Research (S5-4, login required, own runs only). The work runs in the worker (job `deep_research`)."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.api.research import reject_sensitive
from app.auth.deps import CurrentUser
from app.connectors.base import HttpConnector
from app.connectors.types import SourceName
from app.db.session import get_session
from app.research.deep import runs
from app.search.deps import get_connectors

router = APIRouter(prefix="/api/research/deep", tags=["research"])
SessionDep = Annotated[Session, Depends(get_session, scope="function")]
ConnectorsDep = Annotated[dict[SourceName, HttpConnector], Depends(get_connectors)]


class DeepIn(BaseModel):
    question: str = Field(min_length=10, max_length=1000, description="research question (Uzbek)")

    @field_validator("question")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 10:
            raise ValueError("Savol kamida 10 belgidan iborat bo‘lsin.")
        return v


def _err(e: runs.RunError) -> JSONResponse:
    return JSONResponse({"detail": e.detail}, status_code=e.status)


@router.post("", status_code=201, response_model=None)
def create(body: DeepIn, user: CurrentUser, db: SessionDep, connectors: ConnectorsDep) -> Any:
    """Queue a run: 201 {id, status}. The question goes to external academic databases, so personal data
    is rejected (422)."""
    reject_sensitive(body.question)
    if not any(c.configured() for c in connectors.values()):
        raise HTTPException(status_code=503, detail="Ilmiy qidiruv manbalari yoqilmagan.")
    try:
        run = runs.create_run(db, user.id, body.question)
    except runs.RunError as e:
        return _err(e)
    return {"id": str(run.id), "status": run.status}


@router.get("")
def list_runs(user: CurrentUser, db: SessionDep) -> list[dict[str, Any]]:
    """Own runs, newest first: id, question, status, created_at."""
    return [runs.summary(r) for r in runs.list_runs(db, user.id)]


@router.get("/{run_id}", response_model=None)
def get_run(run_id: uuid.UUID, user: CurrentUser, db: SessionDep) -> Any:
    """Full run: progress (node, next, sub_questions, counts) and, when done, the result. A queued/running
    run whose job has ended without finishing it is reported as failed (`runs.reconcile_orphans`)."""
    runs.reconcile_orphans(db, user.id)
    try:
        return runs.detail(runs.get_owned(db, user.id, run_id))
    except runs.RunError as e:
        return _err(e)


@router.delete("/{run_id}", status_code=204, response_model=None)
def delete_run(run_id: uuid.UUID, user: CurrentUser, db: SessionDep) -> Any:
    try:
        runs.delete_run(db, user.id, run_id)
    except runs.RunError as e:
        return _err(e)
    return Response(status_code=204)
