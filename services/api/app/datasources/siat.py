"""SIAT, the open statistics portal of the Statistics Agency of the Republic of Uzbekistan (ADR-019).

Only JSON endpoints the portal itself publishes are used; no HTML page is read or parsed:

    catalogue   GET https://api.siat.stat.uz/sdmx/json/                          (tree of all indicators)
    data        GET https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_<id>.json
                (the file the portal's own "download JSON" link points to; same file as ADR-015 / demo data)

Licence: CC BY 4.0. The JSON endpoints carry no licence field; the portal declares CC BY 4.0 in the
schema.org `Dataset` metadata of every indicator page (checked by hand for 8 indicators, ADR-015 and
ADR-019). The licence in the provenance is therefore that portal-wide declaration, a fixed constant; it is
not read per indicator at runtime.

A data file is `[{"metadata": [...], "data": [...]}]`:
- `metadata`: rows `{name_en, name_uz, value_uz, value_ru, value_en, ...}` (name, unit, periodicity,
  notes, ...); the field set differs between indicators (e.g. "Indicator name" or "Data set name").
- `data`: one row per classifier item: `Code`, `Klassifikator` (+ `_ru`, `_en`, `_uzc`) and one key per
  period: `2024` (annual), `2024-Q1` (quarterly) or `2024-M01` (monthly). Some files also carry stray
  spreadsheet columns such as `Unnamed: 26`; these are not periods, are never used and are reported.
Territorial indicators use SOATO codes: `1700` is the Republic, `17xx` the 14 regions (4 digits), longer codes
are districts and cities. Other indicators use another classifier (e.g. product groups) with their own codes.

Pure parsing lives here (also used by `scripts/make_demo_data.py`); caching and dataset creation are in
`app/datasources/siat_service.py`.
"""

import asyncio
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx

CATALOG_URL = "https://api.siat.stat.uz/sdmx/json/"
DATA_URL = "https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_{id}.json"
PAGE_URL = "https://siat.stat.uz/data/{id}/"
REPUBLIC = "1700"
MAX_ID = 10_000_000
MAX_BYTES = 30 * 1024 * 1024  # the catalogue is ~3 MB; a data file larger than this is refused

REGION_RE = re.compile(r"^17\d{2}$")  # Republic (1700) and the 14 regions; districts have longer codes
SOATO_RE = re.compile(r"^17\d{2,}$")
YEAR_RE = re.compile(r"^(\d{4})$")
QUARTER_RE = re.compile(r"^(\d{4})-Q([1-4])$")
MONTH_RE = re.compile(r"^(\d{4})-M(0[1-9]|1[0-2])$")
ROW_KEYS = {"Code", "Klassifikator", "Klassifikator_ru", "Klassifikator_en", "Klassifikator_uzc"}

# Catalogue periodicity label (Uzbek, as published) -> frequency code used for the period column.
FREQUENCY_OF = {"Yillik": "A", "Choraklik": "Q", "Oylik": "M"}
FREQUENCY_LABEL = {"A": "yillik", "Q": "choraklik", "M": "oylik"}

# Metadata fields kept in the provenance (name_en as published -> our key). The responsible officer's name,
# phone and e-mail are published too but are personal data and are deliberately not stored.
META_FIELDS = {
    "Indicator name": "name",
    "Data set name": "name",
    "Indicator identification number (code)": "code",
    "Periodicity": "periodicity",
    "Unit of measurement": "unit",
    "Last modified date": "last_modified",
    "Date of first publication": "first_published",
    "Classifiers": "classifier",
    "Official statistics preparer": "preparer",
    "Name of the organization that carried out the calculation": "preparer",
    "Name of department": "department",
    "Primary source of information": "primary_source",
    "Source": "primary_source",
    "Note": "note",
    "Calculation methodology (briefly)": "methodology_brief",
}
MAX_META_TEXT = 1500


class SiatError(Exception):
    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind  # bad_request | not_found | unavailable
        self.message = message


