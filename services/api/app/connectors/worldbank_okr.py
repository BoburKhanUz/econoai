"""World Bank Open Knowledge Repository (ADR-032): reports and working papers under Creative Commons licences.

No key; the site's robots.txt allows its REST API (DSpace 7). Every work carries its own licence."""

from typing import Any

from app.connectors.base import HttpConnector
from app.connectors.text import clean_text
from app.connectors.types import Author, Provenance, SearchQuery, Work, normalize_doi


class WorldBankOkrConnector(HttpConnector):
    source = "worldbank_okr"
    base_url = "https://openknowledge.worldbank.org"
    min_interval_seconds = 2.0

    def build_request(self, q: SearchQuery) -> tuple[str, dict[str, Any]]:
        params: dict[str, Any] = {"query": q.text, "dsoType": "item", "size": q.limit}
        if q.year_from or q.year_to:
            params["f.dateIssued"] = f"[{q.year_from or 1945} TO {q.year_to or 2100}],equals"
        return "/server/api/discover/search/objects", params

    def parse(self, body: Any, prov: Provenance) -> tuple[int | None, list[Work]]:
        found = (body.get("_embedded") or {}).get("searchResult") or {}
        works = []
        for o in (found.get("_embedded") or {}).get("objects") or []:
            item = (o.get("_embedded") or {}).get("indexableObject") or {}
            meta = item.get("metadata") or {}

            def values(key: str, meta: dict = meta) -> list[str]:
                return [str(v["value"]) for v in meta.get(key) or [] if v.get("value")]

            title = clean_text(item.get("name"))
            if not title or not item.get("handle"):
                continue
            year = next(iter(values("dc.date.issued")), "")[:4]
            doi = next((d for v in values("dc.identifier.doi") if (d := normalize_doi(v))), None)
            page = f"https://hdl.handle.net/{item['handle']}"
            works.append(
                Work(
                    source_id=f"okr:{item['handle']}",
                    title=title,
                    authors=[Author(name=n) for n in values("dc.contributor.author")],
                    year=int(year) if year.isdigit() else None,
                    venue=next(iter(values("dc.publisher")), "World Bank"),
                    doi=doi,
                    url=f"https://doi.org/{doi}" if doi else page,
                    abstract=clean_text(" ".join(values("dc.description.abstract"))),
                    open_access_url=page,
                    license=next(iter(values("dc.rights")), None),
                    type=next(iter(values("dc.type")), None),
                    provenance=prov,
                )
            )
        return (found.get("page") or {}).get("totalElements"), works
