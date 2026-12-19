"""Job handlers: job type -> function(payload) -> result dict.

'ping' is diagnostic; 'parse_document' (stage 2) parses uploads with Docling in the worker;
'deep_research' (S5-4) runs the deep research graph for one `research_runs` row (ADR-016).
"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

Handler = Callable[[dict[str, Any]], dict[str, Any] | None]


def ping(payload: dict[str, Any]) -> dict[str, Any]:
    if payload.get("fail"):
        raise RuntimeError("ping asked to fail")  # used by tests to exercise retries
    return {"pong": True, "echo": payload.get("echo"), "handled_at": datetime.now(UTC).isoformat()}


def parse_document(payload: dict[str, Any]) -> dict[str, Any]:
    import uuid

    from app.db.session import get_sessionmaker
    from app.documents.service import process_document

    with get_sessionmaker()() as db:
        return process_document(db, uuid.UUID(payload["document_id"]))


def deep_research(payload: dict[str, Any]) -> dict[str, Any]:
    from app.research.deep.runs import run_job

    return run_job(payload)


HANDLERS: dict[str, Handler] = {
    "ping": ping,
    "parse_document": parse_document,
    "deep_research": deep_research,
}
