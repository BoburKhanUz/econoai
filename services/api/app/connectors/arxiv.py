"""arXiv API search (P2), restricted to economics and quantitative finance (econ.*, q-fin.*).

Docs: https://info.arxiv.org/help/api/user-manual.html — at most one request every 3 seconds.
"""

import re
import xml.etree.ElementTree as ET  # noqa: S405 - see parse(): no DTD/entities in arXiv Atom; expat guards
from typing import Any

import httpx

from app.connectors.base import HttpConnector
from app.connectors.types import Author, Provenance, SearchQuery, Work, normalize_doi

NS = {
    "a": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
    "os": "http://a9.com/-/spec/opensearch/1.1/",
}
_WORD = re.compile(r"[\w'-]+", re.UNICODE)
CATEGORIES = "(cat:econ.* OR cat:q-fin.*)"


class ArxivConnector(HttpConnector):
    source = "arxiv"
    base_url = "https://export.arxiv.org/api"
    min_interval_seconds = 3.0

    def headers(self) -> dict[str, str]:
        return {"User-Agent": self.user_agent, "Accept": "application/atom+xml"}

    def build_request(self, q: SearchQuery) -> tuple[str, dict[str, Any]]:
        words = [w for w in _WORD.findall(q.text) if len(w) > 1][:12]
        terms = " AND ".join(f"all:{w}" for w in words) or "all:economics"
        query = f"({terms}) AND {CATEGORIES}"
        if q.year_from or q.year_to:
            start = f"{q.year_from or 1991}01010000"
            end = f"{q.year_to or 2100}12312359"
            query += f" AND submittedDate:[{start} TO {end}]"
        return "/query", {"search_query": query, "max_results": q.limit, "sortBy": "relevance"}

    def decode(self, resp: httpx.Response) -> Any:
        return resp.text

    def parse(self, body: Any, prov: Provenance) -> tuple[int | None, list[Work]]:
        # Python's expat (>= 2.4.1) limits entity expansion and ElementTree never fetches external
        # entities; arXiv Atom has no DTD. Reject any DOCTYPE outright to be safe.
        if "<!DOCTYPE" in body[:500].upper():
            raise ValueError("unexpected DOCTYPE in arXiv response")
        root = ET.fromstring(body)  # noqa: S314 - DOCTYPE rejected above
        total_el = root.find("os:totalResults", NS)
        works = []
        for e in root.findall("a:entry", NS):
            title = " ".join((e.findtext("a:title", "", NS) or "").split())
            if not title:
                continue
            abs_url = e.findtext("a:id", "", NS).strip()
            pdf = next(
                (ln.get("href") for ln in e.findall("a:link", NS) if ln.get("title") == "pdf"),
                None,
            )
            published = e.findtext("a:published", "", NS)
            doi = normalize_doi(e.findtext("arxiv:doi", None, NS))
            works.append(
                Work(
                    source_id=abs_url,
                    title=title,
                    authors=[
                        Author(name=n.strip())
                        for a in e.findall("a:author", NS)
                        if (n := a.findtext("a:name", "", NS)).strip()
                    ],
                    year=int(published[:4]) if published[:4].isdigit() else None,
                    venue=(e.findtext("arxiv:journal_ref", None, NS) or "arXiv").strip(),
                    doi=doi,
                    url=abs_url,
                    abstract=" ".join((e.findtext("a:summary", "", NS) or "").split()) or None,
                    open_access_url=pdf,
                    pdf_url=pdf,
                    type="preprint",
                    provenance=prov,
                )
            )
        total = int(total_el.text) if total_el is not None and (total_el.text or "").isdigit() else None
        return total, works
