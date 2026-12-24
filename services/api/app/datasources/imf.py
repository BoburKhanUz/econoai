"""IMF World Economic Outlook (WEO) through the IMF's public SDMX 2.1 API (ADR-021).

Endpoints (no key; checked 2026-12-24 with User-Agent `EconoAI/0.1 (research prototype)`):

    indicators    GET https://api.imf.org/external/sdmx/2.1/codelist/IMF.RES/CL_WEO_INDICATOR/latest   (JSON)
    countries     GET https://api.imf.org/external/sdmx/2.1/codelist/IMF.RES/CL_WEO_COUNTRY/latest     (JSON)
    availability  GET .../availableconstraint/IMF.RES,WEO/<ISO3>..A/all/INDICATOR?mode=available     (JSON)
    data          GET .../data/IMF.RES,WEO/<ISO3>[+<ISO3>...].<INDICATOR>.A    (SDMX structure-specific XML)

Data are read from the structure-specific XML, not from SDMX-JSON: with several countries in one response the
JSON form lists group attributes (e.g. LATEST_ACTUAL_ANNUAL_DATA, the last year that is not an IMF projection)
without saying which country each value belongs to; the XML `<Group COUNTRY=.. INDICATOR=..>` elements do.

Values (`OBS_VALUE`) are in full units: NGDPD for Uzbekistan 2024 is 121352102000 (US dollars) with
`SCALE="9"`, which is only the display multiplier (the IMF DataMapper shows the same value as 121.352
billions). Values are never rescaled here. Years after LATEST_ACTUAL_ANNUAL_DATA are IMF staff projections.

The IMF's `www.imf.org/external/datamapper/api` is not used: it answers HTTP 403 to this User-Agent (ADR-021).
Terms: https://www.imf.org/en/about/copyright-and-terms ("Special Terms for Statistical Data"), attribution
"Source: International Monetary Fund, World Economic Outlook (WEO), <link to the dataset>".

Pure parsing and the HTTP client live here; caching and dataset creation are in `imf_service.py`.
"""

import asyncio
import json
import math
import re
import unicodedata
import xml.etree.ElementTree as ET  # noqa: S405 - see parse_data(): DOCTYPE rejected; expat guards entities
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx

API_BASE = "https://api.imf.org/external/sdmx/2.1"
FLOW = "IMF.RES,WEO"
INDICATORS_URL = f"{API_BASE}/codelist/IMF.RES/CL_WEO_INDICATOR/latest"
COUNTRIES_URL = f"{API_BASE}/codelist/IMF.RES/CL_WEO_COUNTRY/latest"
AVAILABILITY_URL = API_BASE + "/availableconstraint/" + FLOW + "/{country}..A/all/INDICATOR?mode=available"
DATA_URL = API_BASE + "/data/" + FLOW + "/{countries}.{indicator}.A"
XML_ACCEPT = "application/vnd.sdmx.structurespecificdata+xml;version=2.1"

PUBLISHER = "International Monetary Fund"
TITLE = "World Economic Outlook (WEO)"
DATASET_URL = "https://data.imf.org/en/datasets/IMF.RES:WEO"
TERMS_URL = "https://www.imf.org/en/about/copyright-and-terms"
LICENSE = "IMF Copyright and Usage — Special Terms for Statistical Data"
# The attribution the IMF terms ask for, in their own wording ("Source: International Monetary Fund, Database
# Name, <<link to the dataset>>").
ATTRIBUTION = f"Source: {PUBLISHER}, {TITLE}, {DATASET_URL}"

CODE_RE = re.compile(r"^[A-Z][A-Z0-9_]{0,31}$")
ISO3_RE = re.compile(r"^[A-Z]{3}$")
YEAR_RE = re.compile(r"^\d{4}$")
MAX_BYTES = 20 * 1024 * 1024  # codelists are ~0.2 MB, one indicator for 30 countries well under 1 MB
MAX_META_TEXT = 1500
MAX_RETRY_AFTER = 10.0

