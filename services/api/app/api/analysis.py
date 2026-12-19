"""Analysis endpoints (login required): run a tool on an own dataset, list/read runs, chart SVG."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.analysis import runs
from app.analysis.charts import NoChart, render_chart
from app.analysis.runs import RunError
from app.analysis.tools import TOOLS
from app.auth.deps import CurrentUser
from app.datasets import service as datasets
from app.datasets.service import DatasetError
from app.db.models import Dataset
from app.db.session import get_session

router = APIRouter(prefix="/api/analysis", tags=["analysis"])
SessionDep = Annotated[Session, Depends(get_session)]
SVG_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "private, max-age=3600",
}


class RunIn(BaseModel):
    dataset_id: uuid.UUID
    tool: str = Field(max_length=32)
    params: dict[str, Any] = Field(default_factory=dict)


def _err(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)


@router.get("/tools")
def list_tools(user: CurrentUser) -> list[dict[str, Any]]:
    return [{"name": t.name, "params_schema": t.params.model_json_schema()} for t in TOOLS.values()]


@router.post("/runs", status_code=201)
def create_run(body: RunIn, user: CurrentUser, db: SessionDep) -> Any:
    try:
        ds = datasets.get_owned(db, user.id, body.dataset_id)
        run = runs.execute(db, user.id, ds, body.tool, body.params)
    except (DatasetError, RunError) as e:
        return _err(e.status, e.detail)
    return runs.run_out(run)


@router.get("/runs")
def list_runs(
    user: CurrentUser,
    db: SessionDep,
    dataset_id: Annotated[uuid.UUID | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[dict[str, Any]]:
    return [runs.run_out(r) for r in runs.list_runs(db, user.id, dataset_id, limit)]


@router.get("/runs/{run_id}")
def get_run(run_id: int, user: CurrentUser, db: SessionDep) -> Any:
    try:
        return runs.run_out(runs.get_owned_run(db, user.id, run_id))
    except RunError as e:
        return _err(e.status, e.detail)


@router.get("/runs/{run_id}/chart.svg")
def run_chart(run_id: int, user: CurrentUser, db: SessionDep) -> Any:
    try:
        run = runs.get_owned_run(db, user.id, run_id)
    except RunError as e:
        return _err(e.status, e.detail)
    if run.result is None:
        return _err(404, "Bu tahlil uchun grafik yo‘q.")
    ds = db.get(Dataset, run.dataset_id)
    try:
        svg = render_chart(run.tool, run.result, run.params, lambda: datasets.load_frame(ds))
    except NoChart:
        return _err(404, "Bu tahlil uchun grafik yo‘q.")
    return Response(svg, media_type="image/svg+xml", headers=SVG_HEADERS)


@router.delete("/runs/{run_id}", status_code=204, response_model=None)
def delete_run(run_id: int, user: CurrentUser, db: SessionDep) -> Any:
    try:
        run = runs.get_owned_run(db, user.id, run_id)
    except RunError as e:
        return _err(e.status, e.detail)
    db.delete(run)
    db.commit()
    return Response(status_code=204)
