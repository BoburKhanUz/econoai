"""OpenAlex works search (P0, primary source). Docs: https://developers.openalex.org

Usage-based pricing: a small free daily budget without a key, larger with a free API key
(`OPENALEX_API_KEY`). Responses are cached in Postgres (cache.py) to stay within it.
"""

from typing import Any

from pydantic import SecretStr

from app.connectors.base import HttpConnector
from app.connectors.text import clean_text
from app.connectors.types import Author, Provenance, SearchPage, SearchQuery, Work, normalize_doi
from app.connectors.uzbek import plain

MAX_NAMES = 50  # OpenAlex allows 100 values joined with «|»
SELECT = (
    "id,doi,display_name,publication_year,authorships,primary_location,"
    "abstract_inverted_index,cited_by_count,open_access,best_oa_location,type"
)


class OpenAlexConnector(HttpConnector):
    source = "openalex"
    base_url = "https://api.openalex.org"
    searches_authors = True

    def __init__(self, *, api_key: SecretStr | None = None, **kw):
        super().__init__(**kw)
        self.api_key = api_key.get_secret_value() if api_key else ""

    def secret_params(self) -> dict[str, str]:
        return {"api_key": self.api_key} if self.api_key else {}

    def build_request(self, q: SearchQuery) -> tuple[str, dict[str, Any]]:
        filters = []
        if q.year_from:
            filters.append(f"publication_year:>{q.year_from - 1}")
        if q.year_to:
            filters.append(f"publication_year:<{q.year_to + 1}")
        params: dict[str, Any] = {"search": q.text, "per_page": q.limit, "select": SELECT}
        if q.author_surnames:
            del params["search"]
            names = [f"{f} {s}".strip() for s in q.author_surnames for f in q.author_firsts or [""]]
            filters.append(f"raw_author_name.search:{'|'.join(names[:MAX_NAMES])}")
        if filters:
            params["filter"] = ",".join(filters)
        return "/works", params

    def parse(self, body: Any, prov: Provenance) -> tuple[int | None, list[Work]]:
        works = []
        for w in body.get("results") or []:
            title = clean_text(w.get("display_name"))  # also cleaned by Work; here so markup-only is skipped
            if not title:
                continue
            loc = w.get("primary_location") or {}
            src = loc.get("source") or {}
            authors = [
                Author(
                    name=(a.get("author") or {}).get("display_name") or a.get("raw_author_name") or "",
                    orcid=(a.get("author") or {}).get("orcid"),
                )
                for a in w.get("authorships") or []
            ]
            doi = normalize_doi(w.get("doi"))
            best = w.get("best_oa_location") or {}
            works.append(
                Work(
                    source_id=w.get("id", ""),
                    title=title,
                    authors=[a for a in authors if a.name],
                    year=w.get("publication_year"),
                    venue=src.get("display_name"),
                    doi=doi,
                    url=f"https://doi.org/{doi}" if doi else loc.get("landing_page_url") or w.get("id"),
                    abstract=abstract_from_inverted_index(w.get("abstract_inverted_index")),
                    cited_by=w.get("cited_by_count"),
                    open_access_url=(w.get("open_access") or {}).get("oa_url"),
                    pdf_url=best.get("pdf_url"),
                    license=best.get("license"),
                    type=w.get("type"),
                    provenance=prov,
                )
            )
        return (body.get("meta") or {}).get("count"), works


class OpenAlexUzConnector(OpenAlexConnector):
    """Works of Uzbekistan in OpenAlex (ADR-032): with Uzbek terms, works written in Uzbek; otherwise works
    of the country's institutions. The general search ranks them far below foreign ones."""

    source = "openalex_uz"
    searches_authors = False  # the general connector finds the same works
    TERMS = 3  # OpenAlex wants all the words: more terms find nothing

    def build_request(self, q: SearchQuery) -> tuple[str, dict[str, Any]]:
        text = " ".join(plain(t) for t in q.terms_uz[: self.TERMS])
        path, params = super().build_request(q.model_copy(update={"text": text}) if text else q)
        only = "language:uz" if text else "institutions.country_code:UZ"
        params["filter"] = ",".join(f for f in (only, params.get("filter")) if f)
        return path, params

    async def search(self, q: SearchQuery) -> SearchPage:
        page = await super().search(q)
        if page.status == "ok" and not page.works and len(q.terms_uz) > 1:
            return await super().search(q.model_copy(update={"terms_uz": q.terms_uz[:1]}))
        return page


def abstract_from_inverted_index(index: dict[str, list[int]] | None) -> str | None:
    if not index:
        return None
    positions: dict[int, str] = {}
    for word, places in index.items():
        for p in places:
            positions[p] = word
    return " ".join(positions[i] for i in sorted(positions)) or None
