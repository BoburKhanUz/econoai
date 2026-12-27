"""Import World Bank indicators as a dataset (wide: iso3, country, year, one column per indicator)."""

import asyncio
from datetime import datetime
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from app.connectors.cache import cache_key, get_payload, put_payload
from app.core.config import get_settings
from app.datasets.parsing import ColumnInfo, Parsed
from app.datasets.service import DatasetError, save_frame
from app.datasources.worldbank import LICENSE, IndicatorData, Observation, WorldBankClient, WorldBankError
from app.db.models import Dataset
from app.db.session import get_sessionmaker

STATUS_FOR_KIND = {"bad_request": 422, "not_found": 404, "unavailable": 502}
# Whole import (all indicators) must answer within this budget. Per request the client allows
# 20 s x 3 attempts on v2 and again on Data360, so a hanging World Bank could keep one HTTP request
# open for minutes per indicator; past the budget the import fails (or uses stale cache) honestly.
IMPORT_DEADLINE_SECONDS = 90.0


def client_from_settings() -> WorldBankClient:
    s = get_settings()
    return WorldBankClient(user_agent=s.search_user_agent, timeout_seconds=s.search_timeout_seconds)


def _to_payload(d: IndicatorData) -> dict[str, Any]:
    return {
        "code": d.code,
        "name": d.name,
        "endpoint": d.endpoint,
        "observations": [[o.iso3, o.year, o.value] for o in d.observations],
        "request_urls": d.request_urls,
        "country_names": d.country_names,
        "meta": d.meta,
    }


def _from_payload(p: dict[str, Any], retrieved_at: datetime) -> IndicatorData:
    return IndicatorData(
        code=p["code"],
        name=p["name"],
        endpoint=p["endpoint"],
        observations=[Observation(*o) for o in p["observations"]],
        request_urls=p["request_urls"],
        retrieved_at=retrieved_at,
        country_names=p.get("country_names") or {},
        meta=p.get("meta") or {},  # absent in payloads cached before metadata was recorded
    )


async def fetch_cached(
    client: WorldBankClient,
    code: str,
    countries: list[str],
    y1: int,
    y2: int,
    ttl_hours: float,
    deadline: float | None = None,
) -> tuple[IndicatorData, str]:
    """(data, status) with status live | cache | stale (World Bank unreachable, the last real copy served).
    deadline: event-loop time (loop.time()) by which the live request must finish."""
    key = cache_key("worldbank", code, {"c": sorted(countries), "y": [y1, y2]})
    factory = get_sessionmaker()

    def read(allow_stale: bool = False):
        with factory() as db:
            return get_payload(db, key, allow_stale=allow_stale)

    hit = await asyncio.to_thread(read)
    if hit is not None:
        return _from_payload(*hit), "cache"
    try:
        if deadline is None:
            data = await client.fetch(code, countries, y1, y2)
        else:
            budget = max(0.5, deadline - asyncio.get_running_loop().time())
            try:
                data = await asyncio.wait_for(client.fetch(code, countries, y1, y2), budget)
            except TimeoutError as t:
                raise WorldBankError(
                    "unavailable",
                    f"World Bank {IMPORT_DEADLINE_SECONDS:.0f} soniya ichida javob bermadi. "
                    "Keyinroq urinib ko‘ring.",
                ) from t
    except WorldBankError as e:
        # Stale-if-error: World Bank unreachable -> the last real response, with its original retrieval time.
        if e.kind == "unavailable":
            stale = await asyncio.to_thread(read, True)
            if stale is not None:
                return _from_payload(*stale), "stale"
        raise

    def write():
        with factory() as db:
            put_payload(db, key, "worldbank", _to_payload(data), ttl_hours, data.request_urls[0])

    await asyncio.to_thread(write)
    return data, "live"


def _years_text(years: list[int]) -> str:
    """[2001, 2002, 2003, 2007] -> "2001–2003, 2007"."""
    parts, start, prev = [], None, None
    for y in sorted(years):
        if start is None:
            start = prev = y
        elif y == prev + 1:
            prev = y
        else:
            parts.append(f"{start}" if start == prev else f"{start}–{prev}")
            start = prev = y
    if start is not None:
        parts.append(f"{start}" if start == prev else f"{start}–{prev}")
    return ", ".join(parts)


