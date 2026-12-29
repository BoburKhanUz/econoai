"""Crossref REST works search (P0). Docs: https://api.crossref.org/swagger-ui/index.html

Public pool is limited (observed `x-rate-limit-limit: 1` per 1 s and 429 bursts); the polite pool needs a
contact address in `mailto` — set CROSSREF_MAILTO to an institutional address (never hard-coded).
"""

from typing import Any

from app.connectors.base import HttpConnector
from app.connectors.text import clean_text
from app.connectors.types import Author, Provenance, SearchQuery, Work, normalize_doi

# Figures and tables of a book have their own DOI: «Figure 4.9. Education premium in real hourly wages».
NOT_WORKS = ("component", "journal")
SELECT = "DOI,title,author,issued,container-title,abstract,is-referenced-by-count,URL,type"


class CrossrefConnector(HttpConnector):
    source = "crossref"
    base_url = "https://api.crossref.org"
    min_interval_seconds = 1.0
    searches_authors = True

    def __init__(self, *, mailto: str = "", **kw):
        super().__init__(**kw)
        self.mailto = mailto.strip()

    def secret_params(self) -> dict[str, str]:
        # Not a secret, but personal: kept out of stored request URLs and cache keys.
        return {"mailto": self.mailto} if self.mailto else {}

    def build_request(self, q: SearchQuery) -> tuple[str, dict[str, Any]]:
        filters = []
        if q.year_from:
            filters.append(f"from-pub-date:{q.year_from}")
        if q.year_to:
            filters.append(f"until-pub-date:{q.year_to}")
        params: dict[str, Any] = {"query.bibliographic": q.text, "rows": q.limit, "select": SELECT}
        if q.author_surnames:  # any of the words: the program keeps the works of the person
            del params["query.bibliographic"]
            params["query.author"] = " ".join([*q.author_firsts, *q.author_surnames])
        if filters:
            params["filter"] = ",".join(filters)
        return "/works", params

    def parse(self, body: Any, prov: Provenance) -> tuple[int | None, list[Work]]:
        msg = body.get("message") or {}
        works = []
        for w in msg.get("items") or []:
            title = clean_text((w.get("title") or [None])[0])
            if not title or w.get("type") in NOT_WORKS:
                continue
            authors = []
            for a in w.get("author") or []:
                name = " ".join(p for p in (a.get("given"), a.get("family")) if p) or a.get("name") or ""
                if name:
                    authors.append(Author(name=name, orcid=a.get("ORCID")))
            parts = (w.get("issued") or {}).get("date-parts") or [[None]]
            doi = normalize_doi(w.get("DOI"))
            works.append(
                Work(
                    source_id=doi or w.get("URL", ""),
                    title=title,
                    authors=authors,
                    year=parts[0][0] if parts and parts[0] else None,
                    venue=clean_text((w.get("container-title") or [None])[0]),
                    doi=doi,
                    url=f"https://doi.org/{doi}" if doi else w.get("URL"),
                    abstract=clean_text(w.get("abstract")),
                    cited_by=w.get("is-referenced-by-count"),
                    type=w.get("type"),
                    provenance=prov,
                )
            )
        return msg.get("total-results"), works