@dataclass
class CatalogEntry:
    id: int
    code: str
    name: str  # Uzbek (Latin)
    name_uzc: str
    name_ru: str
    name_en: str
    periodicity: str  # as published: Yillik | Choraklik | Oylik | Yangilanmaydigan
    status: str  # as published, e.g. "Yangilangan", "Muddati o'tib yangilangan"
    updated_at: str | None  # `updated_xlsx`: when the portal last uploaded the data
    category: list[str] = field(default_factory=list)  # Uzbek names of the parent groups

    @property
    def frequency(self) -> str | None:
        return FREQUENCY_OF.get(self.periodicity)


@dataclass
class Row:
    code: str
    name: str
    period: str  # normalised: "2024", "2024-Q1", "2024-01"
    value: float | None


@dataclass
class IndicatorData:
    id: int
    frequency: str  # A | Q | M
    territorial: bool  # SOATO classifier (Republic / regions)
    rows: list[Row]
    meta: dict[str, str]
    request_url: str
    retrieved_at: datetime
    skipped_columns: list[str] = field(default_factory=list)  # keys that are not periods (e.g. "Unnamed: 26")
    other_periods: int = 0  # cells of another frequency than the dominant one (not used)
    district_rows: int = 0  # district / city rows (codes longer than 4 digits), not used
    non_numeric: list[str] = field(default_factory=list)  # distinct non-numeric cell texts (set empty)

    @property
    def name(self) -> str:
        return self.meta.get("name") or f"SIAT {self.id}"

    @property
    def code(self) -> str:
        return self.meta.get("code") or str(self.id)

    @property
    def page_url(self) -> str:
        return PAGE_URL.format(id=self.id)


# --- text helpers ---------------------------------------------------------------------------------------

_APOSTROPHES = str.maketrans({c: "'" for c in "‘’ʻʼ`´′"})
_SPACES = re.compile(r"\s+")


def clean_text(v: Any) -> str:
    return _SPACES.sub(" ", str(v or "")).strip()


def fold(text: str) -> str:
    """Search form: case-folded, Uzbek apostrophe variants (o‘ oʻ o' o`) unified, spaces collapsed."""
    t = unicodedata.normalize("NFC", text).translate(_APOSTROPHES).casefold()
    return _SPACES.sub(" ", t).strip()


# --- catalogue ------------------------------------------------------------------------------------------


def parse_catalog(payload: Any) -> list[CatalogEntry]:
    """Indicators are the leaves of the published tree (nodes without children); groups give the category."""
    if not isinstance(payload, list):
        raise SiatError("unavailable", "SIAT katalogi kutilmagan formatda keldi.")
    out: list[CatalogEntry] = []

    def walk(node: dict, path: list[str]) -> None:
        kids = [c for c in node.get("children") or [] if isinstance(c, dict)]
        if kids:
            for c in kids:
                walk(c, [*path, clean_text(node.get("name_uz") or node.get("name"))])
            return
        if not isinstance(node.get("id"), int) or not node.get("period"):
            return  # an empty group, not an indicator
        out.append(
            CatalogEntry(
                id=node["id"],
                code=clean_text(node.get("code")),
                name=clean_text(node.get("name_uz") or node.get("name")),
                name_uzc=clean_text(node.get("name_uzc")),
                name_ru=clean_text(node.get("name_ru")),
                name_en=clean_text(node.get("name_en")),
                periodicity=clean_text(node.get("period")),
                status=clean_text(node.get("status")),
                updated_at=node.get("updated_xlsx") or None,
                category=path,
            )
        )

    for top in payload:
        if isinstance(top, dict):
            walk(top, [])
    if not out:
        raise SiatError("unavailable", "SIAT katalogi bo‘sh keldi.")
    return out


