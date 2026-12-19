"""Process-wide connector set (keeps polite-pacing state). Overridable in tests via dependency_overrides."""

from functools import lru_cache

from app.connectors.base import HttpConnector
from app.connectors.registry import build_connectors
from app.connectors.types import SourceName
from app.core.config import get_settings


@lru_cache
def get_connectors() -> dict[SourceName, HttpConnector]:
    return build_connectors(get_settings())
