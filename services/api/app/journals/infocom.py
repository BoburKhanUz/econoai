"""«Raqamli iqtisodiyot» at infocom.uz (ADR-046): no OAI-PMH there, but the page of each issue carries the
list of its articles as data, so one page per issue is enough and no article page is opened.

The site names no licence. The journal gives the articles free and its robots.txt does not forbid them, so
an article is read for a question like any open PDF, but its text is not kept for good (ADR-043).
"""

import json
import re
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

import httpx

from app.connectors.text import clean_text
from app.journals.oai import ATTEMPTS, MIN_ABSTRACT, MIN_TITLE, HarvestError, Journal, Page, Record

FILES = "api.infocom.uz"
_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.DOTALL)


def _listed(raw: Any) -> list[str]:
    """The site keeps lists as JSON text: '["A B", "C D"]'; several are often written in one string."""
    try:
        items = json.loads(raw) if isinstance(raw, str) and raw.startswith("[") else [raw]
    except ValueError:
        items = [raw]
    return [t for i in items if isinstance(i, str) for p in re.split(r"[,;]", i) if (t := clean_text(p))]


def _file(url: Any) -> str | None:
    """The address as stored has spaces and Uzbek letters. Only the journal's own files are taken."""
    parts = urlsplit(url) if isinstance(url, str) else None
    if parts is None or parts.scheme != "https" or parts.hostname != FILES:
        return None
    if not parts.path.lower().endswith(".pdf"):
        return None
    return urlunsplit(("https", FILES, quote(parts.path, safe="/"), "", ""))


def parse_article(a: dict[str, Any], year: int | None, base: str) -> Record | None:
    title, abstract = clean_text(a.get("title")), clean_text(a.get("description"))
    if not isinstance(a.get("id"), int) or title is None or len(title) < MIN_TITLE:
        return None
    return Record(
        str(a["id"]),
        title=title,
        all_titles=title,
        authors=_listed(a.get("author")),
        year=year,
        url=urljoin(base, f"/magazine-article-detail/{a['id']}"),
        pdf_url=None if a.get("is_paid") else _file(a.get("file")),
        abstract=abstract if abstract and len(abstract) >= MIN_ABSTRACT else None,
        body=" ".join([abstract or "", *_listed(a.get("keys"))]),
    )


def _props(html: str) -> dict[str, Any]:
    try:
        props = json.loads(_DATA.search(html)[1])["props"]["pageProps"]  # type: ignore[index]
    except (TypeError, KeyError, ValueError) as e:
        raise HarvestError("sahifa tuzilishi o‘zgargan") from e
    if not isinstance(props, dict):
        raise HarvestError("sahifa tuzilishi o‘zgargan")
    return props


def pages(
    journal: Journal,
    client: httpx.Client,
    since: str | None = None,  # noqa: ARG001 - the site does not tell what changed
    sleep: Callable[[float], Any] = time.sleep,
) -> Iterator[Page]:
    """Every issue, one request at a time."""
    started = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        issues = _props(_get(journal, client, journal.oai_url, sleep))["magazinesData"]["magazines"]
        numbers = [int(i["id"]) for i in issues]
    except (KeyError, TypeError, ValueError) as e:
        raise HarvestError("sahifa tuzilishi o‘zgargan") from e
    for n in numbers:
        sleep(journal.delay_seconds)
        props = _props(_get(journal, client, urljoin(journal.oai_url, f"/magazine/{n}"), sleep))
        try:
            detail = props["magazineDetail"]
            # «2025, Dekabr» or «Dekabr, 2025»
            found = re.search(r"\b20\d\d\b", str(detail["magazine"].get("created_at")))
            year = int(found[0]) if found else None
            articles = [a for c in detail["article_category_with_articles"] for a in c["articles"]]
            records = [r for a in articles if (r := parse_article(a, year, journal.oai_url))]
        except (KeyError, TypeError, AttributeError) as e:
            raise HarvestError("sahifa tuzilishi o‘zgargan") from e
        yield Page(records, None, None, started)


def _get(journal: Journal, client: httpx.Client, url: str, sleep: Callable[[float], Any]) -> str:
    reason = ""
    for attempt in range(ATTEMPTS):
        if attempt:
            sleep(journal.delay_seconds * 3 * attempt)
        try:
            r = client.get(url)
        except httpx.HTTPError as e:
            reason = type(e).__name__
            continue
        if r.status_code in (401, 403, 404) or r.url.path.startswith("/auth"):
            raise HarvestError(f"HTTP {r.status_code}: sahifa ochiq emas")  # refused: not asked again
        if r.status_code == 200:
            return r.text
        reason = f"HTTP {r.status_code}"
    raise HarvestError(reason)