# Attributes kept per (country, indicator) group / series and for the indicator group, as published.
COUNTRY_META = {
    "LATEST_ACTUAL_ANNUAL_DATA": "latest_actual",
    "COUNTRY_UPDATE_DATE": "country_update_date",
    "SCALE": "scale",
    "METHODOLOGY": "methodology",
    "METHODOLOGY_NOTES": "methodology_notes",
    "HISTORICAL_DATA_SOURCE": "historical_data_source",
    "BASE_YEAR": "base_year",
    "PRIMARY_DOMESTIC_CURRENCY": "currency",
    "BASIS_OF_PROJECTIONS": "basis_of_projections",
}
INDICATOR_META = {"SERIES_NAME": "series_name", "UNIT": "unit_code", "TOPIC": "topic", "KEYWORDS": "keywords"}
DATASET_META = {
    "UPDATE_DATE": "update_date",
    "PUBLICATION_DATE": "publication_date",
    "SUGGESTED_CITATION": "suggested_citation",
    "LICENSE": "license_attribute",
}


class ImfError(Exception):
    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind  # bad_request | not_found | unavailable
        self.message = message


@dataclass
class CatalogEntry:
    code: str
    name: str
    description: str


@dataclass
class Country:
    code: str
    name: str


@dataclass
class Observation:
    iso3: str
    year: int
    value: float | None


@dataclass
class IndicatorData:
    code: str
    name: str
    observations: list[Observation]
    request_url: str
    retrieved_at: datetime
    countries: dict[str, dict[str, str]] = field(default_factory=dict)  # iso3 -> COUNTRY_META values
    meta: dict[str, str] = field(default_factory=dict)  # INDICATOR_META values
    dataset: dict[str, str] = field(default_factory=dict)  # DATASET_META values
    non_numeric: int = 0  # observations whose value is not a finite number (left empty)
    skipped: int = 0  # series of another indicator / frequency or periods that are not a year (not used)

    def latest_actual(self, iso3: str) -> int | None:
        v = self.countries.get(iso3, {}).get("latest_actual", "")
        return int(v) if YEAR_RE.match(v) else None


# --- text helpers ---------------------------------------------------------------------------------------

_SPACES = re.compile(r"\s+")


def clean_text(v: Any) -> str:
    return _SPACES.sub(" ", str(v or "")).strip()


def fold(text: str) -> str:
    return _SPACES.sub(" ", unicodedata.normalize("NFC", text).casefold()).strip()


# --- validation -----------------------------------------------------------------------------------------


def validate_code(code: str) -> None:
    if not CODE_RE.match(code):
        raise ImfError("bad_request", f"IMF WEO ko‘rsatkich kodi noto‘g‘ri: {code} (masalan NGDP_RPCH).")


def validate_countries(countries: list[str]) -> None:
    if not countries:
        raise ImfError("bad_request", "Kamida bitta mamlakat kodini kiriting (masalan UZB).")
    bad = [c for c in countries if not ISO3_RE.match(c)]
    if bad:
        raise ImfError("bad_request", f"Mamlakat kodi ISO3 bo‘lishi kerak (masalan UZB): {', '.join(bad)}.")


# --- structure (JSON) -----------------------------------------------------------------------------------


def _codes(payload: Any, what: str) -> list[dict]:
    try:
        codes = payload["data"]["codelists"][0]["codes"]
    except (KeyError, IndexError, TypeError) as e:
        raise ImfError("unavailable", f"IMF {what} ro‘yxati kutilmagan formatda keldi.") from e
    out = [c for c in codes if isinstance(c, dict) and isinstance(c.get("id"), str)]
    if not out:
        raise ImfError("unavailable", f"IMF {what} ro‘yxati bo‘sh keldi.")
    return out


def parse_indicators(payload: Any) -> list[CatalogEntry]:
    return [
        CatalogEntry(
            code=c["id"],
            name=clean_text(c.get("name")) or c["id"],
            description=clean_text(c.get("description"))[:MAX_META_TEXT],
        )
        for c in _codes(payload, "ko‘rsatkichlar")
    ]


def parse_countries(payload: Any) -> list[Country]:
    """Countries only (ISO3 codes); country groups such as G001 (world) or U019 are left out."""
    return [
        Country(c["id"], clean_text(c.get("name")) or c["id"])
        for c in _codes(payload, "mamlakatlar")
        if ISO3_RE.match(c["id"])
    ]


