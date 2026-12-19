"""Build connectors from settings only (no keys or contact addresses in code)."""

from app.connectors.arxiv import ArxivConnector
from app.connectors.base import HttpConnector
from app.connectors.crossref import CrossrefConnector
from app.connectors.openalex import OpenAlexConnector
from app.connectors.scopus import ScopusConnector
from app.connectors.semantic_scholar import SemanticScholarConnector
from app.connectors.types import SourceName
from app.core.config import Settings

ALL_SOURCES: tuple[SourceName, ...] = ("openalex", "crossref", "semantic_scholar", "arxiv", "scopus")


def enabled_sources(settings: Settings) -> list[SourceName]:
    wanted = [s.strip() for s in settings.search_sources.split(",") if s.strip()]
    return [s for s in ALL_SOURCES if s in wanted]


def build_connectors(settings: Settings) -> dict[SourceName, HttpConnector]:
    common = {"user_agent": settings.search_user_agent, "timeout_seconds": settings.search_timeout_seconds}
    factories = {
        "openalex": lambda: OpenAlexConnector(api_key=settings.openalex_api_key, **common),
        "crossref": lambda: CrossrefConnector(mailto=settings.crossref_mailto, **common),
        "semantic_scholar": lambda: SemanticScholarConnector(
            api_key=settings.semantic_scholar_api_key, **common
        ),
        "arxiv": lambda: ArxivConnector(**common),
        "scopus": lambda: ScopusConnector(
            api_key=settings.scopus_api_key, insttoken=settings.scopus_insttoken, **common
        ),
    }
    return {s: factories[s]() for s in enabled_sources(settings)}
