"""Academic search orchestration: cached, parallel per-source search and DOI-based merging."""

import asyncio
import re
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.connectors.base import HttpConnector
from app.connectors.cache import cache_key, get_cached, put_cached
from app.connectors.types import SearchPage, SearchQuery, SourceName, Work


class SourceSummary(BaseModel):
    source: SourceName
    status: str
    total: int | None = None
    returned: int = 0
    cached: bool = False
    seconds: float | None = None
    detail: str | None = None


class MergedWork(BaseModel):
    work: Work
    sources: list[SourceName] = Field(description="every source that returned this work (first one is shown)")


class SearchResult(BaseModel):
    query: SearchQuery
    sources: list[SourceSummary]
    works: list[MergedWork]


def _title_key(w: Work) -> str:
    return re.sub(r"\W+", " ", w.title.lower()).strip() + f"|{w.year or ''}"


def merge_pages(pages: list[SearchPage]) -> list[MergedWork]:
    """Round-robin by rank across sources so every source is represented; dedupe by DOI, then title+year.

    A duplicate only adds its source name: fields are never mixed between sources, so each shown work
    keeps a single, correct provenance.
    """
    merged: list[MergedWork] = []
    index: dict[str, MergedWork] = {}
    depth = max((len(p.works) for p in pages), default=0)
    for rank in range(depth):
        for page in pages:
            if rank >= len(page.works):
                continue
            w = page.works[rank]
            keys = [k for k in (f"doi:{w.doi}" if w.doi else None, f"t:{_title_key(w)}") if k]
            hit = next((index[k] for k in keys if k in index), None)
            if hit:
                if page.source not in hit.sources:
                    hit.sources.append(page.source)
                for k in keys:
                    index.setdefault(k, hit)
                continue
            m = MergedWork(work=w, sources=[page.source])
            merged.append(m)
            for k in keys:
                index[k] = m
    return merged


async def search_source(
    conn: HttpConnector, q: SearchQuery, session_factory: Callable[[], Session] | None, ttl_hours: float
) -> tuple[SearchPage, bool]:
    key: str | None = None
    if session_factory is not None and conn.configured():
        path, params = conn.build_request(q)
        key = cache_key(conn.source, path, params)
        cached = await asyncio.to_thread(_read, session_factory, key)
        if cached is not None:
            return cached, True
    page = await conn.search(q)
    if key is not None and page.status == "ok":
        url = page.works[0].provenance.request_url if page.works else ""
        await asyncio.to_thread(_write, session_factory, key, page, ttl_hours, url or "")
    return page, False


def _read(factory: Callable[[], Session], key: str) -> SearchPage | None:
    with factory() as db:
        return get_cached(db, key)


def _write(factory: Callable[[], Session], key: str, page: SearchPage, ttl: float, url: str) -> None:
    with factory() as db:
        put_cached(db, key, page, ttl, url)


async def run_search(
    q: SearchQuery,
    connectors: dict[SourceName, HttpConnector],
    *,
    session_factory: Callable[[], Session] | None,
    ttl_hours: float,
    overall_timeout: float,
) -> SearchResult:
    names = list(connectors)

    async def one(name: SourceName) -> tuple[SearchPage, bool]:
        try:
            return await asyncio.wait_for(
                search_source(connectors[name], q, session_factory, ttl_hours), overall_timeout
            )
        except TimeoutError:
            return SearchPage(source=name, status="unavailable", detail="timeout"), False

    results: list[Any] = await asyncio.gather(*(one(n) for n in names))
    pages = [p for p, _ in results]
    summaries = [
        SourceSummary(
            source=p.source,
            status=p.status,
            total=p.total,
            returned=len(p.works),
            cached=cached,
            seconds=p.seconds,
            detail=p.detail,
        )
        for p, cached in results
    ]
    return SearchResult(query=q, sources=summaries, works=merge_pages([p for p in pages if p.status == "ok"]))
