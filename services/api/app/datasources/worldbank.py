"""World Bank indicators: API v2 first, Data360 API as fallback (Spike 02: v2 is unstable, 502s).

Data: World Development Indicators, CC BY 4.0 (https://datacatalog.worldbank.org/public-licenses).
Every import records which endpoint served it, when, and the exact request URLs (no secrets: none needed).
The v2 request is pinned to WDI (`source=2`): without it v2 also serves indicators of other World Bank
databases (e.g. Global Economic Monitor), which would then be mislabelled as WDI in the provenance.
Only annual observations are kept; anything else (e.g. `2020Q1`, `2020M01`) is counted and reported.
"""

import asyncio
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

import httpx

V2_BASE = "https://api.worldbank.org/v2"
DATA360_BASE = "https://data360api.worldbank.org/data360"
LICENSE = "CC BY 4.0"
WDI_SOURCE_ID = "2"
CODE_RE = re.compile(r"^[A-Z0-9]{2,}(\.[A-Z0-9]+){1,6}$")
ISO3_RE = re.compile(r"^[A-Z]{3}$")
YEAR_RE = re.compile(r"^\d{4}$")


class WorldBankError(Exception):
    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind  # bad_request | not_found | unavailable
        self.message = message


@dataclass
class Observation:
    iso3: str
    year: int
    value: float | None


@dataclass
class IndicatorData:
    code: str
    name: str
    endpoint: str  # v2 | data360
    observations: list[Observation]
    request_urls: list[str]
    retrieved_at: datetime
    country_names: dict[str, str] = field(default_factory=dict)
    # Indicator metadata as published: unit, source_organization, source_note, last_updated (data version),
    # source_id; plus `non_annual_skipped` (observations dropped because their period is not a year).
    meta: dict[str, Any] = field(default_factory=dict)


def _year(period: Any) -> int | None:
    s = str(period or "").strip()
    return int(s) if YEAR_RE.match(s) else None


def validate(code: str, countries: list[str]) -> None:
    if not CODE_RE.match(code):
        raise WorldBankError("bad_request", f"Indikator kodi noto‘g‘ri: {code} (masalan FP.CPI.TOTL.ZG).")
    bad = [c for c in countries if not ISO3_RE.match(c)]
    if bad:
        raise WorldBankError(
            "bad_request", f"Mamlakat kodi ISO3 bo‘lishi kerak (masalan UZB): {', '.join(bad)}"
        )


