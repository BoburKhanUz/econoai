"""OpenAIRE Graph search (ADR-032): publications of European and world repositories and publishers.

No key: 60 requests an hour for one address, so answers are cached and «rate_limited» is normal under load.
Metadata is CC BY: the source is named with every work. Docs: https://graph.openaire.eu/docs/apis"""

from typing import Any

from app.connectors.base import HttpConnector
from app.connectors.text import clean_text
from app.connectors.types import Author, Provenance, SearchQuery, Work, normalize_doi


class OpenAireConnector(HttpConnector):
    source = "openaire"
    base_url = "https://api.openaire.eu"

    def build_request(self, q: SearchQuery) -> tuple[str, dict[str, Any]]:
        params: dict[str, Any] = {"search": q.text, "type": "publication", "pageSize": q.limit}
        if q.year_from:
            params["fromPublicationDate"] = f"{q.year_from}-01-01"
        if q.year_to:
            params["toPublicationDate"] = f"{q.year_to}-12-31"
        return "/graph/v3/research-products", params

    def parse(self, body: Any, prov: Provenance) -> tuple[int | None, list[Work]]:
        works = []
        for r in body.get("results") or []:
            title = clean_text(r.get("mainTitle"))
            if not title:
                continue
            doi = next(
                (normalize_doi(p.get("value")) for p in r.get("pids") or [] if p.get("scheme") == "doi"), None
            )
            instances = r.get("instances") or []
            urls = [u for i in instances for u in i.get("urls") or []]
            free = [  # addresses of the copies marked open; «closed» copies are never downloaded
                (u, i.get("license"))
                for i in instances
                if (i.get("accessRight") or {}).get("label") == "OPEN"
                for u in i.get("urls") or []
            ]
            pdf = next((f for f in free if f[0].lower().split("?")[0].endswith(".pdf")), (None, None))
            year = str(r.get("publicationDate") or "")[:4]
            impact = (r.get("indicators") or {}).get("citationImpact") or {}
            works.append(
                Work(
                    source_id=f"openaire:{r.get('id', '')}",
                    title=title,
                    authors=[Author(name=a["fullName"]) for a in r.get("authors") or [] if a.get("fullName")],
                    year=int(year) if year.isdigit() else None,
                    venue=(r.get("container") or {}).get("name") or r.get("publisher"),
                    doi=doi,
                    url=f"https://doi.org/{doi}" if doi else urls[0] if urls else None,
                    abstract=clean_text(max(r.get("descriptions") or [""], key=len)),
                    cited_by=int(c) if (c := impact.get("citationCount")) is not None else None,
                    open_access_url=free[0][0] if free else None,
                    pdf_url=pdf[0],
                    license=pdf[1],
                    type=r.get("type"),
                    provenance=prov,
                )
            )
        return (body.get("header") or {}).get("numFound"), works
