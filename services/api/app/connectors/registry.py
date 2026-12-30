"""Build connectors from settings only (no keys or contact addresses in code)."""

from app.connectors.arxiv import ArxivConnector
from app.connectors.base import HttpConnector
from app.connectors.crossref import CrossrefConnector
from app.connectors.doaj import DoajConnector
from app.connectors.hal import HalConnector
from app.connectors.openaire import OpenAireConnector
from app.connectors.openalex import OpenAlexConnector, OpenAlexUzConnector
from app.connectors.scopus import ScopusConnector
from app.connectors.semantic_scholar import SemanticScholarConnector
from app.connectors.types import SourceName
from app.connectors.uz_journals import UzJournalsConnector
from app.connectors.worldbank_okr import WorldBankOkrConnector
from app.connectors.ziyonet import ZiyonetConnector
from app.core.config import Settings

ALL_SOURCES: tuple[SourceName, ...] = (
    "openalex",
    "openalex_uz",
    "crossref",
    "doaj",
    "openaire",
    "hal",
    "worldbank_okr",
    "ziyonet",
    "uz_journals",
    "semantic_scholar",
    "arxiv",
    "scopus",
)
EXTRA_SOURCES: tuple[SourceName, ...] = (
    "doaj",
    "openaire",
    "hal",
    "worldbank_okr",
)  # international, open (ADR-032)
LOCAL_SOURCES: tuple[SourceName, ...] = (
    "openalex_uz",
    "ziyonet",
    "uz_journals",
)  # Uzbekistan (ADR-032, ADR-039)


def enabled_sources(settings: Settings) -> list[SourceName]:
    names = f"{settings.search_sources},{settings.search_extra_sources},{settings.search_local_sources}"
    wanted = [s.strip() for s in names.split(",") if s.strip()]
    if settings.search_journals:
        wanted.append("uz_journals")
    return [s for s in ALL_SOURCES if s in wanted]


def build_connectors(settings: Settings) -> dict[SourceName, HttpConnector]:
    common = {"user_agent": settings.search_user_agent, "timeout_seconds": settings.search_timeout_seconds}
    factories = {
        "openalex": lambda: OpenAlexConnector(api_key=settings.openalex_api_key, **common),
        "openalex_uz": lambda: OpenAlexUzConnector(api_key=settings.openalex_api_key, **common),
        "doaj": lambda: DoajConnector(**common),
        "openaire": lambda: OpenAireConnector(**common),
        "hal": lambda: HalConnector(**common),
        "worldbank_okr": lambda: WorldBankOkrConnector(**common),
        "ziyonet": lambda: ZiyonetConnector(**common),
        "uz_journals": lambda: UzJournalsConnector(**common),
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
