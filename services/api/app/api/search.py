"""Academic search endpoints (login required). Results always carry provenance (ADR-006)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.auth.deps import CurrentUser
from app.connectors.base import HttpConnector
from app.connectors.fulltext import FullTextReader
from app.connectors.service import SearchResult, run_search
from app.connectors.types import SearchQuery, SourceName
from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.llm.complete import complete
from app.llm.privacy import detect_sensitive
from app.llm.router import NoProviderAvailable
from app.llm.runtime import LLMRuntime, get_llm_runtime
from app.llm.types import Message
from app.search import query_builder as qb
from app.search.deps import article_memory, get_connectors, get_fulltext_reader

router = APIRouter(prefix="/api/search", tags=["search"])
ConnectorsDep = Annotated[dict[SourceName, HttpConnector], Depends(get_connectors)]
FullTextDep = Annotated[FullTextReader, Depends(get_fulltext_reader)]
RuntimeDep = Annotated[LLMRuntime, Depends(get_llm_runtime)]


class SearchIn(SearchQuery):
    sources: list[SourceName] | None = Field(default=None, description="subset of enabled sources")


class QueryBuilderIn(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


def _reject_sensitive(text: str) -> None:
    findings = detect_sensitive(text)
    if findings:
        labels = ", ".join(f.label_uz for f in findings)
        raise HTTPException(
            status_code=422,
            detail=f"Qidiruv so‘rovi tashqi ilmiy bazalarga yuboriladi, unda maxfiy ma’lumot bor: {labels}. "
            "Uni olib tashlang.",
        )


@router.get("/sources")
def list_sources(user: CurrentUser, connectors: ConnectorsDep) -> list[dict[str, Any]]:
    return [
        {
            "source": name,
            "status": "configured" if c.configured() else "not_configured",
            "detail": None if c.configured() else c.not_configured_reason(),
        }
        for name, c in connectors.items()
    ]


@router.get("/memory")
def remembered_articles(user: CurrentUser) -> dict[str, Any]:
    """The articles the program has read and uses for every user's questions (ADR-043)."""
    kept = article_memory()
    return kept.listing() if kept else {"total": 0, "pages": 0, "items": []}


@router.post("")
async def search(body: SearchIn, user: CurrentUser, connectors: ConnectorsDep) -> SearchResult:
    _reject_sensitive(body.text)
    chosen = connectors
    if body.sources is not None:
        unknown = [s for s in body.sources if s not in connectors]
        if unknown:
            raise HTTPException(status_code=422, detail=f"Manba yoqilmagan: {', '.join(unknown)}")
        chosen = {s: connectors[s] for s in body.sources}
    settings = get_settings()
    return await run_search(
        SearchQuery.model_validate(body.model_dump(exclude={"sources"})),
        chosen,
        session_factory=get_sessionmaker(),
        ttl_hours=settings.search_cache_ttl_hours,
        overall_timeout=settings.search_timeout_seconds + 5,
    )


@router.post("/query-builder")
async def query_builder(body: QueryBuilderIn, user: CurrentUser, runtime: RuntimeDep) -> dict[str, Any]:
    question = body.question.strip()
    findings = detect_sensitive(question)
    try:
        result = await complete(
            runtime,
            [Message("system", qb.SYSTEM), Message("user", qb.user_prompt(question))],
            local_only=False,
            sensitive_detected=bool(findings),
            max_output_tokens=600,
        )
    except NoProviderAvailable as e:
        raise HTTPException(
            status_code=503,
            detail="Til modeli hozir mavjud emas. So‘rovni o‘zingiz yozib qidirishingiz mumkin.",
        ) from e
    try:
        built = qb.build_queries(qb.parse_concepts(result.text))
    except ValueError as e:
        raise HTTPException(
            status_code=502, detail="Model javobidan tushunchalarni ajratib bo‘lmadi. Qayta urinib ko‘ring."
        ) from e
    return {
        **built.model_dump(),
        "llm": {
            "provider": result.provider,
            "model": result.model,
            "locality": result.locality,
            "route_reason": result.route_reason,
        },
        "privacy_flags": [f.kind for f in findings],
        "note": "Scopus so‘rovi — nusxa olish uchun matn, natija emas.",
    }
