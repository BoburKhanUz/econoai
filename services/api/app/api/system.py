"""System status: real checks only. Each component reports ok | error | not_running."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import __version__
from app.auth.deps import OptionalUser
from app.core.config import get_settings
from app.db.session import get_session
from app.jobs import queue
from app.llm.runtime import LLMRuntime, get_llm_runtime
from app.search.deps import get_connectors

router = APIRouter(tags=["system"])
SessionDep = Annotated[Session, Depends(get_session)]
RuntimeDep = Annotated[LLMRuntime, Depends(get_llm_runtime)]
ConnectorsDep = Annotated[dict, Depends(get_connectors)]


@router.get("/api/system/status")
def system_status(session: SessionDep, connectors: ConnectorsDep) -> dict[str, Any]:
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
    out["connectors"] = {
        name: ("configured" if c.configured() else "not_configured") for name, c in connectors.items()
    }
    return out


WORKER_CHECK = "worker-check"


@router.post("/api/system/worker-check", status_code=202)
def worker_check(session: SessionDep) -> dict[str, int]:
    """Enqueue a diagnostic 'ping' job; poll GET /api/jobs/{id} to see the worker process it.

    Public (the home page shows it before login), so a check that is still waiting is reused:
    repeated clicks or scripted calls cannot fill the queue in front of real jobs."""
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
def get_job(job_id: int, session: SessionDep) -> dict[str, Any]:
    """Status of a diagnostic job only. Other jobs (document parsing, deep research) belong to a user:
    their state is read through the owner-checked endpoints, never here without login."""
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
async def llm_status(runtime: RuntimeDep, user: OptionalUser) -> dict[str, Any]:
    """Per-adapter state.

    not_configured | disabled | ok | unreachable | unauthorized | model_missing | error

    Public (home page). Without a login only the state is shown: model names and error details
    (an upstream error text can echo part of a key or an internal address) need a signed-in user.
    """
    out = await runtime.status()
    if user is None:
        out["providers"] = [
            {k: p[k] for k in ("name", "locality", "status")} | {"model": None, "detail": None}
            for p in out["providers"]
        ]
    return out
