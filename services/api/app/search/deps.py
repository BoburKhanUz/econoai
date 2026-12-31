"""Process-wide connector set (keeps polite-pacing state). Overridable in tests via dependency_overrides."""

from functools import lru_cache

from app.connectors.base import HttpConnector
from app.connectors.fulltext import FullTextReader
from app.connectors.registry import build_connectors
from app.connectors.types import SourceName
from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.search.memory import ArticleMemory


def article_memory() -> ArticleMemory | None:
    return ArticleMemory(get_sessionmaker()) if get_settings().search_memory else None


def new_reader() -> FullTextReader:
    s = get_settings()
    return FullTextReader(
        user_agent=s.search_user_agent,
        max_bytes=s.fulltext_max_mb * 1024 * 1024,
        timeout_seconds=s.fulltext_timeout_seconds,
        ttl_hours=s.search_cache_ttl_hours,
        session_factory=get_sessionmaker(),
        memory=article_memory(),
    )


@lru_cache
def get_fulltext_reader() -> FullTextReader:
    return new_reader()


@lru_cache
def get_connectors() -> dict[SourceName, HttpConnector]:
    return build_connectors(get_settings())
