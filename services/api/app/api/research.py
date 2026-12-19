"""Research assistants (stage 5, login required): topics (A1). Streams are SSE."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.auth.deps import CurrentUser
from app.chat.sse import SSE_HEADERS
from app.connectors.base import HttpConnector
from app.connectors.types import SourceName
from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.llm.privacy import detect_sensitive
from app.llm.runtime import LLMRuntime, get_llm_runtime
from app.research import topics
from app.search.deps import get_connectors

router = APIRouter(prefix="/api/research", tags=["research"])
ConnectorsDep = Annotated[dict[SourceName, HttpConnector], Depends(get_connectors)]
RuntimeDep = Annotated[LLMRuntime, Depends(get_llm_runtime)]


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