def parse_availability(payload: Any) -> set[str]:
    """Indicator codes with data for the constrained key (actual availability, not the whole codelist)."""
    try:
        regions = payload["data"]["contentConstraints"][0]["cubeRegions"]
    except (KeyError, IndexError, TypeError) as e:
        raise ImfError("unavailable", "IMF mavjudlik ma’lumoti kutilmagan formatda keldi.") from e
    out: set[str] = set()
    for region in regions or []:
        if not isinstance(region, dict) or region.get("isIncluded") is False:
            continue
        for kv in region.get("keyValues") or []:
            if isinstance(kv, dict) and kv.get("id") == "INDICATOR":
                out.update(v for v in kv.get("values") or [] if isinstance(v, str))
    return out


def _stem(word: str) -> str:
    """English plural -> singular, only for matching ("prices" finds "Consumer price index")."""
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def search_catalog(
    entries: list[CatalogEntry], query: str, available: set[str] | None = None, limit: int = 20
) -> tuple[int, list[CatalogEntry]]:
    """(total matches, first `limit`). Every word (plural "s" ignored) must occur in the code, name or
    description. Ranking: exact code, then indicators with data for the chosen country, then matches in the
    name before matches only in the description, then the earlier the words occur in the name ("gdp" puts
    "Gross domestic product (GDP), ..." before "..., Percent of GDP"), then shorter names, then list order."""
    q = fold(query)
    if not q:
        return 0, []
    words = [_stem(w) for w in q.split(" ")]
    scored = []
    for i, e in enumerate(entries):
        code, name, desc = fold(e.code), fold(e.name), fold(e.description)
        if not all(w in code or w in name or w in desc for w in words):
            continue
        exact = 0 if q in (code, code.replace("_", " ")) else 1
        avail = 0 if available is None or e.code in available else 1
        in_name = 0 if all(w in code or w in name for w in words) else 1
        pos = max((name.find(w) for w in words), default=0) if not in_name else len(name)
        scored.append((exact, avail, in_name, pos, len(e.name), i, e))
    scored.sort(key=lambda s: s[:6])
    return len(scored), [s[-1] for s in scored[:limit]]


# --- data (XML) -----------------------------------------------------------------------------------------


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _number(v: str | None) -> float | None:
    if v is None or not v.strip():
        return None
    try:
        x = float(v)
    except ValueError:
        return None
    return x if math.isfinite(x) else None


def _pick(attrs: dict[str, str], keys: dict[str, str]) -> dict[str, str]:
    return {
        ours: clean_text(attrs[k])[:MAX_META_TEXT] for k, ours in keys.items() if clean_text(attrs.get(k))
    }


def parse_data(
    code: str, body: bytes | str, *, request_url: str = "", retrieved_at: datetime | None = None
) -> IndicatorData:
    text = body.decode("utf-8", errors="replace") if isinstance(body, bytes) else body
    # Python's expat (>= 2.4.1) limits entity expansion and ElementTree never fetches external entities;
    # SDMX-ML has no DTD. Reject any DOCTYPE outright to be safe (same rule as the arXiv connector).
    if "<!DOCTYPE" in text[:1000].upper():
        raise ImfError("unavailable", "IMF javobi kutilmagan formatda (DOCTYPE).")
    try:
        root = ET.fromstring(text)  # noqa: S314 - DOCTYPE rejected above
    except ET.ParseError as e:
        raise ImfError("unavailable", "IMF javobi kutilmagan formatda (XML o‘qilmadi).") from e
    if _local(root.tag) != "StructureSpecificData":
        raise ImfError("unavailable", f"IMF javobi kutilmagan formatda ({_local(root.tag)}).")
    dataset: dict[str, str] = {}
    countries: dict[str, dict[str, str]] = {}
    meta: dict[str, str] = {}
    obs: list[Observation] = []
    non_numeric = skipped = 0
    series_seen = False
    for el in root.iter():
        tag = _local(el.tag)
        if tag == "DataSet":
            dataset = _pick(el.attrib, DATASET_META)
        elif tag == "Group" and el.get("INDICATOR") == code:
            if el.get("COUNTRY"):
                countries.setdefault(el.get("COUNTRY", ""), {}).update(_pick(el.attrib, COUNTRY_META))
            else:
                meta.update(_pick(el.attrib, INDICATOR_META))
        elif tag == "Series":
            iso3 = el.get("COUNTRY", "")
            if el.get("INDICATOR") != code or el.get("FREQUENCY") != "A" or not ISO3_RE.match(iso3):
                skipped += 1
                continue
            series_seen = True
            countries.setdefault(iso3, {}).update(_pick(el.attrib, COUNTRY_META))
            for o in el:
                if _local(o.tag) != "Obs":
                    continue
                period = o.get("TIME_PERIOD", "")
                if not YEAR_RE.match(period):
                    skipped += 1
                    continue
                value = _number(o.get("OBS_VALUE"))
                if value is None:
                    non_numeric += 1
                obs.append(Observation(iso3, int(period), value))
    if not series_seen:
        raise ImfError(
            "not_found",
            f"IMF WEO: «{code}» ko‘rsatkichi tanlangan mamlakat(lar) uchun topilmadi (ma’lumot yo‘q).",
        )
    return IndicatorData(
        code=code,
        name=meta.get("series_name") or code,
        observations=obs,
        request_url=request_url,
        retrieved_at=retrieved_at or datetime.now(UTC),
        countries={c: m for c, m in countries.items() if ISO3_RE.match(c)},
        meta=meta,
        dataset=dataset,
        non_numeric=non_numeric,
        skipped=skipped,
    )


