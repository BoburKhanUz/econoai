"""IMF WEO indicators: catalogue search, indicator details and import as a dataset (ADR-021).

Caching (Postgres `connector_cache`, same mechanism as World Bank and SIAT): the indicator and country
codelists, the per-country availability and each (indicator, countries) series are kept for CACHE_TTL_HOURS.
The WEO is published twice a year (April, October) with rare updates in between, so a week (as for World
Bank) keeps repeated searches and imports off the IMF API without hiding a release for long. If the API is
unreachable, the last real copy is served (stale-if-error, kept up to 30 days by the cache) and the response
says so (`stale: true`, original `retrieved_at`). Nothing is ever filled in or invented.

Dataset shape (long, as World Bank): `iso3, country, year, imf_<CODE>, ...` — one row per country and year.
IMF staff projections (years after LATEST_ACTUAL_ANNUAL_DATA of that country and indicator) are left out
unless the import asks for them; then the report and the provenance list the projection years.
"""

import asyncio
import time
from datetime import UTC, datetime
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from app.connectors.cache import cache_key, get_payload, put_payload
from app.core.config import get_settings
from app.datasets.parsing import ColumnInfo, Parsed
from app.datasets.service import DatasetError, save_frame
from app.datasources.imf import (
    ATTRIBUTION,
    AVAILABILITY_URL,
    DATASET_URL,
    INDICATORS_URL,
    LICENSE,
    PUBLISHER,
    TERMS_URL,
    TITLE,
    CatalogEntry,
    Country,
    ImfClient,
    ImfError,
    IndicatorData,
    Observation,
    data_url,
    search_catalog,
    validate_code,
    validate_countries,
)
from app.datasources.service import _years_text
from app.db.models import Dataset
from app.db.session import get_sessionmaker

SOURCE = "imf"
CACHE_TTL_HOURS = 168.0
STATUS_FOR_KIND = {"bad_request": 422, "not_found": 404, "unavailable": 502}
MAX_INDICATORS = 5
MAX_COUNTRIES = 30
IMPORT_DEADLINE_SECONDS = 90.0
CATALOG_DEADLINE_SECONDS = 60.0
MEMO_SECONDS = 600.0
DEFAULT_COUNTRY = "UZB"
# SDMX UNIT_MULT codes (power of ten) the WEO uses as display scale; values themselves are in full units.
SCALE_WORDS = {"3": "ming", "6": "million", "9": "milliard", "12": "trillion"}
TERMS_NOTE = (
    "IMF statistik ma’lumotlari uchun maxsus shartlar: ma’lumotni yuklab olish, nusxalash, hosila "
    "yaratish va tarqatish IMF ga manba sifatida havola bilan ruxsat etilgan; ma’lumot o‘zgartirilmaydi, "
    "jiddiy o‘zgartirish bo‘lsa ochiq aytiladi; tijoriy foydalanish uchun IMF ruxsati kerak (ADR-021)."
)
_memo: dict[str, Any] = {}


def clear_memo() -> None:
    _memo.clear()


def client_from_settings() -> ImfClient:
    s = get_settings()
    return ImfClient(user_agent=s.search_user_agent, timeout_seconds=max(30.0, s.search_timeout_seconds))


def _error(e: ImfError) -> DatasetError:
    return DatasetError(STATUS_FOR_KIND.get(e.kind, 502), e.message)


def column_name(code: str) -> str:
    return f"imf_{code}"


async def _cached(key: str, url: str, fetch, to_payload, from_payload, deadline: float):
    """(object, retrieved_at, status) with status live | cache | stale. `deadline` is loop.time()."""
    factory = get_sessionmaker()

    def read(allow_stale: bool = False):
        with factory() as db:
            return get_payload(db, key, allow_stale=allow_stale)

    hit = await asyncio.to_thread(read)
    if hit is not None:
        return from_payload(hit[0], hit[1]), hit[1], "cache"
    try:
        budget = max(0.5, deadline - asyncio.get_running_loop().time())
        try:
            obj = await asyncio.wait_for(fetch(), budget)
        except TimeoutError as t:
            raise ImfError("unavailable", "IMF (api.imf.org) belgilangan vaqt ichida javob bermadi.") from t
    except ImfError as e:
        if e.kind == "unavailable":  # stale-if-error: the last real response, with its original date
            stale = await asyncio.to_thread(read, True)
            if stale is not None:
                return from_payload(stale[0], stale[1]), stale[1], "stale"
        raise
    payload = to_payload(obj)
    retrieved = datetime.now(UTC)

    def write():
        with factory() as db:
            put_payload(db, key, SOURCE, payload, CACHE_TTL_HOURS, url)

    await asyncio.to_thread(write)
    return obj, retrieved, "live"