class WorldBankClient:
    def __init__(
        self,
        *,
        user_agent: str,
        timeout_seconds: float = 20.0,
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

    async def _get_json(self, client: httpx.AsyncClient, url: str) -> Any:
        last = "javob yo‘q"
        for attempt in range(self.retries + 1):
            try:
                r = await client.get(url)
                if r.status_code >= 500 or r.status_code == 429:
                    last = f"HTTP {r.status_code}"
                elif r.status_code >= 400:
                    raise WorldBankError(
                        "bad_request", f"World Bank so‘rovni rad etdi (HTTP {r.status_code})."
                    )
                else:
                    try:
                        return r.json()
                    except ValueError:
                        last = "JSON emas javob"
            except httpx.HTTPError as e:
                last = type(e).__name__
            if attempt < self.retries:
                await asyncio.sleep(self.backoff * (2**attempt))
        raise WorldBankError("unavailable", f"World Bank javob bermadi ({last}).")

    async def _v2(self, client, code: str, countries: list[str], y1: int, y2: int) -> IndicatorData:
        urls, obs, names = [], [], {}
        page, pages, header, skipped = 1, 1, {}, 0
        while page <= pages:
            q = urlencode(
                {
                    "format": "json",
                    "source": WDI_SOURCE_ID,
                    "per_page": 1000,
                    "date": f"{y1}:{y2}",
                    "page": page,
                }
            )
            url = f"{V2_BASE}/country/{';'.join(countries)}/indicator/{code}?{q}"
            urls.append(url)
            data = await self._get_json(client, url)
            if isinstance(data, list) and data and isinstance(data[0], dict) and "message" in data[0]:
                raise WorldBankError(
                    "not_found", f"World Bank (WDI): indikator yoki mamlakat topilmadi ({code})."
                )
            if not (isinstance(data, list) and len(data) == 2 and isinstance(data[0], dict)):
                raise WorldBankError("unavailable", "World Bank v2: kutilmagan javob formati.")
            header = data[0]
            source_id = str(header.get("sourceid") or WDI_SOURCE_ID)
            if source_id != WDI_SOURCE_ID:
                raise WorldBankError(
                    "not_found", f"«{code}» World Development Indicators bazasida emas (manba: {source_id})."
                )
            pages = int(header.get("pages") or 1)
            for row in data[1] or []:
                iso3 = row.get("countryiso3code") or ""
                if not ISO3_RE.match(iso3):
                    continue
                year = _year(row.get("date"))
                if year is None:
                    skipped += 1
                    continue
                names[iso3] = (row.get("country") or {}).get("value", iso3)
                v = row.get("value")
                obs.append(Observation(iso3, year, float(v) if v is not None else None))
            page += 1
        meta = await self._meta(client, code)
        meta.update(
            source_id=WDI_SOURCE_ID, last_updated=header.get("lastupdated"), non_annual_skipped=skipped
        )
        name = meta.pop("name", None) or code
        return IndicatorData(code, name, "v2", obs, urls, datetime.now(UTC), names, meta)

    async def _meta(self, client, code: str) -> dict[str, Any]:
        """Indicator name, unit, publisher and definition from the v2 indicator endpoint (best effort)."""
        try:
            data = await self._get_json(client, f"{V2_BASE}/indicator/{code}?format=json")
            row = data[1][0]
        except (WorldBankError, LookupError, TypeError):
            return {}
        return {
            "name": row.get("name") or None,
            "unit": row.get("unit") or None,
            "source_organization": row.get("sourceOrganization") or None,
            "source_note": row.get("sourceNote") or None,
        }

    async def _data360(self, client, code: str, countries: list[str], y1: int, y2: int) -> IndicatorData:
        ind = "WB_WDI_" + code.replace(".", "_")
        urls, obs, skip, total, skipped, units = [], [], 0, None, 0, {}
        while total is None or skip < total:
            q = urlencode(
                {
                    "DATABASE_ID": "WB_WDI",
                    "INDICATOR": ind,
                    "REF_AREA": ",".join(countries),
                    "timePeriodFrom": y1,
                    "timePeriodTo": y2,
                    "skip": skip,
                }
            )
            url = f"{DATA360_BASE}/data?{q}"
            urls.append(url)
            data = await self._get_json(client, url)
            if not isinstance(data, dict) or "value" not in data:
                raise WorldBankError("unavailable", "World Bank Data360: kutilmagan javob formati.")
            batch = data["value"] or []
            total = int(data.get("count") or 0)
            for row in batch:
                if row.get("INDICATOR") != ind:
                    continue
                year = _year(row.get("TIME_PERIOD"))
                if row.get("FREQ", "A") != "A" or year is None:
                    skipped += 1
                    continue
                if row.get("UNIT_MEASURE"):
                    units[str(row["UNIT_MEASURE"])] = row.get("UNIT_MULT")
                v = row.get("OBS_VALUE")
                obs.append(Observation(row["REF_AREA"], year, float(v) if v not in (None, "") else None))
            if not batch:
                break
            skip += len(batch)
        if total == 0:
            raise WorldBankError("not_found", f"World Bank: indikator yoki mamlakat topilmadi ({code}).")
        meta = await self._meta(client, code)
        name = meta.pop("name", None) or code
        if units:  # Data360 publishes an SDMX unit code (e.g. USD, PT_W) and a power-of-ten multiplier
            meta["unit_code"] = ", ".join(sorted(units))
            mults = {m for m in units.values() if m not in (None, "", 0, "0")}
            if mults:
                meta["unit_multiplier"] = ", ".join(sorted(str(m) for m in mults))
        meta.update(source_id=WDI_SOURCE_ID, last_updated=None, non_annual_skipped=skipped)
        return IndicatorData(code, name, "data360", obs, urls, datetime.now(UTC), {}, meta)

    async def fetch(self, code: str, countries: list[str], year_from: int, year_to: int) -> IndicatorData:
        validate(code, countries)
        async with self._client() as client:
            try:
                return await self._v2(client, code, countries, year_from, year_to)
            except WorldBankError as e:
                if e.kind == "bad_request":
                    raise
                v2_error = e
            try:
                return await self._data360(client, code, countries, year_from, year_to)
            except WorldBankError as e:
                if e.kind == "not_found":
                    raise
                raise WorldBankError(
                    "unavailable", f"{v2_error.message} Data360 zaxirasi ham: {e.message}"
                ) from e
