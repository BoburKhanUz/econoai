"""Research assistants (stage 5, login required): topics (A1), methodology and hypotheses (A5/A6),
recommendations (B10).

Streams are SSE."""

import asyncio
import logging
from collections.abc import Awaitable
from typing import Annotated, Any, Protocol, TypeVar

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from sqlalchemy.orm import Session

from app.auth.deps import CurrentUser
from app.chat.sse import SSE_HEADERS
from app.connectors.base import HttpConnector
from app.connectors.types import SourceName
from app.core.config import get_settings
from app.datasets.service import DatasetError
from app.db.session import get_session, get_sessionmaker
from app.llm.privacy import detect_sensitive
from app.llm.runtime import LLMRuntime, get_llm_runtime
from app.research import methodology, recommendations, topics
from app.research.methods_kb import METHODS
from app.search.deps import get_connectors

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/research", tags=["research"])
T = TypeVar("T")
DISCONNECT_POLL_SECONDS = 1.0
ConnectorsDep = Annotated[dict[SourceName, HttpConnector], Depends(get_connectors)]
RuntimeDep = Annotated[LLMRuntime, Depends(get_llm_runtime)]
SessionDep = Annotated[Session, Depends(get_session, scope="function")]


def _err(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)


class _Disconnectable(Protocol):
    async def is_disconnected(self) -> bool: ...


class ClientGone(Exception):
    """The client closed the connection; the work for it was cancelled."""


async def cancel_on_disconnect(
    request: _Disconnectable, work: Awaitable[T], poll: float = DISCONNECT_POLL_SECONDS
) -> T:
    """Await `work`, cancelling it as soon as the client disconnects (raises ClientGone).

    A non-streaming LLM call is not cancelled by the server when the client goes away (e.g. the web proxy
    gave up after its timeout), so the local model would keep generating for nobody and the next request
    would queue behind it (Ollama serves one request at a time). Cancelling the task closes the HTTP stream
    to the provider, which stops the generation."""
    task = asyncio.ensure_future(work)
    try:
        while True:
            done, _ = await asyncio.wait({task}, timeout=poll)
            if done:
                return task.result()
            if await request.is_disconnected():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                raise ClientGone()
    finally:
        if not task.done():
            task.cancel()


def reject_sensitive(*texts: str | None) -> None:
    """Text that leaves the server (OpenAlex, external LLM) must carry no personal data."""
    findings = [f for t in texts if t for f in detect_sensitive(t)]
    if findings:
        labels = ", ".join(dict.fromkeys(f.label_uz for f in findings))
        raise HTTPException(
            status_code=422,
            detail=f"So‘rov tashqi ilmiy bazaga yuboriladi, unda maxfiy ma’lumot bor: {labels}. "
            "Uni olib tashlang.",
        )


@router.post("/topics", response_model=None)
def research_topics(
    body: topics.TopicsIn, user: CurrentUser, connectors: ConnectorsDep, runtime: RuntimeDep
) -> Any:
    """Topic proposals from OpenAlex trends and most cited works (SSE):
    stage, query, meta {trend, sources}, start, delta, done {check, llm} / error."""
    reject_sensitive(body.area, body.search_text)
    openalex = connectors.get("openalex")
    if openalex is None or not openalex.configured():
        raise HTTPException(status_code=503, detail="OpenAlex manbasi yoqilmagan.")
    settings = get_settings()
    return StreamingResponse(
        topics.stream_topics(body, runtime, openalex, get_sessionmaker(), settings.search_cache_ttl_hours),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.get("/methods")
def list_methods(user: CurrentUser) -> list[dict[str, Any]]:
    """Curated method catalogue (descriptions and verified references; `available` = EconoAI computes it)."""
    return [m.as_dict() for m in METHODS.values()]


@router.post("/methodology", response_model=None)
async def research_methodology(
    body: methodology.MethodologyIn,
    request: Request,
    user: CurrentUser,
    db: SessionDep,
    runtime: RuntimeDep,
) -> Any:
    """Methods from the catalogue, research questions and hypotheses (validated against the dataset).
    The LLM call is cancelled when the client disconnects (see `cancel_on_disconnect`)."""
    try:
        ds, sensitive, findings = methodology.prepare(db, user.id, body)
        work = methodology.suggest(runtime, body.question.strip(), ds, sensitive, findings)
        return await cancel_on_disconnect(request, work)
    except ClientGone:
        log.info("research.methodology: client disconnected, LLM call cancelled")
        return Response(status_code=499)
    except DatasetError as e:
        return _err(e.status, e.detail)
    except methodology.MethodologyError as e:
        return _err(e.status, e.detail)


@router.post("/methodology/stream", response_model=None)
def research_methodology_stream(
    body: methodology.MethodologyIn, user: CurrentUser, db: SessionDep, runtime: RuntimeDep
) -> Any:
    """The same as POST /methodology, as SSE (what the web UI uses, R-1):
    meta, stage {stage, attempt}, start, delta, done {<methodology result>, latency_ms} / error.
    Tokens and keep-alive pings flow while the model writes, so a slow CPU answer is not cut by the web
    proxy; closing the connection stops the stream and with it the LLM call."""
    try:
        ds, sensitive, findings = methodology.prepare(db, user.id, body)
    except DatasetError as e:
        return _err(e.status, e.detail)
    return StreamingResponse(
        methodology.stream_suggest(runtime, body.question.strip(), ds, sensitive, findings),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.post("/hypotheses/test", response_model=None)
def research_hypothesis_test(body: methodology.HypothesisTestIn, user: CurrentUser, db: SessionDep) -> Any:
    """Run the tool for one hypothesis and give a deterministic verdict on the sign and p-value of x_main."""
    try:
        return methodology.run_hypothesis_test(db, user.id, body)
    except DatasetError as e:
        return _err(e.status, e.detail)
    except methodology.MethodologyError as e:
        return _err(e.status, e.detail)


@router.post("/recommendations", response_model=None)
def research_recommendations(
    body: recommendations.RecommendationsIn, user: CurrentUser, db: SessionDep, runtime: RuntimeDep
) -> Any:
    """Evidence-based recommendations from an analysis run [R] and saved works [n] (SSE):
    meta, start, delta, done {check, llm} / error."""
    try:
        prepared = recommendations.prepare(db, user.id, body)
    except recommendations.RecommendationsError as e:
        return _err(e.status, e.detail)
    return StreamingResponse(
        recommendations.stream(prepared, runtime), media_type="text/event-stream", headers=SSE_HEADERS
    )
