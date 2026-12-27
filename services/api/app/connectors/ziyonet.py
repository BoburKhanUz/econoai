"""ZiyoNET library search (ADR-032): the public educational library of Uzbekistan.

The site's own open search (no login, robots.txt allows it) returns at most 10 books per phrase in the
order of their numbers, not by relevance, in the script of the phrase. So a few phrases are asked in both
scripts and the program ranks the answers. Student course papers, abstracts and lecture notes are left out:
they are not sources to cite. ZiyoNET asks for a link to ziyonet.uz: every work links to its page there.
"""

import asyncio
from datetime import UTC, datetime
from typing import Any

from app.connectors.base import STATUS_FOR_KIND, HttpConnector
from app.connectors.types import Author, ConnectorError, Provenance, SearchPage, SearchQuery, Work
from app.connectors.uzbek import has_root, plain, roots, to_cyrillic, to_latin

TYPES = (
    "doktorlik dissertatsiyasi",
    "magistrlik dissertatsiyasi",
    "avtoreferat",
    "maqola",
    "monografiya",
    "darslik",
    "o'quv-qo'llanma",
)
ECONOMICS = 20  # category «Iqtisod va boshqaruv»
MAX_PHRASES = 2
MIN_ABSTRACT = 80


def spellings(phrase: str) -> list[str]:
    latin = plain(phrase).strip()
    return list(dict.fromkeys([latin, latin.replace("'", "‘"), to_cyrillic(latin)]))


class ZiyonetConnector(HttpConnector):
    source = "ziyonet"
    base_url = "https://api.ziyonet.uz"

    def build_request(self, q: SearchQuery) -> tuple[str, dict[str, Any]]:
        phrases = [p for p in (q.terms_uz or [q.text])[:MAX_PHRASES] if len(p) > 2]
        params: dict[str, Any] = {"books": 1, "search": phrases, "rank": q.terms_uz or [q.text]}
        if q.year_from:
            params["year_from"] = q.year_from
        return "/api/uz/search", {**params, "limit": q.limit}

    async def search(self, q: SearchQuery) -> SearchPage:
        path, params = self.build_request(q)
        phrases = [s for p in params["search"] for s in spellings(p)]
        gate = asyncio.Semaphore(3)

        async def ask(phrase: str) -> tuple[Any, str]:
            async with gate:
                return await self.fetch(path, {"search": phrase, "books": 1})

        answers = await asyncio.gather(*(ask(p) for p in phrases), return_exceptions=True)
        errors = [a for a in answers if isinstance(a, BaseException)]
        for e in errors:
            if not isinstance(e, ConnectorError):
                raise e
        good = [a for a in answers if not isinstance(a, BaseException)]
        if phrases and not good:
            return SearchPage(
                source="ziyonet", status=STATUS_FOR_KIND[errors[0].kind], detail=errors[0].detail
            )
        works: dict[str, tuple[int, Work]] = {}
        for body, url in good:
            prov = Provenance(source="ziyonet", retrieved_at=datetime.now(UTC), request_url=url)
            books = body.get("data", {}).get("books") if isinstance(body, dict) else None
            for b in books or []:
                scored = self._work(b, prov, params["rank"], q)
                if scored:
                    works.setdefault(scored[1].source_id, scored)
        ranked = sorted(works.values(), key=lambda s: (-s[0], -(s[1].year or 0)))
        return SearchPage(
            source="ziyonet", status="ok", total=len(ranked), works=[w for _, w in ranked[: q.limit]]
        )

    def _work(
        self, b: dict[str, Any], prov: Provenance, terms: list[str], q: SearchQuery
    ) -> tuple[int, Work] | None:
        title = " ".join(str(b.get("title") or "").split())
        kind = plain(str(b.get("type") or "")).strip()
        if not title or not b.get("id") or kind.lower() not in TYPES:
            return None
        year = int(b["published_at"]) if str(b.get("published_at") or "").isdigit() else None
        if year and ((q.year_from and year < q.year_from) or (q.year_to and year > q.year_to)):
            return None
        abstract = " ".join(str(b.get("description") or "").split())
        head, body = to_latin(title), to_latin(abstract)

        def hits(text: str) -> int:
            return sum(all(has_root(text, r) for r in rs) for t in terms if (rs := roots(t)))

        economics = any((c or {}).get("id") == ECONOMICS for c in b.get("category") or [])
        if not hits(head) and not (economics and hits(body)):
            return None  # the phrase only occurs in passing: a chemistry thesis that mentions investment
        file = str(b.get("file") or "")
        return (
            3 * hits(head) + hits(body) + economics,
            Work(
                source_id=f"ziyonet:{b['id']}",
                title=title,
                authors=[
                    Author(name=" ".join(a.split()))
                    for a in str(b.get("author") or "").split(",")
                    if a.strip()
                ],
                year=year,
                venue=" ".join(str(b.get("publishment") or "").split()) or "ZiyoNET",
                url=f"https://library.ziyonet.uz/uz/book/{b['id']}",
                abstract=abstract if len(abstract) >= MIN_ABSTRACT else None,
                open_access_url=file or None,
                pdf_url=file if file.lower().endswith(".pdf") else None,
                type=kind,
                provenance=prov,
            ),
        )
