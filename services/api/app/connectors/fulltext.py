"""Full text of open-access works (ADR-032): download the open PDF, take its text, pick the passages.

Only addresses the databases give as open access are read. The download is polite and bounded: our own
User-Agent, the site's robots.txt, one attempt, a size and a time limit. A site that refuses is left alone and
the abstract is used. Addresses come from outside, so every hop must be a public host (no internal network).
"""

import asyncio
import ipaddress
import json
import logging
import re
import socket
import textwrap
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import islice
from typing import Any, Protocol
from urllib.parse import urljoin, urlsplit
from urllib.request import getproxies
from urllib.robotparser import RobotFileParser

import httpx
from sqlalchemy.orm import Session

from app.connectors.cache import cache_key, get_payload, put_payload
from app.connectors.pdf_text import PdfTextError, extract, extract_issue
from app.connectors.types import Work
from app.connectors.uzbek import has_root, roots, to_latin
from app.journals.collection import Article, split

log = logging.getLogger(__name__)
SOURCE = "fulltext"
MAX_REDIRECTS = 5
ROBOTS_TTL = 24 * 3600
ISSUE_SECONDS = 300.0  # a whole issue is read behind the answer, not while a person waits
MIN_TEXT = 1500  # characters; less means a scan or a cover page
PASSAGE, MAX_PASSAGES = 700, 3
_ISSUE_PART = re.compile(r"(https://[^#]+)#page=(\d+)")
_ZENODO = re.compile(r"10\.5281/zenodo\.(\d+)")
_REFERENCES = re.compile(
    r"^\s*(?:\d+[.)]?\s*)?(?:references|bibliography|literature cited|"
    r"(?:foydalanilgan\s+)?adabiyotlar(?:\s+ro['‘’ʻ]yxati)?|(?:фойдаланилган\s+)?адабиётлар(?:\s+рўйхати)?|"
    r"список\s+(?:использованной\s+)?литературы|литература)\s*[:.]?\s*$",
    re.IGNORECASE | re.MULTILINE,
)
_CONCLUSION = re.compile(
    r"^[\s\d.)IVX]*(?:conclusions?|concluding\s+remarks|xulosa(?:lar)?|хулоса(?:лар)?|заключение|выводы)\b",
    re.IGNORECASE | re.MULTILINE,
)
_CONTENTS = re.compile(r"(?:…|\.{4,}|(?:\. ){4,}).*(?:…|\.{4,}|(?:\. ){4,})")  # dotted lines to page numbers
_FINDINGS = re.compile(
    r"\b(?:results? (?:show|suggest|indicate|reveal)|we (?:find|found)|findings?|conclu\w+|coefficient|"
    r"significant\w*|xulosa\w*|natija\w*|aniqlandi|ko'rsatdi|ko'rsatadi|tahlil shuni|koeffitsi\w+)",
)
_FIGURES = re.compile(r"\d+(?:[.,]\d+)?\s?(?:%|foiz|percent|barobar|baravar|times\b)|\bp\s?<\s?0")


class FullTextError(Exception):
    """The full text can not be read; the abstract is used instead."""


@dataclass
class FullText:
    url: str
    license: str | None
    pages: list[str]
    retrieved_at: datetime


@dataclass
class Passage:
    page: int
    text: str


class Memory(Protocol):
    """Texts kept for good (app/search/memory.py)."""

    def load(self, key: str) -> FullText | None: ...

    def save(self, key: str, w: Work, t: FullText) -> bool: ...


def text_key(w: Work) -> str:
    return cache_key(SOURCE, "pdf", {"id": w.doi or w.pdf_url})


def _addresses(host: str) -> list[str]:
    return [str(i[4][0]) for i in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)]


def _public(address: str) -> bool:
    try:
        return ipaddress.ip_address(address.split("%")[0]).is_global
    except ValueError:
        return False