def search_catalog(
    entries: list[CatalogEntry], query: str, limit: int = 20
) -> tuple[int, list[CatalogEntry]]:
    """(total matches, first `limit`). A number finds the indicator id; "1.01.03" finds agency codes by
    prefix; otherwise every word must occur in one of the names (uz, uzc, ru, en). Ranking: names where
    every word starts a word come first, then shorter (more general) names, then catalogue order — so
    "aholi" puts "Doimiy aholi soni (jami)" before "Aholi jon boshiga eksport hajmi (choraklik)"."""
    q = fold(query)
    if not q:
        return 0, []
    if q.isdigit():
        hits = [e for e in entries if str(e.id) == q]
    elif re.fullmatch(r"\d+(\.\d+)+\.?", q):
        hits = [e for e in entries if e.code.startswith(q)]
    else:
        words = q.split(" ")
        starts = [re.compile(r"(?<!\w)" + re.escape(w)) for w in words]
        scored = []
        for i, e in enumerate(entries):
            names = [fold(n) for n in (e.name, e.name_uzc, e.name_ru, e.name_en) if n]
            matching = [n for n in names if all(w in n for w in words)]
            if matching:
                whole = any(all(p.search(n) for p in starts) for n in matching)
                scored.append((0 if whole else 1, min(len(n) for n in matching), i, e))
        hits = [s[-1] for s in sorted(scored, key=lambda s: s[:3])]
    return len(hits), hits[:limit]


# --- data file ------------------------------------------------------------------------------------------


def metadata(block: dict) -> dict[str, str]:
    """{name_en: value_uz} of a data file's metadata block, as published (used by make_demo_data.py)."""
    return {m["name_en"]: m["value_uz"] for m in block["metadata"]}


def by_region(block: dict) -> dict[str, dict]:
    """Rows of the 14 regions and the Republic (4-digit SOATO codes; districts have longer codes)."""
    return {str(r["Code"]): r for r in block["data"] if len(str(r["Code"])) == 4}


def _meta(block: dict) -> dict[str, str]:
    """Selected metadata (Uzbek values): first non-empty occurrence of a field wins; several notes join."""
    out: dict[str, str] = {}
    for m in block.get("metadata") or []:
        if not isinstance(m, dict):
            continue
        key = META_FIELDS.get(clean_text(m.get("name_en")).rstrip(" :"))
        value = clean_text(m.get("value_uz"))
        if not key or not value:
            continue
        if key == "note" and out.get("note") and value not in out["note"]:
            out["note"] = f"{out['note']} {value}"
        out.setdefault(key, value)
    return {k: v[:MAX_META_TEXT] for k, v in out.items()}


def _period(key: str) -> tuple[str, str] | None:
    """(frequency, normalised period) of a data-row key, or None if the key is not a period."""
    if m := YEAR_RE.match(key):
        return "A", m.group(1)
    if m := QUARTER_RE.match(key):
        return "Q", f"{m.group(1)}-Q{m.group(2)}"
    if m := MONTH_RE.match(key):
        return "M", f"{m.group(1)}-{m.group(2)}"
    return None


def _number(v: Any) -> tuple[float | None, str | None]:
    """(value, non-numeric text). Numbers pass unchanged; "1 234,5" style text is read; markers such as
    "-", "…", "x" become empty (never zero) and are returned so the report can name them."""
    if v is None or isinstance(v, bool):
        return None, None
    if isinstance(v, int | float):
        return (float(v), None) if v == v else (None, None)  # NaN -> empty
    s = clean_text(v)
    if not s:
        return None, None
    try:
        return float(s.replace("\u00a0", "").replace(" ", "").replace(",", ".")), None
    except ValueError:
        return None, s[:20]


