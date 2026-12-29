"""DOAJ article search (ADR-032): peer-reviewed open-access journals. Docs: https://doaj.org/api/docs

No key. Every journal in DOAJ is open access, so the works found here can usually be read in full."""

import re
from typing import Any
from urllib.parse import quote

from app.connectors.base import HttpConnector
from app.connectors.text import clean_text
from app.connectors.types import Author, Provenance, SearchQuery, Work, normalize_doi

_SYNTAX = re.compile(r'[+\-=&|><!(){}\[\]^"~*?:\\/]')  # Elasticsearch query syntax: the words are enough


class DoajConnector(HttpConnector):
    source = "doaj"
    base_url = "https://doaj.org"
    searches_authors = True
    min_interval_seconds = 0.5  # documented: 2 requests per second

    def build_request(self, q: SearchQuery) -> tuple[str, dict[str, Any]]:
        words = " ".join(_SYNTAX.sub(" ", q.text).split())
        if q.author_surnames:
            words = " AND ".join(
                f"bibjson.author.name:({' OR '.join(' '.join(_SYNTAX.sub(' ', n).split()) for n in names)})"
                for names in (q.author_surnames, q.author_firsts)
                if names
            )
        query = f"({words})" if q.year_from or q.year_to else words
        if q.year_from or q.year_to:
            query += f" AND bibjson.year:[{q.year_from or 1900} TO {q.year_to or 2100}]"
        return f"/api/search/articles/{quote(query, safe='')}", {"pageSize": q.limit}

    def parse(self, body: Any, prov: Provenance) -> tuple[int | None, list[Work]]:
        works = []
        for r in body.get("results") or []:
            b = r.get("bibjson") or {}
            title = clean_text(b.get("title"))
            if not title:
                continue
            doi = next(
                (normalize_doi(i.get("id")) for i in b.get("identifier") or [] if i.get("type") == "doi"),
                None,
            )
            links = [
                ln["url"] for ln in b.get("link") or [] if ln.get("type") == "fulltext" and ln.get("url")
            ]
            pdf = next(
                (
                    ln["url"]
                    for ln in b.get("link") or []
                    if ln.get("url") and "pdf" in str(ln.get("content_type") or "").lower()
                ),
                None,
            )
            year = str(b.get("year") or "")
            works.append(
                Work(
                    source_id=f"doaj:{r.get('id', '')}",
                    title=title,
                    authors=[Author(name=a["name"]) for a in b.get("author") or [] if a.get("name")],
                    year=int(year) if year.isdigit() else None,
                    venue=(b.get("journal") or {}).get("title"),
                    doi=doi,
                    url=f"https://doi.org/{doi}" if doi else links[0] if links else None,
                    abstract=clean_text(b.get("abstract")),
                    open_access_url=links[0] if links else None,
                    pdf_url=pdf,
                    type="article",
                    provenance=prov,
                )
            )
        return body.get("total"), works
