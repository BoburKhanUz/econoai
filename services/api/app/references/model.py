"""Normalized bibliographic record used by the citation styles (a small subset of CSL-JSON)."""

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.connectors.types import Work

RefType = Literal["article", "book", "chapter", "paper", "dataset", "other"]

CROSSREF_TYPES: dict[str, RefType] = {
    "journal-article": "article",
    "book": "book",
    "monograph": "book",
    "edited-book": "book",
    "reference-book": "book",
    "book-chapter": "chapter",
    "book-section": "chapter",
    "book-part": "chapter",
    "reference-entry": "chapter",
    "proceedings-article": "chapter",  # cited like a chapter: In <proceedings> (pp. …)
    "posted-content": "paper",
    "report": "paper",
    "dissertation": "paper",
    "dataset": "dataset",
}
# OpenAlex / Semantic Scholar / arXiv type names seen in search results.
OTHER_TYPES: dict[str, RefType] = {
    "article": "article",
    "journalarticle": "article",
    "review": "article",
    "book": "book",
    "book-chapter": "chapter",
    "preprint": "paper",
    "report": "paper",
    "dissertation": "paper",
    "dataset": "dataset",
}

PARTICLES = {
    "van",
    "von",
    "der",
    "den",
    "de",
    "del",
    "della",
    "da",
    "di",
    "du",
    "la",
    "le",
    "bin",
    "al",
    "ibn",
}


class Name(BaseModel):
    family: str
    given: str = ""

    def initials(self) -> str:
        """'Jean-Louis' -> 'J.-L.', 'M. Hashem' -> 'M. H.', '' -> ''."""
        parts = []
        for word in self.given.replace(".", ". ").split():
            pieces = [p for p in word.split("-") if p]
            if pieces:
                parts.append("-".join(f"{p[0].upper()}." for p in pieces))
        return " ".join(parts)


class Reference(BaseModel):
    type: RefType = "other"
    title: str
    subtitle: str | None = None
    authors: list[Name] = Field(default_factory=list)
    editors: list[Name] = Field(default_factory=list)
    organization: str | None = None  # corporate author (e.g. "World Bank") when there are no persons
    year: int | None = None
    container: str | None = None  # journal, book (for chapters) or proceedings title
    volume: str | None = None
    issue: str | None = None
    pages: str | None = None
    publisher: str | None = None
    place: str | None = None
    doi: str | None = None
    url: str | None = None
    accessed: str | None = None  # ISO date the URL was accessed (datasets, web pages)
    medium: str | None = None  # e.g. "Data set" / "database"

    def full_title(self, sep: str = ": ") -> str:
        return f"{self.title.rstrip(' .:')}{sep}{self.subtitle}" if self.subtitle else self.title

    @field_validator("pages")
    @classmethod
    def _pages(cls, v: str | None) -> str | None:
        return normalize_pages(v)


def split_name(raw: str) -> Name:
    """'Family, Given' or 'Given [particles] Family' -> Name. Organizations stay whole in `family`."""
    raw = re.sub(r"\s+", " ", raw).strip()
    if "," in raw:
        family, given = (s.strip() for s in raw.split(",", 1))
        return Name(family=family, given=given)
    words = raw.split(" ")
    if len(words) == 1:
        return Name(family=raw)
    cut = len(words) - 1
    while cut > 1 and words[cut - 1].lower() in PARTICLES:
        cut -= 1
    return Name(family=" ".join(words[cut:]), given=" ".join(words[:cut]))


def normalize_pages(raw: str | None) -> str | None:
    if not raw:
        return None
    return re.sub(r"\s*[-‐‑‒–—]+\s*", "–", str(raw).strip()) or None


def reference_from_work(work: Work) -> Reference:
    """Best-effort record from a search result (used when Crossref enrichment is unavailable)."""
    kind = (work.type or "").lower().replace(" ", "")
    ref_type = CROSSREF_TYPES.get(kind) or OTHER_TYPES.get(kind) or ("article" if work.venue else "other")
    if work.provenance.source == "arxiv":
        ref_type = "paper"
    return Reference(
        type=ref_type,
        title=work.title,
        authors=[split_name(a.name) for a in work.authors if a.name.strip()],
        year=work.year,
        container=work.venue or ("arXiv" if work.provenance.source == "arxiv" else None),
        doi=work.doi,
        url=None if work.doi else work.url,
    )


def _names(items: list[dict] | None) -> list[Name]:
    out = []
    for a in items or []:
        family = (a.get("family") or "").strip()
        given = (a.get("given") or "").strip()
        if family:
            out.append(Name(family=family, given=given))
        elif a.get("name"):
            out.append(Name(family=a["name"].strip()))
    return out


def _first(value) -> str | None:
    if isinstance(value, list):
        value = value[0] if value else None
    if isinstance(value, str):
        value = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", value)).strip()
    return value or None


def reference_from_crossref(msg: dict) -> Reference:
    """Record from a Crossref `/works/{doi}` message."""
    from app.connectors.types import normalize_doi

    parts = ((msg.get("issued") or {}).get("date-parts") or [[None]])[0] or [None]
    title = _first(msg.get("title")) or ""
    subtitle = _first(msg.get("subtitle"))
    if subtitle and subtitle.lower() in title.lower():
        subtitle = None
    ref_type = CROSSREF_TYPES.get(msg.get("type") or "", "other")
    container = _first(msg.get("container-title"))
    if ref_type == "book":
        container = None  # a book's container-title is its series, not part of the citation
    return Reference(
        type=ref_type,
        title=title,
        subtitle=subtitle,
        authors=_names(msg.get("author")),
        editors=_names(msg.get("editor")),
        year=parts[0] if isinstance(parts[0], int) else None,
        container=container,
        volume=_first(msg.get("volume")),
        issue=_first(msg.get("issue")),
        pages=normalize_pages(msg.get("page")),
        publisher=_first(msg.get("publisher")),
        place=_place(msg.get("publisher-location")),
        doi=normalize_doi(msg.get("DOI")),
    )


def _place(raw: str | None) -> str | None:
    """Crossref sometimes stores an edition statement here ('1 Edition. | New York : Routledge, 2019.')."""
    if not raw:
        return None
    m = re.search(r"([A-Z][\w .'-]+?)\s*:\s*[^:]+,\s*\d{4}", raw)
    if m:
        return m.group(1).strip()
    if "|" in raw or re.search(r"\d", raw):
        return None
    return raw.strip() or None
