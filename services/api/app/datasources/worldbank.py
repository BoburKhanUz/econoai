"""World Bank indicators: API v2 first, Data360 API as fallback (Spike 02: v2 is unstable, 502s).

Data: World Development Indicators, CC BY 4.0 (https://datacatalog.worldbank.org/public-licenses).
Every import records which endpoint served it, when, and the exact request URLs (no secrets: none needed).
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
CODE_RE = re.compile(r"^[A-Z0-9]{2,}(\.[A-Z0-9]+){1,6}$")
ISO3_RE = re.compile(r"^[A-Z]{3}$")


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
        page, pages = 1, 1
        while page <= pages:
            q = urlencode({"format": "json", "per_page": 1000, "date": f"{y1}:{y2}", "page": page})
            url = f"{V2_BASE}/country/{';'.join(countries)}/indicator/{code}?{q}"
            urls.append(url)
            data = await self._get_json(client, url)
            if isinstance(data, list) and data and isinstance(data[0], dict) and "message" in data[0]:
                raise WorldBankError("not_found", f"World Bank: indikator yoki mamlakat topilmadi ({code}).")
            if not (isinstance(data, list) and len(data) == 2 and isinstance(data[0], dict)):
                raise WorldBankError("unavailable", "World Bank v2: kutilmagan javob formati.")
            pages = int(data[0].get("pages") or 1)
            for row in data[1] or []:
                iso3 = row.get("countryiso3code") or ""
                if not ISO3_RE.match(iso3):
                    continue
                names[iso3] = (row.get("country") or {}).get("value", iso3)
                v = row.get("value")
                obs.append(Observation(iso3, int(row["date"]), float(v) if v is not None else None))
            page += 1
        name = await self._name(client, code) or code
        return IndicatorData(code, name, "v2", obs, urls, datetime.now(UTC), names)

    async def _name(self, client, code: str) -> str | None:
        try:
            data = await self._get_json(client, f"{V2_BASE}/indicator/{code}?format=json")
            return data[1][0]["name"]
        except (WorldBankError, LookupError, TypeError):
            return None

    async def _data360(self, client, code: str, countries: list[str], y1: int, y2: int) -> IndicatorData:
        ind = "WB_WDI_" + code.replace(".", "_")
        urls, obs, skip, total = [], [], 0, None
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
                if row.get("FREQ", "A") != "A" or row.get("INDICATOR") != ind:
                    continue
                v = row.get("OBS_VALUE")
                try:
                    year = int(str(row["TIME_PERIOD"])[:4])
                except (KeyError, ValueError):
                    continue
                obs.append(Observation(row["REF_AREA"], year, float(v) if v not in (None, "") else None))
            if not batch:
                break
            skip += len(batch)
        if total == 0:
            raise WorldBankError("not_found", f"World Bank: indikator yoki mamlakat topilmadi ({code}).")
        name = await self._name(client, code) or code
        return IndicatorData(code, name, "data360", obs, urls, datetime.now(UTC))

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