# --- catalogue ------------------------------------------------------------------------------------------


async def get_catalog(
    client: ImfClient | None = None,
) -> tuple[list[CatalogEntry], list[Country], datetime, str]:
    """(indicators, countries, retrieved_at, status). Both codelists are cached together."""
    memo = _memo.get("catalog")
    if memo and time.monotonic() - memo[0] < MEMO_SECONDS:
        return memo[1], memo[2], memo[3], "cache"
    client = client or client_from_settings()
    deadline = asyncio.get_running_loop().time() + CATALOG_DEADLINE_SECONDS

    async def fetch():
        return await client.indicators(), await client.countries()

    def to_payload(obj):
        entries, countries = obj
        return {
            "indicators": [[e.code, e.name, e.description] for e in entries],
            "countries": [[c.code, c.name] for c in countries],
        }

    def from_payload(p, _retrieved):
        return [CatalogEntry(*r) for r in p["indicators"]], [Country(*r) for r in p["countries"]]

    try:
        (entries, countries), retrieved, status = await _cached(
            cache_key(SOURCE, "catalog", {}), INDICATORS_URL, fetch, to_payload, from_payload, deadline
        )
    except ImfError as e:
        raise _error(e) from e
    if status != "stale":
        _memo["catalog"] = (time.monotonic(), entries, countries, retrieved)
    return entries, countries, retrieved, status


async def get_availability(country: str, client: ImfClient | None = None) -> tuple[set[str], datetime, str]:
    client = client or client_from_settings()
    deadline = asyncio.get_running_loop().time() + CATALOG_DEADLINE_SECONDS

    async def fetch():
        return await client.availability(country)

    return await _cached(
        cache_key(SOURCE, f"availability/{country}", {}),
        AVAILABILITY_URL.format(country=country),
        fetch,
        lambda codes: {"indicators": sorted(codes)},
        lambda p, _r: set(p["indicators"]),
        deadline,
    )


def entry_out(e: CatalogEntry, available: set[str] | None) -> dict[str, Any]:
    return {
        "code": e.code,
        "name": e.name,
        "description": e.description,
        "available": None if available is None else e.code in available,
    }


async def search_indicators(
    query: str, country: str = DEFAULT_COUNTRY, limit: int = 20, client: ImfClient | None = None
) -> dict[str, Any]:
    """Codelist search; `available` says whether the IMF has data for `country` (null if that is unknown)."""
    try:
        validate_countries([country])
    except ImfError as e:
        raise _error(e) from e
    client = client or client_from_settings()
    entries, countries, retrieved, status = await get_catalog(client)
    availability: dict[str, Any] | None = None
    available: set[str] | None = None
    try:
        available, a_retrieved, a_status = await get_availability(country, client)
        availability = {
            "country": country,
            "count": len(available),
            "source_url": AVAILABILITY_URL.format(country=country),
            "retrieved_at": a_retrieved.isoformat(),
            "cached": a_status != "live",
            "stale": a_status == "stale",
        }
    except ImfError:
        available = None  # the search still works; the availability mark is just unknown
    total, hits = search_catalog(entries, query, available, limit)
    return {
        "query": query,
        "country": country,
        "total": total,
        "items": [entry_out(e, available) for e in hits],
        "catalog": {
            "count": len(entries),
            "countries": len(countries),
            "source_url": INDICATORS_URL,
            "retrieved_at": retrieved.isoformat(),
            "cached": status != "live",
            "stale": status == "stale",
        },
        "availability": availability,
    }


# --- indicator series -----------------------------------------------------------------------------------


def _to_payload(d: IndicatorData) -> dict[str, Any]:
    return {
        "code": d.code,
        "name": d.name,
        "observations": [[o.iso3, o.year, o.value] for o in d.observations],
        "request_url": d.request_url,
        "countries": d.countries,
        "meta": d.meta,
        "dataset": d.dataset,
        "non_numeric": d.non_numeric,
        "skipped": d.skipped,
    }


def _from_payload(p: dict[str, Any], retrieved_at: datetime) -> IndicatorData:
    return IndicatorData(
        **{**p, "observations": [Observation(*o) for o in p["observations"]], "retrieved_at": retrieved_at}
    )


