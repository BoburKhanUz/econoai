"""World Bank Documents & Reports search (ADR-032): research papers and country reports with open PDFs.

No key, but off by default: the bank's general API terms ask for binding agreements with the users and are not
clear about texts derived from its data. The owner of the installation decides (`SEARCH_EXTRA_SOURCES`).
Docs: https://documents.worldbank.org/en/publication/documents-reports/api"""

from typing import Any

from app.connectors.base import HttpConnector
from app.connectors.text import clean_text
from app.connectors.types import Author, Provenance, SearchQuery, Work, normalize_doi

FIELDS = "docdt,docty,abstracts,pdfurl,display_title,authors,url,lang,dois"


def _https(url: Any) -> str | None:
    text = str(url or "")
    return "https://" + text.removeprefix("http://") if text.startswith("http://") else text or None


def _values(node: Any, key: str) -> list[str]:
    """The API gives {"0": {"author": "…"}, "1": …} or a list or one object."""
    items = node.values() if isinstance(node, dict) and key not in node else [node]
    items = node if isinstance(node, list) else items
    return [str(i[key]).strip() for i in items if isinstance(i, dict) and i.get(key)]


class WorldBankDocsConnector(HttpConnector):
    source = "worldbank_docs"
    base_url = "https://search.worldbank.org"

    def build_request(self, q: SearchQuery) -> tuple[str, dict[str, Any]]:
        params: dict[str, Any] = {"format": "json", "qterm": q.text, "rows": q.limit, "fl": FIELDS}
        if q.year_from or q.year_to:  # one bound alone is read as that year only
            params["strdate"] = f"{q.year_from or 1945}-01-01"
            params["enddate"] = f"{q.year_to or 2100}-12-31"
        return "/api/v3/wds", params

    def parse(self, body: Any, prov: Provenance) -> tuple[int | None, list[Work]]:
        works = []
        for key, d in (body.get("documents") or {}).items():
            title = clean_text(d.get("display_title")) if key != "facets" else None
            if not title:
                continue
            abstract = d.get("abstracts")
            if isinstance(abstract, dict):
                abstract = abstract.get("cdata!")
            date = str(d.get("docdt") or "")[:4]
            doi = normalize_doi(d.get("dois") if isinstance(d.get("dois"), str) else None)
            pdf = _https(d.get("pdfurl"))
            works.append(
                Work(
                    source_id=f"worldbank:{d.get('id') or key}",
                    title=title,
                    authors=[Author(name=n) for n in _values(d.get("authors"), "author")],
                    year=int(date) if date.isdigit() else None,
                    venue="World Bank",
                    doi=doi,
                    url=_https(d.get("url")),
                    abstract=clean_text(abstract),
                    open_access_url=pdf,
                    pdf_url=pdf,
                    type=d.get("docty"),
                    provenance=prov,
                )
            )
        total = body.get("total")
        return int(total) if str(total or "").isdigit() else None, works
