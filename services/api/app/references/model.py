"""Normalized bibliographic record used by the citation styles (a small subset of CSL-JSON)."""

import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.connectors.text import clean_text, clean_value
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


# Name suffixes after a given name are not initials ('John Jr.' -> 'J.', never 'J. J.').
SUFFIXES = {"jr", "sr", "ii", "iii", "iv"}
_DASHES = re.compile(r"[‐‑‒–—]")
_BRACKETED = re.compile(r"\([^()]*\)|\[[^\[\]]*\]|\{[^{}]*\}")
_UZ_APOSTROPHES = "ʻ‘'`ʼ’"
# A word (letters, apostrophes inside: "Oʻktam", "G‘ayrat"), or a hyphen joining two given names.
# Digit-led runs ("3rd") are matched only to be skipped.
_NAME_TOKEN = re.compile(rf"[^\W\d_]+(?:[{_UZ_APOSTROPHES}][^\W\d_]+)*|-|\d\w*")


# Corporate authors that catalogues send as one plain name: "World Bank" is not "Bank, W.".
_ORGANIZATION = re.compile(
    r"\b(?:World Bank|Development Bank|Central Bank|National Bank|Bank (?:of|for)\b|Monetary Fund|"
    r"United Nations|International Finance Corporation|Organi[sz]ation\b|Universit(?:y|ies)\b|Institutes?\b|"
    r"Ministry\b|Commission\b|Committee\b|Agency\b|Association\b|Group of\b)",
    re.I,
)


def drop_bracketed(text: str) -> str:
    """'S. (Shoh-Jakhon)' -> 'S.'; only-bracketed text keeps its content: '(Sherzod)' -> 'Sherzod'."""
    out = re.sub(r"\s+", " ", _BRACKETED.sub(" ", text)).strip()
    if re.search(r"[^\W\d_]", out):
        return out
    return re.sub(r"\s+", " ", re.sub(r"[()\[\]{}]", " ", text)).strip()


def _initial(run: str) -> str:
    """First real letter, upper-cased; Uzbek oʻ/gʻ keep their apostrophe ('Oʻktam' -> 'Oʻ')."""
    for i, ch in enumerate(run):
        if unicodedata.category(ch) in ("Lu", "Ll", "Lt", "Lo"):
            nxt = run[i + 1 : i + 2]
            if ch in "OoGg" and nxt and nxt in _UZ_APOSTROPHES:
                return ch.upper() + nxt
            return ch.upper()
    return ""


class Name(BaseModel):
    family: str
    given: str = ""

    @field_validator("family", "given", mode="before")
    @classmethod
    def _clean(cls, v: object) -> object:
        """Entities/markup removed also from names stored before the cleaner existed (N-4)."""
        return (clean_text(v) or "") if isinstance(v, str) else v

    def initials(self) -> str:
        """'Jean-Louis' -> 'J.-L.', 'M. Hashem' -> 'M. H.', 'S.-J.' -> 'S.-J.', 'S. (Shoh-Jakhon)' -> 'S.',
        'John Jr.' -> 'J.', '' -> ''. Punctuation, digits and bracketed parts never produce an initial."""
        out = ""
        joined = False  # a hyphen was seen after the previous initial
        for tok in _NAME_TOKEN.findall(_DASHES.sub("-", drop_bracketed(self.given))):
            if tok == "-":
                joined = bool(out)
                continue
            if tok[0].isdigit() or (out and tok.lower() in SUFFIXES):  # alone, "IV" stays an initial
                joined = False
                continue
            ini = _initial(tok)
            if ini:
                out += ("-" if joined else " " if out else "") + ini + "."
            joined = False
        return out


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

    @field_validator("title", mode="before")
    @classmethod
    def _title(cls, v: object) -> object:
        """Cleaned on every load, so library rows saved with '&amp;' or '<i>' render cleanly (N-4)."""
        return (clean_text(v) or v) if isinstance(v, str) else v

    @field_validator("subtitle", "organization", "container", "publisher", "place", mode="before")
    @classmethod
    def _text(cls, v: object) -> object:
        return clean_value(v)

    def full_title(self, sep: str = ": ") -> str:
        return f"{self.title.rstrip(' .:')}{sep}{self.subtitle}" if self.subtitle else self.title

    @field_validator("pages")
    @classmethod
    def _pages(cls, v: str | None) -> str | None:
        return normalize_pages(v)


def split_name(raw: str) -> Name:
    """'Family, Given' or 'Given [particles] Family' -> Name. Organizations stay whole in `family`.

    Markup/entities are removed and bracketed asides dropped ('S. (Shoh-Jakhon) Khamdamov' ->
    Khamdamov, S.); a trailing suffix ('John Smith Jr.') does not become the family name."""
    raw = drop_bracketed(clean_text(raw) or "")
    if _ORGANIZATION.search(raw):
        return Name(family=raw)
    if "," in raw:
        family, given = (s.strip() for s in raw.split(",", 1))
        return Name(family=family, given=given)
    words = raw.split(" ")
    if len(words) > 2 and words[-1].rstrip(".").lower() in SUFFIXES:
        words = words[:-1]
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
        value = clean_text(value)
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