def issue_part(pdf_url: str | None) -> tuple[str, int] | None:
    """(the file, the page) for an article inside a whole issue: «…/issue.pdf#page=26» (ADR-048)."""
    m = _ISSUE_PART.fullmatch(pdf_url or "")
    return (m[1], int(m[2])) if m else None


def part_payload(file: str, article: Article, licence: str | None) -> dict[str, Any]:
    """An article of a whole issue as it is kept in the cache: page numbers stay those of the file."""
    pages = [""] * (article.first - 1) + article.text
    return {"url": f"{file}#page={article.first}", "license": licence, "pages": pages}


class FullTextReader:
    def __init__(
        self,
        *,
        user_agent: str,
        max_bytes: int = 25 * 1024 * 1024,
        timeout_seconds: float = 12.0,
        ttl_hours: float = 72.0,
        session_factory: Callable[[], Session] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        resolve: Callable[[str], list[str]] = _addresses,
        extractor: Callable[[bytes], Awaitable[list[str]]] = extract,
        issue_extractor: Callable[[bytes], Awaitable[list[str]]] = extract_issue,
        memory: Memory | None = None,
    ):
        self.user_agent, self.max_bytes, self.timeout_seconds = user_agent, max_bytes, timeout_seconds
        self.ttl_hours, self.session_factory = ttl_hours, session_factory
        self._transport, self._resolve, self._extract = transport, resolve, extractor
        self.memory, self._extract_issue = memory, issue_extractor
        self._parsing = asyncio.Semaphore(2)  # PDF text takes processor time and memory
        self._robots: dict[str, tuple[float, RobotFileParser]] = {}
        self._issues: dict[str, asyncio.Task[dict[str, FullText]]] = {}  # whole issues being read now

    # --- what can be read ---

    @staticmethod
    def readable(w: Work) -> bool:
        return bool(w.pdf_url or _ZENODO.fullmatch(w.doi or ""))

    async def read(self, w: Work) -> FullText | None:
        """The text of the open PDF, or None. Never raises for a bad address, site or file."""
        if not self.readable(w):
            return None
        key = text_key(w)
        if (known := await self._remembered(key)) is not None:
            return known
        if (hit := await self._cached(key)) is not None:
            await self._remember(key, w, hit)
            return hit
        try:
            async with asyncio.timeout(self.timeout_seconds):
                part = issue_part(w.pdf_url)
                text = await (self._from_issue(part[0], w) if part else self._read(w))
        except (
            FullTextError,
            PdfTextError,
            TimeoutError,
            httpx.HTTPError,
            httpx.InvalidURL,
            ValueError,
        ) as e:
            log.info("full text not read (%s): %s", w.doi or w.pdf_url, str(e) or type(e).__name__)
            return await self._cached(key, stale=True)
        await self._store(key, text)
        await self._remember(key, w, text)
        return text

    async def _read(self, w: Work) -> FullText:
        async with httpx.AsyncClient(
            transport=self._transport,
            headers={"User-Agent": self.user_agent},
            timeout=httpx.Timeout(self.timeout_seconds, connect=5.0),
            follow_redirects=False,
        ) as client:
            url, licence, official = w.pdf_url, w.license, False
            if m := _ZENODO.fullmatch(w.doi or ""):
                url, licence = await self._zenodo(client, m.group(1))
                official = True  # Zenodo's documented API, made for programs
            if not url:
                raise FullTextError("no address")
            data = await self._download(client, url, robots=not official)
        if b"%PDF" not in data[:1024]:
            raise FullTextError("not a PDF")
        async with self._parsing:
            pages = own_pages(await self._extract(data), w.title)
        text = "".join(pages)
        if len(text.strip()) < MIN_TEXT or sum(c.isalpha() for c in text) < len(text) * 0.5:
            raise FullTextError("no usable text layer")
        return FullText(url, licence, pages, datetime.now(UTC))

    async def _from_issue(self, file: str, w: Work) -> FullText:
        """An article of a whole issue. The file is large: when it does not come in the time a person waits,
        the reading goes on behind, every article of it is kept in the cache, and the next question about any
        of them has the text at once. Several articles of one issue wait for the same reading."""
        task = self._issues.get(file)
        if task is None:
            task = self._issues[file] = asyncio.create_task(self._read_issue(file, w.license))
            task.add_done_callback(lambda t: (self._issues.pop(file, None), t.cancelled() or t.exception()))
        text = (await asyncio.shield(task)).get(text_key(w))
        if text is None:
            raise FullTextError("the article is not in the issue")
        return text

    async def _read_issue(self, file: str, licence: str | None) -> dict[str, FullText]:
        async with asyncio.timeout(ISSUE_SECONDS):
            async with httpx.AsyncClient(
                transport=self._transport,
                headers={"User-Agent": self.user_agent},
                timeout=httpx.Timeout(60.0, connect=5.0),
                follow_redirects=False,
            ) as client:
                data = await self._download(client, file, robots=True)
            if b"%PDF" not in data[:1024]:
                raise FullTextError("not a PDF")
            async with self._parsing:
                articles = await asyncio.to_thread(split, await self._extract_issue(data))
        at, out = datetime.now(UTC), {}
        for a in articles:
            p = part_payload(file, a, licence)
            out[cache_key(SOURCE, "pdf", {"id": p["url"]})] = FullText(p["url"], licence, p["pages"], at)
        for key, text in out.items():
            await self._store(key, text)
        return out

    async def _zenodo(self, client: httpx.AsyncClient, record: str) -> tuple[str, str | None]:
        body = json.loads(
            await self._download(client, f"https://zenodo.org/api/records/{record}", robots=False)
        )
        meta = body.get("metadata") or {}
        if meta.get("access_right", "open") != "open":
            raise FullTextError("record is not open")
        for f in body.get("files") or []:
            if str(f.get("key", "")).lower().endswith(".pdf") and (f.get("links") or {}).get("self"):
                return f["links"]["self"], (meta.get("license") or {}).get("id")
        raise FullTextError("record has no PDF")

    # --- download ---

    async def _check_host(self, url: str) -> None:
        parts = urlsplit(url)
        host = parts.hostname or ""
        if parts.scheme not in ("http", "https") or parts.port not in (None, 80, 443) or parts.username:
            raise FullTextError("address not allowed")
        if re.fullmatch(r"[\d.]+|.*:.*", host):
            addresses = [host]
        elif "." not in host:  # a container or machine name of our own network
            raise FullTextError("address not allowed")
        else:
            try:
                addresses = await asyncio.to_thread(self._resolve, host)
            except OSError as e:
                if getproxies().get("https"):  # names are resolved by the proxy, which guards its network
                    return
                raise FullTextError("unknown host") from e
        if not addresses or not all(_public(a) for a in addresses):
            raise FullTextError("address not allowed")

    @staticmethod
    def _check_peer(resp: httpx.Response) -> None:
        """The name may resolve differently at connection time; behind a proxy the peer is the proxy."""
        stream = resp.extensions.get("network_stream")
        peer = stream.get_extra_info("server_addr") if stream is not None else None
        if peer and not getproxies() and not _public(str(peer[0])):
            raise FullTextError("address not allowed")

    async def _allowed(self, client: httpx.AsyncClient, url: str) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        known = self._robots.get(origin)
        if known is None or time.monotonic() - known[0] > ROBOTS_TTL:
            rules = RobotFileParser()
            resp = await client.get(f"{origin}/robots.txt", follow_redirects=False)
            self._check_peer(resp)
            if resp.status_code >= 500:
                rules.disallow_all = True
            elif resp.status_code >= 300 or "html" in resp.headers.get("content-type", ""):
                rules.allow_all = True  # no rules published
            else:
                rules.parse(resp.text[:200_000].splitlines())
            known = self._robots[origin] = (time.monotonic(), rules)
        return known[1].can_fetch(self.user_agent, url)

    async def _download(self, client: httpx.AsyncClient, url: str, *, robots: bool) -> bytes:
        for _ in range(MAX_REDIRECTS + 1):
            await self._check_host(url)
            if robots and not await self._allowed(client, url):
                raise FullTextError("robots.txt does not allow it")
            async with client.stream("GET", url) as resp:
                self._check_peer(resp)
                if resp.is_redirect:
                    url = urljoin(url, resp.headers.get("location", ""))
                    continue
                if resp.status_code != 200:
                    raise FullTextError(f"HTTP {resp.status_code}")
                data = bytearray()
                async for chunk in resp.aiter_bytes():
                    data += chunk
                    if len(data) > self.max_bytes:
                        raise FullTextError("file too large")
                return bytes(data)
        raise FullTextError("too many redirects")

    # --- memory: a failure of it is only a text to be downloaded again ---

    async def _remembered(self, key: str) -> FullText | None:
        if self.memory is None:
            return None
        try:
            return await asyncio.to_thread(self.memory.load, key)
        except Exception:  # noqa: BLE001
            log.warning("article memory read failed", exc_info=True)
            return None

    async def _remember(self, key: str, w: Work, t: FullText) -> None:
        if self.memory is None:
            return
        try:
            await asyncio.to_thread(self.memory.save, key, w, t)
        except Exception:  # noqa: BLE001 - the text itself was read
            log.warning("article memory write failed", exc_info=True)

    # --- cache: the real text with its date, like every connector answer ---

    async def _cached(self, key: str, stale: bool = False) -> FullText | None:
        def load() -> FullText | None:
            with self.session_factory() as db:  # type: ignore[misc]
                hit = get_payload(db, key, allow_stale=stale)
            if hit is None:
                return None
            p, at = hit
            return FullText(p["url"], p.get("license"), p["pages"], at)

        if self.session_factory is None:
            return None
        try:
            return await asyncio.to_thread(load)
        except Exception:  # noqa: BLE001 - a broken cache is a cache miss
            log.warning("full text cache read failed", exc_info=True)
            return None

    async def _store(self, key: str, t: FullText) -> None:
        def save() -> None:
            payload: dict[str, Any] = {"url": t.url, "license": t.license, "pages": t.pages}
            with self.session_factory() as db:  # type: ignore[misc]
                put_payload(db, key, SOURCE, payload, self.ttl_hours, t.url)

        if self.session_factory is None:
            return
        try:
            await asyncio.to_thread(save)
        except Exception:  # noqa: BLE001 - the text itself was read
            log.warning("full text cache write failed", exc_info=True)


