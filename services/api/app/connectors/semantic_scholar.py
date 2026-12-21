"""Semantic Scholar Graph API paper search (P1). Docs: https://api.semanticscholar.org/api-docs/graph

Without a key the shared pool answers 429 most of the time (spike 01: 4/6; stage 2 probe: 7/7), so the
connector runs only when SEMANTIC_SCHOLAR_API_KEY is set (free application form on their site).
"""

from typing import Any

from pydantic import SecretStr

from app.connectors.base import HttpConnector
from app.connectors.text import clean_text
from app.connectors.types import Author, Provenance, SearchQuery, Work, normalize_doi

FIELDS = "title,year,externalIds,citationCount,abstract,authors,venue,url,openAccessPdf,publicationTypes"


class SemanticScholarConnector(HttpConnector):
    source = "semantic_scholar"
    base_url = "https://api.semanticscholar.org/graph/v1"
    min_interval_seconds = 1.0  # keyed limit: 1 request/s

    def __init__(self, *, api_key: SecretStr | None = None, **kw):
        super().__init__(**kw)
        self.api_key = api_key.get_secret_value() if api_key else ""

    def configured(self) -> bool:
        return bool(self.api_key)

    def not_configured_reason(self) -> str:
        return "SEMANTIC_SCHOLAR_API_KEY o‘rnatilmagan (kalitsiz umumiy limit deyarli har doim 429 qaytaradi)"

    def headers(self) -> dict[str, str]:
        h = super().headers()
        if self.api_key:
            h["x-api-key"] = self.api_key
        return h

    def build_request(self, q: SearchQuery) -> tuple[str, dict[str, Any]]:
        params: dict[str, Any] = {"query": q.text, "limit": q.limit, "fields": FIELDS}
        if q.year_from or q.year_to:
            params["year"] = f"{q.year_from or ''}-{q.year_to or ''}"
        return "/paper/search", params

    def parse(self, body: Any, prov: Provenance) -> tuple[int | None, list[Work]]:
        works = []
        for w in body.get("data") or []:
            title = clean_text(w.get("title"))
            if not title:
                continue
            doi = normalize_doi((w.get("externalIds") or {}).get("DOI"))
            types = w.get("publicationTypes") or []
            works.append(
                Work(
                    source_id=w.get("paperId", ""),
                    title=title,
                    authors=[Author(name=a["name"]) for a in w.get("authors") or [] if a.get("name")],
                    year=w.get("year"),
                    venue=w.get("venue") or None,
                    doi=doi,
                    url=f"https://doi.org/{doi}" if doi else w.get("url"),
                    abstract=w.get("abstract"),
                    cited_by=w.get("citationCount"),
                    open_access_url=(w.get("openAccessPdf") or {}).get("url") or None,
                    type=types[0] if types else None,
                    provenance=prov,
                )
            )
        return body.get("total"), works