def _observations(d: IndicatorData, report: list[str]) -> pd.DataFrame:
    """One value per (iso3, year). Identical repeats are merged; conflicting ones are never picked
    arbitrarily: the value is left empty and the conflict is reported."""
    part = pd.DataFrame(
        [(o.iso3, o.year, o.value) for o in d.observations], columns=["iso3", "year", d.code]
    ).drop_duplicates()
    dup = part.duplicated(["iso3", "year"], keep=False)
    if dup.any():
        clash = part[dup].groupby(["iso3", "year"])[d.code].nunique(dropna=False) > 1
        clashing = clash[clash].index.tolist()
        part = part.drop_duplicates(["iso3", "year"]).set_index(["iso3", "year"])
        part.loc[clashing, d.code] = None
        part = part.reset_index()
        if clashing:
            sample = ", ".join(f"{c} {y}" for c, y in clashing[:5])
            report.append(
                f"«{d.code}»: {len(clashing)} ta (mamlakat, yil) uchun API bir-biriga zid qiymatlar qaytardi "
                f"— qiymat bo‘sh qoldirildi ({sample}{' …' if len(clashing) > 5 else ''})."
            )
    return part


def build_frame(
    items: list[IndicatorData], countries: list[str] | None = None, years: tuple[int, int] | None = None
) -> Parsed:
    """Wide frame; nothing is filled or interpolated. Coverage against the request (countries without
    any value, missing years per country, non-annual observations skipped) goes to the report."""
    names: dict[str, str] = {}
    frame: pd.DataFrame | None = None
    notes: list[str] = []
    for d in items:
        names.update(d.country_names)
        part = _observations(d, notes)
        frame = part if frame is None else frame.merge(part, on=["iso3", "year"], how="outer")
    assert frame is not None
    codes = [d.code for d in items]
    frame = frame.dropna(subset=codes, how="all").sort_values(["iso3", "year"]).reset_index(drop=True)
    if frame.empty:
        raise WorldBankError("not_found", "Tanlangan davr va mamlakatlar uchun qiymatlar yo‘q.")
    frame.insert(1, "country", frame["iso3"].map(lambda c: names.get(c, c)))
    frame["year"] = frame["year"].astype("int64")
    cols = [
        ColumnInfo("iso3", "ISO3", "text", 0),
        ColumnInfo("country", "Country", "text", 0),
        ColumnInfo("year", "Year", "integer", 0),
    ]
    report = [f"{len(frame)} ta qator, {len(frame.columns)} ta ustun olindi."]
    requested = list(countries or sorted(frame["iso3"].unique()))
    span = range(years[0], years[1] + 1) if years else None
    for d in items:
        missing = int(frame[d.code].isna().sum())
        unit = d.meta.get("unit") or d.meta.get("unit_code")
        note = f"{d.name} [{unit}]" if unit else d.name
        cols.append(ColumnInfo(d.code, d.name, "numeric", missing, note=note))
        if missing:
            report.append(f"«{d.code}»: {missing} ta (mamlakat, yil) uchun qiymat yo‘q.")
        skipped = int(d.meta.get("non_annual_skipped") or 0)
        if skipped:
            report.append(f"«{d.code}»: {skipped} ta yillik bo‘lmagan kuzatuv (chorak/oy) olinmadi.")
        present = frame[frame[d.code].notna()]
        have = set(zip(present["iso3"], present["year"].astype(int), strict=True))
        absent = [c for c in requested if c not in set(present["iso3"])]
        if absent:
            report.append(f"«{d.code}»: quyidagi mamlakatlar uchun umuman qiymat yo‘q: {', '.join(absent)}.")
        if span is None:
            continue
        gaps = []
        for c in requested:
            if c in absent:
                continue
            miss = [y for y in span if (c, y) not in have]
            if miss:
                gaps.append(f"{c}: {_years_text(miss)}")
        if gaps:
            report.append(
                f"«{d.code}»: so‘ralgan {span.start}–{span.stop - 1} davrida qiymati yo‘q yillar "
                f"(to‘ldirilmadi) — " + "; ".join(gaps[:10]) + (" …" if len(gaps) > 10 else "") + "."
            )
    report += notes
    return Parsed(frame=frame, columns=cols, report=report)