async def fetch_indicator(
    client: ImfClient, code: str, countries: list[str], deadline: float
) -> tuple[IndicatorData, str]:
    validate_code(code)
    validate_countries(countries)
    key_countries = sorted(set(countries))

    async def fetch():
        return await client.indicator(code, key_countries)

    d, retrieved, status = await _cached(
        cache_key(SOURCE, f"data/{code}", {"c": key_countries}),
        data_url(code, key_countries),
        fetch,
        _to_payload,
        _from_payload,
        deadline,
    )
    d.retrieved_at = retrieved
    return d, status


def _check_countries(countries: list[str], known: list[Country]) -> dict[str, str]:
    """{iso3: name} of the requested countries; codes the WEO does not know are refused (422)."""
    names = {c.code: c.name for c in known}
    unknown = [c for c in countries if c not in names]
    if unknown:
        raise ImfError(
            "bad_request",
            f"IMF WEO bu mamlakat kodlarini bilmaydi: {', '.join(unknown)} (ISO3, masalan UZB).",
        )
    return {c: names[c] for c in countries}


def _scale_note(d: IndicatorData) -> str | None:
    scales = {m.get("scale") for m in d.countries.values()} - {None, "", "0"}
    words = sorted({SCALE_WORDS.get(s, f"10^{s}") for s in scales if s})
    if not words:
        return None
    return (
        f"«{d.code}»: qiymatlar API dagi kabi to‘liq birlikda (IMF jadvallarida {', '.join(words)} bilan "
        "ko‘rsatiladi); masshtab o‘zgartirilmadi."
    )


async def indicator_details(
    code: str, countries: list[str] | None = None, client: ImfClient | None = None
) -> dict[str, Any]:
    """What an import of this indicator would contain, per country: years, last actual year; same cache."""
    client = client or client_from_settings()
    countries = list(dict.fromkeys(countries or [DEFAULT_COUNTRY]))
    end = asyncio.get_running_loop().time() + IMPORT_DEADLINE_SECONDS
    try:
        validate_code(code)
        validate_countries(countries)
        _, known, _, _ = await get_catalog(client)
        names = _check_countries(countries, known)
        d, status = await fetch_indicator(client, code, countries, end)
    except ImfError as e:
        raise _error(e) from e
    per_country = []
    for iso3 in countries:
        years = sorted(o.year for o in d.observations if o.iso3 == iso3 and o.value is not None)
        latest = d.latest_actual(iso3)
        per_country.append(
            {
                "iso3": iso3,
                "name": names[iso3],
                "first_year": years[0] if years else None,
                "last_year": years[-1] if years else None,
                "latest_actual": latest,
                "projection_years": [y for y in years if latest is not None and y > latest],
                "values": len(years),
            }
        )
    return {
        "code": d.code,
        "name": d.name,
        "unit_code": d.meta.get("unit_code"),
        "scale_note": _scale_note(d),
        "countries": per_country,
        "data_version": d.dataset.get("update_date"),
        "request_url": d.request_url,
        "retrieved_at": d.retrieved_at.isoformat(),
        "cached": status != "live",
        "stale": status == "stale",
        "publisher": PUBLISHER,
        "title": TITLE,
        "url": DATASET_URL,
        "license": LICENSE,
        "license_url": TERMS_URL,
        "attribution": ATTRIBUTION,
    }


# --- dataset --------------------------------------------------------------------------------------------


