"""Job handlers: job type -> function(payload) -> result dict.

'ping' is diagnostic; 'parse_document' (stage 2) parses uploads with Docling in the worker;
'deep_research' (S5-4) runs the deep research graph for one `research_runs` row (ADR-016);
'read_articles' reads the open texts a search has found (ADR-043).

ON_FAILED: job type -> function(payload) called when a job ends 'failed' (handler error with no
attempts left, or a worker that died during the job). It marks the job's own record failed with an
Uzbek message, so the user does not wait for ever on "parsing" / "running". It only touches records
that are still in progress, so a handler's own, more precise error is never overwritten.
"""

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

log = logging.getLogger(__name__)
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


def read_articles(payload: dict[str, Any]) -> dict[str, Any]:
    """Open texts found by a search, read for later questions (ADR-043)."""
    import asyncio

    from app.connectors.types import Work
    from app.core.config import get_settings
    from app.db.session import get_sessionmaker
    from app.documents.embeddings import EmbeddingError
    from app.documents.service import embedder_from_settings
    from app.search.deps import article_memory, new_reader
    from app.search.memory import read_all

    # A new reader for every job: its locks belong to one event loop.
    works = [Work.model_validate(w) for w in payload["works"]]
    done = dict(asyncio.run(read_all(works, new_reader(), get_sessionmaker())))
    memory, embedder = article_memory(), embedder_from_settings(get_settings())
    if memory is not None and embedder is not None:
        try:
            done["embedded"] = memory.embed_missing(embedder)
        except EmbeddingError as e:  # the next job or question tries again
            log.warning("read articles without vectors: %s", e)
    return done


DOCUMENT_STOPPED = (
    "Hujjatni qayta ishlash to‘xtab qoldi (worker qayta ishga tushdi yoki xotira yetmadi). "
    "Hujjatni o‘chirib, qayta yuklang."
)
RESEARCH_STOPPED = "Chuqur tadqiqot to‘xtab qoldi (worker qayta ishga tushdi). Qayta urinib ko‘ring."


def parse_document_failed(payload: dict[str, Any]) -> None:
    import uuid

    from sqlalchemy import func, update

    from app.db.models import Document
    from app.db.session import get_sessionmaker

    with get_sessionmaker()() as db:
        db.execute(
            update(Document)
            .where(
                Document.id == uuid.UUID(payload["document_id"]),
                Document.status.in_(("queued", "parsing")),
            )
            # Keep the reason of the last failed attempt (process_document stores it and re-queues the
            # document); a worker that died mid-parse left none, so the generic "stopped" text is used.
            .values(status="failed", error=func.coalesce(Document.error, DOCUMENT_STOPPED))
        )
        db.commit()


def deep_research_failed(payload: dict[str, Any]) -> None:
    import uuid

    from sqlalchemy import func, update

    from app.db.models import ResearchRun
    from app.db.session import get_sessionmaker

    with get_sessionmaker()() as db:
        db.execute(
            update(ResearchRun)
            .where(
                ResearchRun.id == uuid.UUID(payload["run_id"]),
                ResearchRun.status.in_(("queued", "running")),
            )
            .values(status="failed", error=RESEARCH_STOPPED, updated_at=func.now())
        )
        db.commit()


HANDLERS: dict[str, Handler] = {
    "ping": ping,
    "parse_document": parse_document,
    "deep_research": deep_research,
    "read_articles": read_articles,
}

ON_FAILED: dict[str, Callable[[dict[str, Any]], None]] = {
    "parse_document": parse_document_failed,
    "deep_research": deep_research_failed,
}
