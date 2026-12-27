"""HAL (ADR-032): the French national open archive; metadata is CC0. Docs: https://api.archives-ouvertes.fr/docs"""

from typing import Any

from app.connectors.base import HttpConnector
from app.connectors.text import clean_text
from app.connectors.types import Author, Provenance, SearchQuery, Work, normalize_doi

FIELDS = (
    "docid,halId_s,uri_s,title_s,abstract_s,authFullName_s,producedDateY_i,journalTitle_s,bookTitle_s,"
    "doiId_s,fileMain_s,licence_s,docType_s"
)


def _first(value: Any) -> str | None:
    """Titles and abstracts are lists: one text per language."""
    return next(iter(value), None) if isinstance(value, list) else value


class HalConnector(HttpConnector):
    source = "hal"
    base_url = "https://api.archives-ouvertes.fr"

    def build_request(self, q: SearchQuery) -> tuple[str, dict[str, Any]]:
        words = " ".join("".join(ch if ch.isalnum() else " " for ch in q.text).split())  # no Solr syntax
        params: dict[str, Any] = {"q": words, "rows": q.limit, "wt": "json", "fl": FIELDS}
        if q.year_from or q.year_to:
            params["fq"] = f"producedDateY_i:[{q.year_from or '*'} TO {q.year_to or '*'}]"
        return "/search/", params

    def parse(self, body: Any, prov: Provenance) -> tuple[int | None, list[Work]]:
        found = body.get("response") or {}
        works = []
        for d in found.get("docs") or []:
            title = clean_text(_first(d.get("title_s")))
            if not title or not d.get("uri_s"):
                continue
            doi = normalize_doi(d.get("doiId_s"))
            works.append(
                Work(
                    source_id=f"hal:{d.get('halId_s') or d.get('docid')}",
                    title=title,
                    authors=[Author(name=n) for n in d.get("authFullName_s") or []],
                    year=d.get("producedDateY_i"),
                    venue=d.get("journalTitle_s") or d.get("bookTitle_s") or "HAL",
                    doi=doi,
                    url=f"https://doi.org/{doi}" if doi else d["uri_s"],
                    abstract=clean_text(_first(d.get("abstract_s"))),
                    open_access_url=d.get("fileMain_s"),
                    pdf_url=d.get("fileMain_s"),
                    license=d.get("licence_s"),
                    type=d.get("docType_s"),
                    provenance=prov,
                )
            )
        return found.get("numFound"), works