def build_frame(
    items: list[IndicatorData],
    names: dict[str, str],
    years: tuple[int | None, int | None] = (None, None),
    include_projections: bool = False,
) -> tuple[Parsed, dict[str, Any]]:
    """Wide frame (iso3, country, year, imf_<CODE>...); values exactly as published, nothing filled.
    Returns the parsed table and, per indicator and country, the last actual year and the projection years
    that were kept or dropped (for the provenance)."""
    countries = list(names)
    y1, y2 = years
    notes: list[str] = []
    selection: dict[str, Any] = {}
    frame: pd.DataFrame | None = None
    for d in items:
        col = column_name(d.code)
        kept: dict[str, list[int]] = {}
        dropped: dict[str, list[int]] = {}
        unknown_cut: list[str] = []
        rows = []
        for o in d.observations:
            if o.iso3 not in names or (y1 is not None and o.year < y1) or (y2 is not None and o.year > y2):
                continue
            latest = d.latest_actual(o.iso3)
            if latest is None:
                if o.iso3 not in unknown_cut:
                    unknown_cut.append(o.iso3)
            elif o.year > latest:
                if not include_projections:
                    dropped.setdefault(o.iso3, []).append(o.year)
                    continue
                if o.value is not None:
                    kept.setdefault(o.iso3, []).append(o.year)
            rows.append((o.iso3, o.year, o.value))
        part = pd.DataFrame(rows, columns=["iso3", "year", col]).drop_duplicates()
        dup = part.duplicated(["iso3", "year"], keep=False)
        if dup.any():  # never pick one of two different published values arbitrarily
            clash = part[dup].groupby(["iso3", "year"])[col].nunique(dropna=False) > 1
            clashing = clash[clash].index.tolist()
            part = part.drop_duplicates(["iso3", "year"]).set_index(["iso3", "year"])
            part.loc[clashing, col] = None
            part = part.reset_index()
            if clashing:
                notes.append(
                    f"«{d.code}»: {len(clashing)} ta (mamlakat, yil) uchun API bir-biriga zid qiymatlar "
                    "qaytardi — qiymat bo‘sh qoldirildi."
                )
        frame = part if frame is None else frame.merge(part, on=["iso3", "year"], how="outer")
        selection[d.code] = {
            "latest_actual": {c: d.latest_actual(c) for c in countries if c in d.countries},
            "projection_years_included": {c: _years_text(v) for c, v in kept.items()},
            "projection_years_dropped": {c: _years_text(v) for c, v in dropped.items()},
            "no_actual_marker": unknown_cut,
        }
        if kept:
            notes.append(
                f"«{d.code}»: IMF xodimlari prognozi (haqiqiy ma’lumot emas) kiritildi — "
                + "; ".join(f"{c}: {_years_text(v)}" for c, v in kept.items())
                + "."
            )
        if dropped:
            notes.append(
                f"«{d.code}»: IMF prognozi yillari olinmadi (faqat haqiqiy ma’lumot) — "
                + "; ".join(f"{c}: {_years_text(v)}" for c, v in dropped.items())
                + "."
            )
        if unknown_cut:
            notes.append(
                f"«{d.code}»: {', '.join(unknown_cut)} uchun IMF oxirgi haqiqiy yilni e’lon qilmagan — "
                "haqiqiy qiymat va prognozni ajratib bo‘lmadi, barcha yillar olindi."
            )
        scale = _scale_note(d)
        if scale:
            notes.append(scale)
        if d.non_numeric:
            notes.append(f"«{d.code}»: son bo‘lmagan {d.non_numeric} ta qiymat bo‘sh qoldirildi.")
    assert frame is not None
    cols = [column_name(d.code) for d in items]
    frame = frame.dropna(subset=cols, how="all").sort_values(["iso3", "year"]).reset_index(drop=True)
    if frame.empty:
        raise ImfError("not_found", "Tanlangan davr va mamlakatlar uchun IMF WEO da qiymatlar yo‘q.")
    frame.insert(1, "country", frame["iso3"].map(names))
    frame["year"] = frame["year"].astype("int64")
    info = [
        ColumnInfo("iso3", "ISO3", "text", 0),
        ColumnInfo("country", "Country", "text", 0, note="Mamlakat (IMF WEO nomi)"),
        ColumnInfo("year", "Year", "integer", 0),
    ]
    report = [f"{len(frame)} ta qator, {len(frame.columns)} ta ustun olindi."]
    span = range(y1, y2 + 1) if y1 is not None and y2 is not None else None
    for d in items:
        col = column_name(d.code)
        frame[col] = frame[col].astype("float64")
        missing = int(frame[col].isna().sum())
        unit = d.meta.get("unit_code")
        info.append(ColumnInfo(col, d.name, "numeric", missing, note=f"{d.name} (IMF WEO {d.code})"))
        if missing:
            report.append(f"«{d.code}»: {missing} ta (mamlakat, yil) uchun qiymat yo‘q (to‘ldirilmadi).")
        present = frame[frame[col].notna()]
        absent = [c for c in countries if c not in set(present["iso3"])]
        if absent:
            report.append(f"«{d.code}»: quyidagi mamlakatlar uchun umuman qiymat yo‘q: {', '.join(absent)}.")
        if span is not None:
            have = set(zip(present["iso3"], present["year"].astype(int), strict=True))
            gaps = []
            for c in countries:
                if c in absent:
                    continue
                miss = [y for y in span if (c, y) not in have]
                if miss:
                    gaps.append(f"{c}: {_years_text(miss)}")
            if gaps:
                report.append(
                    f"«{d.code}»: so‘ralgan {y1}–{y2} davrida qiymati yo‘q yillar (to‘ldirilmadi) — "
                    + "; ".join(gaps[:10])
                    + (" …" if len(gaps) > 10 else "")
                    + "."
                )
        if unit:
            selection[d.code]["unit_code"] = unit
    report += notes
    return Parsed(frame=frame, columns=info, report=report), selection


