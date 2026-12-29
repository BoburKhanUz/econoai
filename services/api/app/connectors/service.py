"""Academic search orchestration: cached, parallel per-source search and DOI-based merging."""

import asyncio
import logging
import re
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.connectors.base import HttpConnector
from app.connectors.cache import STALE_OK_STATUSES, cache_key, get_cached, put_cached
from app.connectors.types import SearchPage, SearchQuery, SourceName, Work

log = logging.getLogger(__name__)


class SourceSummary(BaseModel):
    source: SourceName
    status: str
    total: int | None = None
    returned: int = 0
    cached: bool = False
    stale: bool = False  # expired cache shown because the live request failed (see detail)
    seconds: float | None = None
    detail: str | None = None


class MergedWork(BaseModel):
    work: Work
    sources: list[SourceName] = Field(description="every source that returned this work (first one is shown)")
    most_cited_by: int | None = Field(
        default=None, description="highest count any of the sources gives; for the order only"
    )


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
                if w.cited_by is not None:
                    hit.most_cited_by = max(w.cited_by, hit.most_cited_by or 0)
                for k in keys:
                    index.setdefault(k, hit)
                continue
            m = MergedWork(work=w, sources=[page.source], most_cited_by=w.cited_by)
            merged.append(m)
            for k in keys:
                index[k] = m
    return merged


async def search_source(
    conn: HttpConnector, q: SearchQuery, session_factory: Callable[[], Session] | None, ttl_hours: float
) -> tuple[SearchPage, bool]:
    key: str | None = None
    if session_factory is not None and conn.cacheable and conn.configured():
        path, params = conn.build_request(q)
        key = cache_key(conn.source, path, params)
        cached = await asyncio.to_thread(_read, session_factory, key)
        if cached is not None:
            return cached, True
    page = await conn.search(q)
    if key is not None and page.status == "ok":
        url = page.works[0].provenance.request_url if page.works else ""
        await asyncio.to_thread(_write, session_factory, key, page, ttl_hours, url or "")
    if key is not None and page.status in STALE_OK_STATUSES:
        stale = await stale_page(conn, q, session_factory, f"{page.status}: {page.detail or ''}".strip(": "))
        if stale is not None:
            return stale, True
    return page, False


async def stale_page(
    conn: HttpConnector, q: SearchQuery, session_factory: Callable[[], Session] | None, reason: str
) -> SearchPage | None:
    """Stale-if-error: the last real response for this exact request, even past its TTL."""
    if session_factory is None or not conn.cacheable or not conn.configured():
        return None
    path, params = conn.build_request(q)
    page = await asyncio.to_thread(_read, session_factory, cache_key(conn.source, path, params), True)
    if page is None:
        return None
    page.stale = True
    page.detail = f"Jonli so‘rov bajarilmadi ({reason[:120]}); oxirgi saqlangan haqiqiy javob ko‘rsatildi."
    return page


def _read(factory: Callable[[], Session], key: str, allow_stale: bool = False) -> SearchPage | None:
    """A cache failure (database hiccup, unreadable old row) means a cache miss, never a failed search."""
    try:
        with factory() as db:
            return get_cached(db, key, allow_stale=allow_stale)
    except Exception:  # noqa: BLE001 - the live API is still asked
        log.warning("connector cache read failed; treating as a miss", exc_info=True)
        return None


def _write(factory: Callable[[], Session], key: str, page: SearchPage, ttl: float, url: str) -> None:
    try:
        with factory() as db:
            put_cached(db, key, page, ttl, url)
    except Exception:  # noqa: BLE001 - the live result is still returned
        log.warning("connector cache write failed; result not cached", exc_info=True)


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
            stale = await stale_page(connectors[name], q, session_factory, "timeout")
            if stale is not None:
                return stale, True
            return SearchPage(source=name, status="unavailable", detail="timeout"), False
        except Exception as e:  # noqa: BLE001 - one broken source must not fail the others
            log.exception("search: source %s failed unexpectedly", name)
            return SearchPage(source=name, status="error", detail=f"ichki xatolik: {type(e).__name__}"), False

    results: list[Any] = await asyncio.gather(*(one(n) for n in names))
    pages = [p for p, _ in results]
    summaries = [
        SourceSummary(
            source=p.source,
            status=p.status,
            total=p.total,
            returned=len(p.works),
            cached=cached,
            stale=p.stale,
            seconds=p.seconds,
            detail=p.detail,
        )
        for p, cached in results
    ]
    return SearchResult(query=q, sources=summaries, works=merge_pages([p for p in pages if p.status == "ok"]))