def data_url(code: str, countries: list[str]) -> str:
    return DATA_URL.format(countries="+".join(sorted(set(countries))), indicator=code)


# --- HTTP client ----------------------------------------------------------------------------------------


class ImfClient:
    def __init__(
        self,
        *,
        user_agent: str,
        timeout_seconds: float = 30.0,
        retries: int = 2,
        backoff_seconds: float = 1.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.user_agent = user_agent
        self.timeout = timeout_seconds
        self.retries = retries
        self.backoff = backoff_seconds
        self.transport = transport

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=self.timeout,
            headers={"User-Agent": self.user_agent},
            transport=self.transport,
            follow_redirects=True,
        )

    def _wait(self, attempt: int, r: httpx.Response | None) -> float:
        wait = self.backoff * (2**attempt)
        retry_after = r.headers.get("Retry-After", "") if r is not None else ""
        if retry_after.strip().isdigit():  # the API's own back-off wins, within reason
            wait = max(wait, min(float(retry_after), MAX_RETRY_AFTER))
        return wait

    async def _get(self, url: str, accept: str) -> bytes:
        last = "javob yo‘q"
        async with self._client() as client:
            for attempt in range(self.retries + 1):
                r = None
                try:
                    r = await client.get(url, headers={"Accept": accept})
                    if r.status_code == 404:
                        raise ImfError("not_found", "IMF: so‘ralgan ma’lumot topilmadi (HTTP 404).")
                    if r.status_code >= 500 or r.status_code == 429:
                        last = f"HTTP {r.status_code}"
                    elif r.status_code >= 400:
                        raise ImfError("bad_request", f"IMF so‘rovni rad etdi (HTTP {r.status_code}).")
                    elif len(r.content) > MAX_BYTES:
                        raise ImfError("unavailable", "IMF javobi juda katta — olinmadi.")
                    else:
                        return r.content
                except httpx.HTTPError as e:
                    last = type(e).__name__
                if attempt < self.retries:
                    await asyncio.sleep(self._wait(attempt, r))
        raise ImfError("unavailable", f"IMF (api.imf.org) javob bermadi ({last}).")

    async def _json(self, url: str) -> Any:
        body = await self._get(url, "application/json")
        try:
            return json.loads(body)
        except ValueError as e:
            raise ImfError("unavailable", "IMF javobi JSON emas.") from e

    async def indicators(self) -> list[CatalogEntry]:
        return parse_indicators(await self._json(INDICATORS_URL))

    async def countries(self) -> list[Country]:
        return parse_countries(await self._json(COUNTRIES_URL))

    async def availability(self, country: str) -> set[str]:
        validate_countries([country])
        return parse_availability(await self._json(AVAILABILITY_URL.format(country=country)))

    async def indicator(self, code: str, countries: list[str]) -> IndicatorData:
        """The whole annual series (all years, projections included) of one indicator for the countries."""
        validate_code(code)
        validate_countries(countries)
        url = data_url(code, countries)
        body = await self._get(url, XML_ACCEPT)
        return parse_data(code, body, request_url=url)