def parse_indicator(
    indicator_id: int, payload: Any, *, request_url: str = "", retrieved_at: datetime | None = None
) -> IndicatorData:
    if not (isinstance(payload, list) and payload and isinstance(payload[0], dict)):
        raise SiatError("unavailable", f"SIAT {indicator_id}: ma’lumot fayli kutilmagan formatda.")
    block = payload[0]
    data = block.get("data")
    if not isinstance(data, list):
        raise SiatError("unavailable", f"SIAT {indicator_id}: ma’lumot fayli kutilmagan formatda.")
    meta = _meta(block)
    rows_in = [r for r in data if isinstance(r, dict) and clean_text(r.get("Code"))]
    keys: dict[str, tuple[str, str] | None] = {}
    for r in rows_in:
        for k in r:
            if k not in ROW_KEYS and k not in keys:
                keys[k] = _period(str(k))
    counts: dict[str, int] = {}
    for p in keys.values():
        if p:
            counts[p[0]] = counts.get(p[0], 0) + 1
    if not counts:
        raise SiatError("not_found", f"SIAT {indicator_id}: faylda davr ustunlari (yil/chorak/oy) topilmadi.")
    freq = max(counts, key=lambda f: (counts[f], f == "A"))
    skipped = [k for k, p in keys.items() if p is None]
    codes = [clean_text(r["Code"]) for r in rows_in]
    territorial = any(REGION_RE.match(c) for c in codes)
    rows: list[Row] = []
    other = districts = 0
    bad: dict[str, None] = {}
    for r, code in zip(rows_in, codes, strict=True):
        if territorial and not REGION_RE.match(code):
            districts += 1
            continue
        name = clean_text(r.get("Klassifikator")) or code
        for k, v in r.items():
            p = keys.get(k)
            if p is None:
                continue
            if p[0] != freq:
                other += v not in (None, "")
                continue
            value, text = _number(v)
            if text is not None:
                bad[text] = None
            rows.append(Row(code, name, p[1], value))
    return IndicatorData(
        id=indicator_id,
        frequency=freq,
        territorial=territorial,
        rows=rows,
        meta=meta,
        request_url=request_url or DATA_URL.format(id=indicator_id),
        retrieved_at=retrieved_at or datetime.now(UTC),
        skipped_columns=skipped,
        other_periods=other,
        district_rows=districts,
        non_numeric=list(bad)[:10],
    )


def period_year(period: str) -> int:
    return int(period[:4])


# --- HTTP client ----------------------------------------------------------------------------------------


def validate_id(indicator_id: int) -> None:
    if not (0 < indicator_id < MAX_ID):
        raise SiatError("bad_request", f"SIAT ko‘rsatkich raqami noto‘g‘ri: {indicator_id}.")


class SiatClient:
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
            headers={"User-Agent": self.user_agent, "Accept": "application/json"},
            transport=self.transport,
            follow_redirects=True,
        )

    async def _get_json(self, url: str, not_found: str) -> Any:
        last = "javob yo‘q"
        async with self._client() as client:
            for attempt in range(self.retries + 1):
                try:
                    r = await client.get(url)
                    if r.status_code == 404:
                        raise SiatError("not_found", not_found)
                    if r.status_code >= 500 or r.status_code == 429:
                        last = f"HTTP {r.status_code}"
                    elif r.status_code >= 400:
                        raise SiatError("bad_request", f"SIAT so‘rovni rad etdi (HTTP {r.status_code}).")
                    elif len(r.content) > MAX_BYTES:
                        raise SiatError("unavailable", "SIAT javobi juda katta — olinmadi.")
                    else:
                        try:
                            return r.json()
                        except ValueError:
                            last = "JSON emas javob"
                except httpx.HTTPError as e:
                    last = type(e).__name__
                if attempt < self.retries:
                    await asyncio.sleep(self.backoff * (2**attempt))
        raise SiatError("unavailable", f"SIAT (siat.stat.uz) javob bermadi ({last}).")

    async def catalog(self) -> list[CatalogEntry]:
        return parse_catalog(await self._get_json(CATALOG_URL, "SIAT katalogi topilmadi."))

    async def indicator(self, indicator_id: int) -> IndicatorData:
        validate_id(indicator_id)
        url = DATA_URL.format(id=indicator_id)
        payload = await self._get_json(url, f"SIAT: {indicator_id}-ko‘rsatkich topilmadi.")
        return parse_indicator(indicator_id, payload, request_url=url)
