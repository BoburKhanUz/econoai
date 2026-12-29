"""Connector data types shared by all academic sources (architecture §5.1)."""

import re
from datetime import datetime
from typing import Literal
from urllib.parse import unquote

from pydantic import BaseModel, Field, field_validator

from app.connectors.text import clean_text, clean_value

SourceName = Literal[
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
]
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

    @field_validator("name", mode="before")
    @classmethod
    def _name(cls, v: object) -> object:
        """'Fran&ccedil;ois <i>Bourguignon</i>' -> 'François Bourguignon' (connectors and stored rows)."""
        return (clean_text(v) or "") if isinstance(v, str) else v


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
    pdf_url: str | None = None  # direct address of an open-access PDF, when the source gives one
    license: str | None = None
    type: str | None = None
    provenance: Provenance

    @field_validator("title", mode="before")
    @classmethod
    def _title(cls, v: object) -> object:
        """HTML entities and markup removed (N-4); a title that cleans to nothing is kept as given."""
        return (clean_text(v) or v) if isinstance(v, str) else v

    @field_validator("venue", "abstract", mode="before")
    @classmethod
    def _text(cls, v: object) -> object:
        return clean_value(v)

    @field_validator("doi", mode="before")
    @classmethod
    def _doi(cls, v: object) -> str | None:
        """Works also arrive from clients (POST /api/library); a DOI is always stored normalized, so the
        library key, the Crossref lookup and deduplication agree. Not a DOI -> None."""
        return normalize_doi(v) if isinstance(v, str) else None


class AuthorName(BaseModel):
    """A person whose works are searched for."""

    surname: str = Field(min_length=2, max_length=80)
    first: str | None = Field(default=None, max_length=80)
    sure: bool = True  # False: it may be a subject; without such an author the search goes on by subject

    @property
    def full(self) -> str:
        return f"{self.first} {self.surname}" if self.first else self.surname


class SearchQuery(BaseModel):
    text: str = Field(min_length=2, max_length=500)
    year_from: int | None = Field(default=None, ge=1900, le=2100)
    year_to: int | None = Field(default=None, ge=1900, le=2100)
    limit: int = Field(default=10, ge=1, le=50)
    author_surnames: list[str] = Field(
        default_factory=list, max_length=12, description="spellings: search in the author field, not by text"
    )
    author_firsts: list[str] = Field(default_factory=list, max_length=12)
    terms_uz: list[str] = Field(
        default_factory=list, max_length=8, description="Uzbek concept names, for the local sources only"
    )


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


_DOI_URL = re.compile(r"^(?:https?://)?(?:dx\.|www\.)?doi\.org/", re.IGNORECASE)
_DOI = re.compile(r"10\.\d+(?:\.\d+)*/\S+")


def normalize_doi(raw: str | None) -> str | None:
    """'https://doi.org/10.1/ABC', 'doi: 10.1/abc', '10.1%2Fabc.' -> '10.1/abc'; anything else -> None.

    DOIs are case-insensitive, so they are compared in lower case. Trailing sentence punctuation (from a
    copied reference) and URL encoding are removed; whitespace inside or a missing suffix is not a DOI."""
    if not raw:
        return None
    doi = unquote(raw.strip()).strip().lower()
    doi = _DOI_URL.sub("", doi)
    if doi.startswith("doi:"):
        doi = doi[4:].strip()
    doi = doi.rstrip(".,;")
    return doi if _DOI.fullmatch(doi) else None