async def prepare_imf(
    codes: list[str],
    countries: list[str] | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    *,
    include_projections: bool = False,
    client: ImfClient | None = None,
) -> tuple[Parsed, dict[str, Any], str]:
    """(table, provenance, default title) of an import, not saved (also used by app/datasources/auto.py)."""
    if year_from is not None and year_to is not None and year_from > year_to:
        raise DatasetError(422, "Boshlang‘ich yil oxirgi yildan katta bo‘lmasligi kerak.")
    codes = list(dict.fromkeys(codes))
    countries = list(dict.fromkeys(countries or [DEFAULT_COUNTRY]))
    if not 1 <= len(codes) <= MAX_INDICATORS:
        raise DatasetError(422, f"Bir martada 1–{MAX_INDICATORS} ta IMF ko‘rsatkichi import qilinadi.")
    if len(countries) > MAX_COUNTRIES:
        raise DatasetError(422, f"Bir martada ko‘pi bilan {MAX_COUNTRIES} ta mamlakat.")
    client = client or client_from_settings()
    try:
        for c in codes:
            validate_code(c)
        validate_countries(countries)
        end = asyncio.get_running_loop().time() + IMPORT_DEADLINE_SECONDS
        _, known, _, _ = await get_catalog(client)
        names = _check_countries(countries, known)
        results = [await fetch_indicator(client, c, countries, end) for c in codes]
        items = [d for d, _ in results]
        parsed, selection = build_frame(items, names, (year_from, year_to), include_projections)
    except ImfError as e:
        raise _error(e) from e
    cached = any(s != "live" for _, s in results)
    stale = [d for d, s in results if s == "stale"]
    retrieved = min(d.retrieved_at for d in items)
    parsed.report.insert(
        1,
        f"Manba: {PUBLISHER}, {TITLE}, {DATASET_URL}; foydalanish shartlari: {TERMS_URL}; ko‘rsatkichlar: "
        + "; ".join(f"{d.code} — {d.name}" for d in items)
        + f"; olingan: {retrieved.date().isoformat()}"
        + ("; keshdan" if cached else "")
        + ".",
    )
    if stale:
        parsed.report.insert(
            2,
            "Diqqat: IMF hozir javob bermadi — oxirgi saqlangan nusxa ishlatildi ("
            + ", ".join(f"{d.code}: {d.retrieved_at.date().isoformat()}" for d in stale)
            + "). Ma’lumot eskirgan bo‘lishi mumkin.",
        )
    frame = parsed.frame
    provenance = {
        "source": SOURCE,
        "via": "imf_sdmx_api",
        "publisher": PUBLISHER,
        "title": TITLE,
        "url": DATASET_URL,
        "license": LICENSE,
        "license_url": TERMS_URL,
        "attribution": ATTRIBUTION,
        "terms_note": TERMS_NOTE,
        "retrieved_at": retrieved.isoformat(),
        "indicators": {d.code: d.name for d in items},
        "indicator_codes": [d.code for d in items],  # JSONB does not keep key order
        "request_urls": [d.request_url for d in items],
        "indicator_meta": {
            d.code: {
                "column": column_name(d.code),
                "name": d.name,
                **{k: v for k, v in d.meta.items() if k != "series_name"},
                **selection[d.code],
                "countries": {c: m for c, m in d.countries.items() if c in names},
                "request_url": d.request_url,
                "retrieved_at": d.retrieved_at.isoformat(),
                "cached": s != "live",
                "stale": s == "stale",
            }
            for d, s in results
        },
        # WEO release of the served data (dataset UPDATE_DATE as published, e.g. 2026-10-13T02:00:00Z).
        "data_version": sorted({d.dataset["update_date"] for d in items if d.dataset.get("update_date")}),
        "countries": countries,
        "years": [int(frame["year"].min()), int(frame["year"].max())],
        "requested_years": [year_from, year_to],
        "include_projections": include_projections,
        "cached": cached,
        "stale": bool(stale),
        "is_sample": False,
    }
    span = f"{provenance['years'][0]}–{provenance['years'][1]}"
    default = f"IMF WEO: {', '.join(codes)} ({', '.join(countries)}, {span})"
    return parsed, provenance, default


async def import_imf(
    db: Session,
    user_id: int,
    codes: list[str],
    countries: list[str] | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    *,
    include_projections: bool = False,
    title: str = "",
    client: ImfClient | None = None,
) -> Dataset:
    parsed, provenance, default = await prepare_imf(
        codes, countries, year_from, year_to, include_projections=include_projections, client=client
    )
    return save_frame(
        db, user_id, parsed, title=(title.strip() or default), source=SOURCE, provenance=provenance
    )