# --- passages -------------------------------------------------------------------------------------


def _windows(page: str) -> list[str]:
    text = re.sub(r"(\w)-\s*\n\s*(?=[a-zа-яўқғҳ])", r"\1", page.replace("\r", ""))
    sentences = re.split(r"(?<=[.!?…])\s+(?=[\"«“(]?[A-ZА-ЯЎҚҒҲ0-9])", " ".join(text.split()))
    out, current = [], ""
    for sentence in sentences:
        # A table or a page without sentence ends is cut at spaces.
        for part in textwrap.wrap(sentence, PASSAGE) if len(sentence) > PASSAGE else [sentence]:
            if current and len(current) + len(part) + 1 > PASSAGE:
                out.append(current)
                current = ""
            current = f"{current} {part}".strip()
    return [w for w in [*out, current] if len(w) >= 120]


_KEYWORDS = re.compile(
    r"kalit\s+so['‘’ʻʼ`]?z|tayanch\s+(?:so['‘’ʻʼ`]?z|ibora)|key\s?words|ключевые\s+слова|калит\s+сўз",
    re.IGNORECASE,
)
ISSUE_ARTICLES = 3  # first pages of articles in one file that make it a whole issue


def _first_pages(pages: list[str]) -> list[int]:
    """Indexes of the pages on which an article begins: with its keywords, in however many languages."""
    marked = [i for i, p in enumerate(pages) if _KEYWORDS.search(p)]
    return [i for n, i in enumerate(marked) if n == 0 or i - marked[n - 1] > 1]


