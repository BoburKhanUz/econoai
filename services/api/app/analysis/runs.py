"""Execute an analysis tool on a stored dataset and persist the exact parameters and result.

Shared by the manual API and the AI assistant: numbers always come from `run_tool`, never from an LLM.
"""

from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis.charts import has_chart
from app.analysis.tools import TOOLS
from app.analysis.types import AnalysisError
from app.datasets.service import load_frame
from app.db.models import AnalysisRun, Dataset

PARAM_ERRORS = {
    "missing": "kiritilmagan",
    "too_short": "juda kam element",
    "too_long": "juda ko‘p element",
    "literal_error": "ruxsat etilmagan qiymat",
    "greater_than_equal": "juda kichik",
    "less_than_equal": "juda katta",
    "extra_forbidden": "noma’lum parametr",
}


class RunError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def param_error_message(e: ValidationError) -> str:
    parts = []
    for err in e.errors()[:5]:
        field = ".".join(str(p) for p in err["loc"]) or "params"
        parts.append(f"«{field}» — {PARAM_ERRORS.get(err['type'], 'noto‘g‘ri qiymat')}")
    return "Parametrlar noto‘g‘ri: " + "; ".join(parts) + "."


def validate_params(tool: str, params: dict[str, Any]) -> dict[str, Any]:
    if tool not in TOOLS:
        raise RunError(422, f"Noma’lum tahlil vositasi: {tool}. Mavjudlari: {', '.join(TOOLS)}.")
    try:
        return TOOLS[tool].params.model_validate(params).model_dump(mode="json")
    except ValidationError as e:
        raise RunError(422, param_error_message(e)) from e


def execute(
    db: Session,
    user_id: int,
    ds: Dataset,
    tool: str,
    params: dict[str, Any],
    *,
    origin: str = "manual",
    question: str | None = None,
) -> AnalysisRun:
    clean = validate_params(tool, params)
    try:
        result = TOOLS[tool].run(load_frame(ds), TOOLS[tool].params.model_validate(clean))
    except AnalysisError as e:
        raise RunError(422, e.message) from e
    run = AnalysisRun(
        user_id=user_id,
        dataset_id=ds.id,
        tool=tool,
        params=clean,
        result=result.model_dump(mode="json"),
        origin=origin,
        question=question,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def get_owned_run(db: Session, user_id: int, run_id: int) -> AnalysisRun:
    run = db.get(AnalysisRun, run_id)
    if run is None or run.user_id != user_id:
        raise RunError(404, "Tahlil natijasi topilmadi.")
    return run


def list_runs(db: Session, user_id: int, dataset_id=None, limit: int = 50) -> list[AnalysisRun]:
    q = select(AnalysisRun).where(AnalysisRun.user_id == user_id)
    if dataset_id is not None:
        q = q.where(AnalysisRun.dataset_id == dataset_id)
    return list(db.scalars(q.order_by(AnalysisRun.created_at.desc(), AnalysisRun.id.desc()).limit(limit)))


def run_out(run: AnalysisRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "dataset_id": str(run.dataset_id),
        "tool": run.tool,
        "params": run.params,
        "result": run.result,
        "error": run.error,
        "origin": run.origin,
        "question": run.question,
        "interpretation": run.interpretation,
        "interpretation_meta": run.interpretation_meta,
        "has_chart": run.result is not None and has_chart(run.tool),
        "created_at": run.created_at.isoformat() if run.created_at else None,
    }
