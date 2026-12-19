"""Deep research runs: storage in `research_runs`, the API operations and the worker job `deep_research`.

The graph (LangGraph) is imported only inside the job, so the API and reports do not load it."""

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.connectors.base import HttpConnector
from app.connectors.registry import build_connectors
from app.connectors.service import run_search
from app.connectors.types import SearchQuery, SourceName, Work
from app.core.config import Settings, get_settings
from app.db.models import ResearchRun
from app.jobs import queue
from app.llm.runtime import LLMRuntime, build_runtime

if TYPE_CHECKING:
    from app.research.deep.graph import Limits

log = logging.getLogger(__name__)
JOB_TYPE = "deep_research"
MAX_ACTIVE_PER_USER = 2
RESULTS_PER_SOURCE = 8
LIST_LIMIT = 100
INTERNAL_ERROR = "Chuqur tadqiqotda ichki xatolik yuz berdi. Qayta urinib ko‘ring."


class RunError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


class RunDeleted(Exception):
    """The run was deleted while the worker was executing it."""


# ---------------------------------------------------------------- API operations


def create_run(db: Session, user_id: int, question: str) -> ResearchRun:
    active = db.scalar(
        select(func.count())
        .select_from(ResearchRun)
        .where(ResearchRun.user_id == user_id, ResearchRun.status.in_(("queued", "running")))
    )
    if (active or 0) >= MAX_ACTIVE_PER_USER:
        raise RunError(
            429,
            f"Bir vaqtda eng ko‘pi {MAX_ACTIVE_PER_USER} ta chuqur tadqiqot bajariladi. "
            "Avvalgilari tugashini kuting.",
        )
    run = ResearchRun(user_id=user_id, question=question, progress={"node": None, "next": "plan"})
    db.add(run)
    db.flush()
    queue.enqueue(db, JOB_TYPE, {"run_id": str(run.id)}, max_attempts=1)  # commits the run too
    db.refresh(run)
    return run


def list_runs(db: Session, user_id: int) -> list[ResearchRun]:
    return list(
        db.scalars(
            select(ResearchRun)
            .where(ResearchRun.user_id == user_id)
            .order_by(ResearchRun.created_at.desc())
            .limit(LIST_LIMIT)
        )
    )


def get_owned(db: Session, user_id: int, run_id: uuid.UUID) -> ResearchRun:
    run = db.get(ResearchRun, run_id)
    if run is None or run.user_id != user_id:
        raise RunError(404, "Chuqur tadqiqot topilmadi.")
    return run


def delete_run(db: Session, user_id: int, run_id: uuid.UUID) -> None:
    db.delete(get_owned(db, user_id, run_id))
    db.commit()


def summary(run: ResearchRun) -> dict[str, Any]:
    return {
        "id": str(run.id),
        "question": run.question,
        "status": run.status,
        "created_at": run.created_at.isoformat(),
    }


def detail(run: ResearchRun) -> dict[str, Any]:
    return {
        **summary(run),
        "progress": run.progress,
        "result": run.result,
        "error": run.error,
        "updated_at": run.updated_at.isoformat(),
    }


# ---------------------------------------------------------------- worker job


def connector_search(
    connectors: dict[SourceName, HttpConnector],
    session_factory: Callable[[], Session] | None,
    settings: Settings,
) -> Callable[[str], Awaitable[list[Work]]]:
    """All enabled connectors through the Postgres cache (`run_search`); works keep their own provenance."""

    async def search(search_text: str) -> list[Work]:
        result = await run_search(
            SearchQuery(text=search_text, limit=RESULTS_PER_SOURCE),
            connectors,
            session_factory=session_factory,
            ttl_hours=settings.search_cache_ttl_hours,
            overall_timeout=settings.search_timeout_seconds + 5,
        )
        for s in result.sources:
            if s.status != "ok":
                log.info("deep_research: %s %s (%s)", s.source, s.status, s.detail)
        return [m.work for m in result.works]

    return search


def _set(session_factory: Callable[[], Session], run_id: uuid.UUID, **values: Any) -> None:
    with session_factory() as db:
        res = db.execute(
            update(ResearchRun).where(ResearchRun.id == run_id).values(**values, updated_at=func.now())
        )
        db.commit()
        if not res.rowcount:
            raise RunDeleted(str(run_id))


def _heartbeat(session_factory: Callable[[], Session], run_id: uuid.UUID) -> None:
    """Keep the job's lock fresh so a long run on a slow local model is not re-queued as stale."""
    with session_factory() as db:
        db.execute(
            text(
                "UPDATE jobs SET locked_at = now() WHERE status = 'running' AND type = :t "
                "AND payload->>'run_id' = :id"
            ),
            {"t": JOB_TYPE, "id": str(run_id)},
        )
        db.commit()


def run_job(
    payload: dict[str, Any],
    *,
    runtime: LLMRuntime | None = None,
    connectors: dict[SourceName, HttpConnector] | None = None,
    session_factory: Callable[[], Session] | None = None,
    limits: "Limits | None" = None,
) -> dict[str, Any]:
    """Execute one run. A failure is recorded on the run (Uzbek message), not re-raised: the job is done."""
    from app.db.session import get_sessionmaker
    from app.research.deep.graph import DeepResearchError, Deps, Limits, run_deep_research

    settings = get_settings()
    factory = session_factory or get_sessionmaker()
    run_id = uuid.UUID(payload["run_id"])
    with factory() as db:
        run = db.get(ResearchRun, run_id)
        if run is None:
            return {"run_id": str(run_id), "status": "deleted"}
        question = run.question
    deps = Deps(
        runtime=runtime or build_runtime(settings),
        search=connector_search(
            connectors if connectors is not None else build_connectors(settings), factory, settings
        ),
        limits=limits or Limits(),
        tick=lambda: _heartbeat(factory, run_id),
    )
    try:
        _set(
            factory,
            run_id,
            status="running",
            error=None,
            result=None,
            progress={"node": None, "next": "plan"},
        )
        result = asyncio.run(run_deep_research(question, deps, lambda p: _set(factory, run_id, progress=p)))
        _set(factory, run_id, status="done", result=result)
    except RunDeleted:
        log.info("deep_research: run %s deleted while running", run_id)
        return {"run_id": str(run_id), "status": "deleted"}
    except DeepResearchError as e:
        log.info("deep_research: run %s failed: %s", run_id, e.code)
        return _fail(factory, run_id, e.message, e.code)
    except Exception:
        log.exception("deep_research: run %s crashed", run_id)
        return _fail(factory, run_id, INTERNAL_ERROR, "internal")
    return {"run_id": str(run_id), "status": "done", "ok": result["check"]["ok"]}


def _fail(factory: Callable[[], Session], run_id: uuid.UUID, message: str, code: str) -> dict[str, Any]:
    try:
        _set(factory, run_id, status="failed", error=message)
    except RunDeleted:
        return {"run_id": str(run_id), "status": "deleted"}
    return {"run_id": str(run_id), "status": "failed", "code": code}