async def prepare_worldbank(
    codes: list[str],
    countries: list[str],
    year_from: int,
    year_to: int,
    *,
    client: WorldBankClient | None = None,
    ttl_hours: float | None = None,
) -> tuple[Parsed, dict[str, Any], str]:
    """(table, provenance, default title) of an import, not saved (also used by app/datasources/auto.py)."""
    if year_from > year_to:
        raise DatasetError(422, "Boshlang‘ich yil oxirgi yildan katta bo‘lmasligi kerak.")
    client = client or client_from_settings()
    ttl = get_settings().worldbank_cache_ttl_hours if ttl_hours is None else ttl_hours
    try:
        end = asyncio.get_running_loop().time() + IMPORT_DEADLINE_SECONDS
        results = [await fetch_cached(client, c, countries, year_from, year_to, ttl, end) for c in codes]
        parsed = build_frame([r for r, _ in results], countries, (year_from, year_to))
    except WorldBankError as e:
        raise DatasetError(STATUS_FOR_KIND.get(e.kind, 502), e.message) from e
    endpoints = sorted({r.endpoint for r, _ in results})
    retrieved = min(r.retrieved_at for r, _ in results)
    cached = any(s != "live" for _, s in results)
    stale = [r for r, s in results if s == "stale"]
    parsed.report.insert(
        1,
        f"Manba: World Bank, World Development Indicators ({LICENSE}); API: {', '.join(endpoints)}; "
        f"olingan: {retrieved.date().isoformat()}" + ("; keshdan" if cached else "") + ".",
    )
    if stale:
        parsed.report.insert(
            2,
            "Diqqat: World Bank hozir javob bermadi — oxirgi saqlangan nusxa ishlatildi ("
            + ", ".join(f"{r.code}: {r.retrieved_at.date().isoformat()}" for r in stale)
            + "). Ma’lumot eskirgan bo‘lishi mumkin.",
        )
    provenance = {
        "source": "worldbank",
        "endpoints": endpoints,
        "retrieved_at": retrieved.isoformat(),
        "request_urls": [u for r, _ in results for u in r.request_urls],
        "indicators": {r.code: r.name for r, _ in results},
        # Per indicator: what exactly was used (needed to reproduce the dataset later).
        "indicator_meta": {
            r.code: {
                "name": r.name,
                "endpoint": r.endpoint,
                "retrieved_at": r.retrieved_at.isoformat(),
                "cached": s != "live",
                "stale": s == "stale",
                **{k: v for k, v in r.meta.items() if v not in (None, "")},
            }
            for r, s in results
        },
        # WDI "lastupdated" of the served data (v2 only; Data360 does not publish it per request).
        "data_version": sorted(
            {str(r.meta["last_updated"]) for r, _ in results if r.meta.get("last_updated")}
        ),
        "countries": countries,
        "years": [year_from, year_to],
        "license": LICENSE,
        "cached": cached,
        "stale": bool(stale),
        "is_sample": False,
    }
    default_title = f"World Bank: {', '.join(codes)} ({', '.join(countries)}, {year_from}–{year_to})"
    return parsed, provenance, default_title


async def import_worldbank(
    db: Session,
    user_id: int,
    codes: list[str],
    countries: list[str],
    year_from: int,
    year_to: int,
    *,
    title: str = "",
    client: WorldBankClient | None = None,
    ttl_hours: float | None = None,
) -> Dataset:
    parsed, provenance, default_title = await prepare_worldbank(
        codes, countries, year_from, year_to, client=client, ttl_hours=ttl_hours
    )
    return save_frame(
        db, user_id, parsed, title=(title.strip() or default_title), source="worldbank", provenance=provenance
    )
