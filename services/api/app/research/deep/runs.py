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
from app.connectors.registry import EXTRA_SOURCES, LOCAL_SOURCES, build_connectors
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
RESULTS_PER_SOURCE = 12  # most of what a database returns is dropped as beside the subject (ADR-040)
CORE_RESULTS = 20  # for the subject itself, whose works are what the report rests on
LIST_LIMIT = 100
INTERNAL_ERROR = "Chuqur tadqiqotda ichki xatolik yuz berdi. Qayta urinib ko‘ring."
ORPHANED_ERROR = (
    "Chuqur tadqiqot yakunlanmadi: fon jarayoni uni bajarmay to‘xtadi. Savolni qayta yuborib ko‘ring."
)


class RunError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


class RunDeleted(Exception):
    """The run was deleted while the worker was executing it."""


# ---------------------------------------------------------------- API operations


def reconcile_orphans(db: Session, user_id: int) -> int:
    """Mark the user's queued/running runs whose job is no longer queued or running as failed.

    A run normally reaches done/failed inside its job. If the job ended without that (the handler raised
    before the run was touched, the job row was removed, attempts were exhausted), the run would stay
    "queued"/"running" forever: the page would poll it endlessly and it would count against
    MAX_ACTIVE_PER_USER. A crashed worker is not such a case: its job is re-queued as stale and re-runs."""
    res = db.execute(
        text(
            "UPDATE research_runs AS r SET status = 'failed', error = :msg, updated_at = now() "
            "WHERE r.user_id = :u AND r.status IN ('queued', 'running') AND NOT EXISTS ("
            "  SELECT 1 FROM jobs AS j WHERE j.type = :t AND j.payload->>'run_id' = r.id::text "
            "  AND j.status IN ('queued', 'running'))"
        ),
        {"msg": ORPHANED_ERROR, "u": user_id, "t": JOB_TYPE},
    )
    db.commit()
    if res.rowcount:
        log.warning("deep_research: %s orphaned run(s) of user %s marked failed", res.rowcount, user_id)
    return res.rowcount or 0


def create_run(db: Session, user_id: int, question: str) -> ResearchRun:
    reconcile_orphans(db, user_id)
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
    reconcile_orphans(db, user_id)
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
    limit: int = RESULTS_PER_SOURCE,
) -> Callable[..., Awaitable[list[Work]]]:
    """All enabled connectors through the Postgres cache (`run_search`); works keep their own provenance."""

    async def search(search_text: str, terms_uz: list[str] | None = None) -> list[Work]:
        result = await run_search(
            SearchQuery(text=search_text, limit=limit, terms_uz=terms_uz or []),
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
    """Keep the job's lock fresh so a long run on a slow local model is not re-queued as stale.

    Called after every LLM call and search, it also stops a run the user deleted (RunDeleted) right away
    instead of after the current node, which on a CPU model can mean several more minutes of LLM calls."""
    with session_factory() as db:
        if db.scalar(select(ResearchRun.id).where(ResearchRun.id == run_id)) is None:
            raise RunDeleted(str(run_id))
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
    from app.research.deep.evidence import regional_figures
    from app.research.deep.graph import DeepResearchError, Deps, Limits, run_deep_research

    settings = get_settings()
    factory = session_factory or get_sessionmaker()
    run_id = uuid.UUID(payload["run_id"])
    with factory() as db:
        run = db.get(ResearchRun, run_id)
        if run is None:
            return {"run_id": str(run_id), "status": "deleted"}
        question = run.question
    try:
        # Inside the try: a configuration error here must fail the run, not leave it "queued" forever.
        available = connectors if connectors is not None else build_connectors(settings)
        international = {k: v for k, v in available.items() if k not in (*EXTRA_SOURCES, *LOCAL_SOURCES)}
        known = {k: v for k, v in available.items() if k not in EXTRA_SOURCES}
        deps = Deps(
            runtime=runtime or build_runtime(settings),
            search=connector_search(international, factory, settings),
            core=connector_search(known, factory, settings, CORE_RESULTS),
            figures=regional_figures,
            limits=limits or Limits(),
            tick=lambda: _heartbeat(factory, run_id),
        )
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