def own_pages(pages: list[str], title: str) -> list[str]:
    """The address of an article sometimes gives the whole issue of the journal: the words of its other
    authors must not be cited as this work (real article, 2026-12-31). The pages of the others are emptied, so
    page numbers stay right. Nothing is left when the article is not found in the issue."""
    starts = _first_pages(pages)
    if len(starts) < ISSUE_ARTICLES:
        return pages

    def letters(text: str) -> str:
        return re.sub(r"[^a-z0-9]", "", to_latin(text))

    name = letters(title)[:60]
    named = [i for i, p in enumerate(pages) if name and name in letters(p)]
    # The table of contents names it too; the article itself begins where its keywords are.
    begin = next((i for i in named if i in starts), next((i for i in named if i + 1 in starts), None))
    if begin is None:
        return []
    end = next((s for s in starts if s > begin + 1), len(pages))
    return [p if begin <= i < end else "" for i, p in enumerate(pages)]


def says_often(pages: list[str], names: list[str], times: int) -> bool:
    """Whether at least `times` parts of the text speak about the concept."""
    parts = (w for page in pages for w in _windows(page))
    return len(list(islice((w for w in parts if coverage(to_latin(w), [names]) >= 1), times))) == times


def coverage(text_latin: str, concepts: list[list[str]]) -> float:
    """How many concepts the text mentions. A concept is its names in any language and script; the best
    matching name counts, partly when only some of its words occur."""
    total = 0.0
    for names in concepts:
        parts = [rs for n in names if (rs := roots(n))]
        total += max((sum(has_root(text_latin, r) for r in rs) / len(rs) for rs in parts), default=0.0)
    return total


