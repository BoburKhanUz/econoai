"""Harvesting journals over OAI-PMH, the protocol their sites (OJS) offer for exactly this (ADR-039).

Only descriptions are kept: title, authors, abstract, keywords, DOI, licence and links. The text of an article
is read later from the journal's own PDF, and only when the record itself carries a Creative Commons licence.
"""

import logging
import re
import time
import xml.etree.ElementTree as ET  # noqa: S405 - see parse_page(): a DOCTYPE is refused
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.connectors.text import clean_text
from app.connectors.types import normalize_doi

log = logging.getLogger(__name__)
OAI = "{http://www.openarchives.org/OAI/2.0/}"
DC = "{http://purl.org/dc/elements/1.1/}"
MIN_ABSTRACT, MIN_TITLE = 80, 12  # shorter ones are test entries: «de», «dcw»
ATTEMPTS = 4
CROSSREF = "https://api.crossref.org/works"
MAX_PAGES = 2000  # a site that never ends its list
_BAD_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
_CC = re.compile(r"creativecommons\.org/(?:licenses|publicdomain)/([a-z-]+)/([\d.]+)")
_LANGUAGE = {"uzb": "uz", "uz": "uz", "rus": "ru", "ru": "ru", "eng": "en", "en": "en"}


@dataclass(frozen=True)
class Journal:
    key: str
    name: str
    oai_url: str  # the list of articles
    delay_seconds: float  # between requests; the site's Crawl-delay when it has one
    doi_prefix: str = ""  # the publisher's own; some of its DOIs were never registered
    site: str = "ojs"  # "infocom": its list is read from the site's pages (app/journals/infocom.py)


JOURNALS = {
    j.key: j
    for j in (
        Journal(
            "ged",
            "Yashil iqtisodiyot va taraqqiyot",
            "https://yashil-iqtisodiyot-taraqqiyot.uz/journal/index.php/GED/oai",
            2.0,
            "10.55439",
        ),
        Journal(
            "iit",
            "Iqtisodiyot va innovatsion texnologiyalar",
            "https://iqtisodiyot.tsue.uz/journal/index.php/iit/oai",
            10.0,
            "10.55439",
        ),
        Journal(
            "rit",
            "Raqamli iqtisodiyot",
            "https://infocom.uz/magazine-releases",
            2.0,
            site="infocom",
        ),
    )
}


class HarvestError(Exception):
    """The journal's site did not give its list; what was saved before stays."""


@dataclass
class Record:
    oai_id: str
    deleted: bool = False
    title: str = ""
    all_titles: str = ""
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    doi: str | None = None
    url: str | None = None
    pdf_url: str | None = None
    license: str | None = None
    abstract: str | None = None
    body: str = ""  # every abstract and the keywords, for searching


@dataclass
class Page:
    records: list[Record]
    total: int | None
    token: str | None
    responded_at: str


def author_name(raw: str) -> str:
    """«Sharipov , Kongratbay Avezimbetovich» → «Kongratbay Avezimbetovich Sharipov»."""
    parts = [" ".join(p.split()) for p in (clean_text(raw) or "").split(",")]
    parts = [p for p in parts if p]
    return f"{parts[1]} {parts[0]}" if len(parts) == 2 else " ".join(parts)


def _texts(dc: ET.Element, tag: str) -> list[tuple[str, str]]:
    """(language, text) of every element; «uz-UZ@cyrillic» → «uz»."""
    lang = "{http://www.w3.org/XML/1998/namespace}lang"
    found = [
        ((e.get(lang) or "")[:2].lower(), " ".join((clean_text(e.text) or "").split()))
        for e in dc.iter(DC + tag)
    ]
    return [(code, text) for code, text in found if text]


def _best(texts: list[tuple[str, str]], language: str, least: int) -> str | None:
    """The one in the language of the article; authors often fill the others with anything."""
    good = [(code, t) for code, t in texts if len(t) >= least]
    return next((t for code, t in good if code == language), good[0][1] if good else None)


