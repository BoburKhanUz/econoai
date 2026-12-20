"""Connector data types shared by all academic sources (architecture §5.1)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

SourceName = Literal["openalex", "crossref", "semantic_scholar", "arxiv", "scopus"]
ConnectorStatus = Literal["ok", "not_configured", "unauthorized", "rate_limited", "unavailable", "error"]
ErrorKind = Literal["unauthorized", "rate_limited", "unavailable", "bad_request", "error"]


class Provenance(BaseModel):
    source: SourceName
    retrieved_at: datetime
    request_url: str | None = None  # without secrets (api keys are never part of it)
    cached: bool = False
    is_sample: bool = False  # True only for explicitly labelled sample data; never set by connectors


class Author(BaseModel):
    name: str
    orcid: str | None = None


class Work(BaseModel):
    source_id: str
    title: str
    authors: list[Author] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    doi: str | None = None  # normalized: lower-case, no https://doi.org/ prefix
    url: str | None = None
    abstract: str | None = None
    cited_by: int | None = None
    open_access_url: str | None = None
    type: str | None = None
    provenance: Provenance


class SearchQuery(BaseModel):
    text: str = Field(min_length=2, max_length=500)
    year_from: int | None = Field(default=None, ge=1900, le=2100)
    year_to: int | None = Field(default=None, ge=1900, le=2100)
    limit: int = Field(default=10, ge=1, le=50)


class SearchPage(BaseModel):
    source: SourceName
    status: ConnectorStatus
    total: int | None = None
    works: list[Work] = Field(default_factory=list)
    detail: str | None = None  # human-readable reason when status != ok
    seconds: float | None = None
    stale: bool = False  # served from an expired cache row because the live request failed


class ConnectorError(Exception):
    def __init__(self, source: str, kind: ErrorKind, detail: str = "", retry_after: float | None = None):
        super().__init__(f"{source}: {kind} {detail}".strip())
        self.source = source
        self.kind = kind
        self.detail = detail
        self.retry_after = retry_after


DOI_PREFIXES = ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "http://dx.doi.org/", "doi:")


def normalize_doi(raw: str | None) -> str | None:
    if not raw:
        return None
    doi = raw.strip().lower()
    for prefix in DOI_PREFIXES:
        if doi.startswith(prefix):
            doi = doi[len(prefix) :]
            break
    return doi if doi.startswith("10.") else None