def passages(pages: list[str], concepts: list[list[str]], limit: int = MAX_PASSAGES) -> list[Passage]:
    """The parts of the text closest to the question: most of its concepts, then statements of results and the
    end of the work, where conclusions are. One of them is from the conclusion itself when the work has one:
    there the authors say what they found and on what condition (ADR-045). The table of contents and the
    references are not read."""
    scored: list[tuple[float, int, Passage]] = []
    # An article inside a whole issue has the page numbers of the file: its beginning is its own first page.
    before_it = next((i for i, p in enumerate(pages) if p.strip()), 0)
    total = len(pages) - before_it
    concluded: int | None = None  # index in `scored` from which the parts are of the conclusion
    for number, page in enumerate(pages, 1):
        place = number - before_it
        end = _REFERENCES.search(page) if place > total / 2 else None
        text = page[: end.start()] if end else page
        # The last such heading: «Conclusion» may also end a chapter.
        heads = list(_CONCLUSION.finditer(text)) if place > total / 2 else []
        if heads:
            before = _windows(text[: heads[-1].start()])
            parts = [*before, *_windows(text[heads[-1].start() :])]
        else:
            before, parts = [], _windows(text)
        for i, w in enumerate(parts):
            if heads and i == len(before):
                concluded = len(scored)
            latin = to_latin(w)
            found = coverage(latin, concepts)
            if found and not _CONTENTS.search(w):
                results = min(len(_FINDINGS.findall(latin)), 2)
                # «grew by 12.5 percent» says more than «grew»: the answer needs the figure.
                figures = 0.5 if _FIGURES.search(latin) else 0.0
                late = 0.5 if place > total * 0.7 else 0.0
                scored.append((found + 0.5 * results + figures + late, -len(scored), Passage(number, w)))
        if end:
            break
    best = sorted(scored, key=lambda s: (-s[0], -s[1]))[:limit]
    conclusion = scored[concluded:] if concluded is not None else []
    if conclusion and len(best) > 1 and not any(s in conclusion for s in best):
        best[-1] = max(conclusion, key=lambda s: (s[0], s[1]))
    return [p for _, _, p in sorted(best, key=lambda s: -s[1])]