def parse_record(e: ET.Element) -> Record | None:
    header = e.find(OAI + "header")
    oai_id = (header.findtext(OAI + "identifier") or "").strip() if header is not None else ""
    if header is None or not oai_id:
        return None
    if header.get("status") == "deleted":
        return Record(oai_id, deleted=True)
    language = next((_LANGUAGE[t.lower()] for _, t in _texts(e, "language") if t.lower() in _LANGUAGE), "uz")
    titles, abstracts = _texts(e, "title"), _texts(e, "description")
    title = _best(titles, language, MIN_TITLE)
    if title is None:
        return None
    ids = [t for _, t in _texts(e, "identifier")]
    url = next((t for t in ids if t.startswith("http") and "/article/view/" in t), None)
    licence = next((m for _, t in _texts(e, "rights") if (m := _CC.search(t))), None)
    galley = next((t for _, t in _texts(e, "relation") if re.search(r"/article/view/\d+/\d+$", t)), None)
    if galley and licence and any("pdf" in t for _, t in _texts(e, "format")):
        # OJS shows the file at /view/ and gives it at /download/
        pdf_url = galley.replace("/article/view/", "/article/download/")
    else:
        pdf_url = None
    year = next((int(t[:4]) for _, t in _texts(e, "date") if re.match(r"(?:19|20)\d\d", t)), None)
    subjects = [t for _, t in _texts(e, "subject")]
    return Record(
        oai_id,
        title=title,
        all_titles=" ".join(dict.fromkeys(t for _, t in titles)),
        authors=[n for _, t in _texts(e, "creator") if (n := author_name(t))],
        year=year,
        doi=next((d for t in ids if (d := normalize_doi(t))), None),
        url=url,
        pdf_url=pdf_url,
        license=f"CC {licence.group(1).upper()} {licence.group(2)}" if licence else None,
        abstract=_best(abstracts, language, MIN_ABSTRACT),
        body=" ".join(dict.fromkeys([*(t for _, t in abstracts), *subjects])),
    )


def parse_page(xml: str) -> Page:
    if "<!DOCTYPE" in xml[:2000]:  # OAI-PMH has none: a web page, or entities to expand
        raise HarvestError("javob OAI-PMH emas")
    try:
        root = ET.fromstring(_BAD_XML.sub("", xml))  # noqa: S314 - DOCTYPE refused above
    except ET.ParseError as e:
        raise HarvestError(f"javob XML emas: {e}") from e
    responded = root.findtext(OAI + "responseDate") or ""
    error = root.find(OAI + "error")
    if error is not None:
        if error.get("code") == "noRecordsMatch":  # nothing new since the last time
            return Page([], 0, None, responded)
        raise HarvestError(f"{error.get('code')}: {(error.text or '')[:200]}")
    token = root.find(f".//{OAI}resumptionToken")
    size = token.get("completeListSize") if token is not None else None
    return Page(
        records=[r for e in root.iter(OAI + "record") if (r := parse_record(e))],
        total=int(size) if size and size.isdigit() else None,
        token=(token.text or "").strip() or None if token is not None else None,
        responded_at=responded,
    )


def pages(
    journal: Journal,
    client: httpx.Client,
    since: str | None = None,
    sleep: Callable[[float], Any] = time.sleep,
) -> Iterator[Page]:
    """Every page of the list, one request at a time. `since`: only what changed from that moment."""
    params: dict[str, str] = {"verb": "ListRecords", "metadataPrefix": "oai_dc"}
    if since:
        params["from"] = since
    for _ in range(MAX_PAGES):
        page = _page(journal, client, params, sleep)
        yield page
        if not page.token:
            return
        params = {"verb": "ListRecords", "resumptionToken": page.token}
        sleep(journal.delay_seconds)


def _page(
    journal: Journal, client: httpx.Client, params: dict[str, str], sleep: Callable[[float], Any]
) -> Page:
    reason = ""
    for attempt in range(ATTEMPTS):
        if attempt:
            sleep(journal.delay_seconds * 3 * attempt)
        try:
            r = client.get(journal.oai_url, params=params)
        except httpx.HTTPError as e:
            reason = type(e).__name__
            continue
        if r.status_code in (401, 403, 404):
            raise HarvestError(f"HTTP {r.status_code}")  # refused: not asked again
        if r.status_code == 200:
            return parse_page(r.content.decode("utf-8", "replace"))
        reason = f"HTTP {r.status_code}"
    raise HarvestError(reason)


def registered_dois(
    prefix: str, client: httpx.Client, sleep: Callable[[float], Any] = time.sleep
) -> set[str]:
    """The DOIs of a publisher Crossref knows. A journal prints a DOI on the page before registering it, and
    one in five never was (274 of 1328, 2026-12-29): such a link opens an error page."""
    found: set[str] = set()
    params = {"filter": f"prefix:{prefix}", "select": "DOI", "rows": "1000", "cursor": "*"}
    while True:
        r = None
        for attempt in range(ATTEMPTS + 2):
            sleep(5.0 * attempt)
            try:
                r = client.get(CROSSREF, params=params)
            except httpx.HTTPError:
                continue
            if r.status_code == 200:
                break
        if r is None or r.status_code != 200:
            raise HarvestError("Crossref javob bermadi")
        message = r.json()["message"]
        found.update(str(i["DOI"]).lower() for i in message["items"])
        if len(message["items"]) < 1000:
            return found
        params["cursor"] = message["next-cursor"]
