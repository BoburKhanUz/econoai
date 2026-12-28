"""System status: real checks only. Each component reports ok | error | not_running."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import __version__
from app.auth.deps import AdminUser, CurrentUser, OptionalUser
from app.core.config import get_settings
from app.db.session import get_session
from app.jobs import queue
from app.llm.runtime import LLMRuntime, get_llm_runtime
from app.search.deps import get_connectors

router = APIRouter(tags=["system"])
SessionDep = Annotated[Session, Depends(get_session, scope="function")]
RuntimeDep = Annotated[LLMRuntime, Depends(get_llm_runtime)]
ConnectorsDep = Annotated[dict, Depends(get_connectors)]


@router.get("/api/system/status")
def system_status(session: SessionDep, connectors: ConnectorsDep, user: OptionalUser) -> dict[str, Any]:
    """Public: the home page status panel and scripts/smoke_test.py read it before any login.

    Without a login only the component states are shown; which connectors have a key (Scopus) is for
    signed-in users only."""
    settings = get_settings()
    out: dict[str, Any] = {"version": __version__, "env": settings.app_env}
    try:
        session.execute(text("SELECT 1"))
        out["database"] = {"status": "ok"}
        ext = session.execute(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")).scalar()
        out["pgvector"] = (
            {"status": "ok", "version": ext}
            if ext
            else {"status": "error", "detail": "extension not installed"}
        )
        age = session.execute(
            text("SELECT EXTRACT(EPOCH FROM now() - max(last_seen)) FROM worker_heartbeats")
        ).scalar()
        if age is None:
            out["worker"] = {"status": "not_running", "detail": "no heartbeat yet"}
        elif age <= settings.worker_heartbeat_fresh_seconds:
            out["worker"] = {"status": "ok", "last_seen_seconds_ago": round(float(age), 1)}
        else:
            out["worker"] = {"status": "not_running", "last_seen_seconds_ago": round(float(age), 1)}
    except SQLAlchemyError as e:
        session.rollback()
        out["database"] = {"status": "error", "detail": type(e).__name__}
    if user is not None:
        out["connectors"] = {
            name: ("configured" if c.configured() else "not_configured") for name, c in connectors.items()
        }
    return out


WORKER_CHECK = "worker-check"


@router.post("/api/system/worker-check", status_code=202)
def worker_check(session: SessionDep, user: AdminUser) -> dict[str, int]:
    """Enqueue a diagnostic 'ping' job; poll GET /api/jobs/{id} to see the worker process it.

    Administrators only: a diagnostic, shown on the admin's home page (anonymous callers through the
    public web proxy could add jobs before QA-1; ordinary users have no use for it).
    A check that is still waiting is reused (shared by all users), so repeated clicks or scripted
    calls cannot fill the queue in front of real jobs."""
    pending = session.execute(
        text(
            "SELECT id FROM jobs WHERE type = 'ping' AND status IN ('queued', 'running') "
            "AND payload->>'echo' = :echo ORDER BY id LIMIT 1"
        ),
        {"echo": WORKER_CHECK},
    ).scalar()
    if pending is not None:
        return {"job_id": pending}
    return {"job_id": queue.enqueue(session, "ping", {"echo": WORKER_CHECK}, max_attempts=1)}


@router.get("/api/jobs/{job_id}")
def get_job(job_id: int, session: SessionDep, user: AdminUser) -> dict[str, Any]:
    """Status of a diagnostic 'ping' job only; administrators only, like the worker check.

    The jobs table has no owner column and a waiting worker-check is shared by all admins, so any
    admin may read any ping job (its result is only `{"pong": true}`). Other jobs (document
    parsing, deep research) belong to a user: their state is read through the owner-checked endpoints
    (documents, research/deep), never here."""
    row = (
        session.execute(
            text(
                "SELECT id, type, status, attempts, result, error, created_at, updated_at "
                "FROM jobs WHERE id = :id AND type = 'ping'"
            ),
            {"id": job_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Vazifa topilmadi")
    return dict(row)


@router.get("/api/system/llm")
async def llm_status(runtime: RuntimeDep, user: CurrentUser) -> dict[str, Any]:
    """Per-adapter state.

    not_configured | disabled | ok | unreachable | unauthorized | model_missing | error

    Signed-in users only (QA-1). The chat page reads the states to say when no model is available;
    model names and error details (an upstream error text can echo part of a key or an internal
    address) are for administrators only, whose home page shows the full panel.
    """
    status = await runtime.status()
    if user.role != "admin":
        status["providers"] = [{**p, "model": None, "detail": None} for p in status["providers"]]
    return status
