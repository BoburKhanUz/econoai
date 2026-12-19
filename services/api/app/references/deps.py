"""Crossref connector used for DOI lookups (shares pacing state with search when crossref is enabled)."""

from functools import lru_cache

from app.connectors.crossref import CrossrefConnector
from app.core.config import get_settings
from app.search.deps import get_connectors


@lru_cache
def _own_connector() -> CrossrefConnector:
    s = get_settings()
    return CrossrefConnector(
        mailto=s.crossref_mailto, user_agent=s.search_user_agent, timeout_seconds=s.search_timeout_seconds
    )


def get_crossref() -> CrossrefConnector:
    conn = get_connectors().get("crossref")
    return conn if isinstance(conn, CrossrefConnector) else _own_connector()
