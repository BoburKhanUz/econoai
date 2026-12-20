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
    )


async def fetch_cached(
    client: WorldBankClient, code: str, countries: list[str], y1: int, y2: int, ttl_hours: float
) -> tuple[IndicatorData, bool]:
    key = cache_key("worldbank", code, {"c": sorted(countries), "y": [y1, y2]})
    factory = get_sessionmaker()

    def read(allow_stale: bool = False):
        with factory() as db:
            return get_payload(db, key, allow_stale=allow_stale)

    hit = await asyncio.to_thread(read)
    if hit is not None:
        return _from_payload(*hit), True
    try:
        data = await client.fetch(code, countries, y1, y2)
    except WorldBankError as e:
        # Stale-if-error: World Bank unreachable -> the last real response, with its original retrieval time.
        if e.kind == "unavailable":
            stale = await asyncio.to_thread(read, True)
            if stale is not None:
                return _from_payload(*stale), True
        raise

    def write():
        with factory() as db:
            put_payload(db, key, "worldbank", _to_payload(data), ttl_hours, data.request_urls[0])

    await asyncio.to_thread(write)
    return data, False


def build_frame(items: list[IndicatorData]) -> Parsed:
    names: dict[str, str] = {}
    frame: pd.DataFrame | None = None
    for d in items:
        names.update(d.country_names)
        part = pd.DataFrame(
            [(o.iso3, o.year, o.value) for o in d.observations], columns=["iso3", "year", d.code]
        )
        part = part.drop_duplicates(["iso3", "year"])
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
    for d in items:
        missing = int(frame[d.code].isna().sum())
        cols.append(ColumnInfo(d.code, d.name, "numeric", missing, note=d.name))
        if missing:
            report.append(f"«{d.code}»: {missing} ta (mamlakat, yil) uchun qiymat yo‘q.")
    return Parsed(frame=frame, columns=cols, report=report)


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
    if year_from > year_to:
        raise DatasetError(422, "Boshlang‘ich yil oxirgi yildan katta bo‘lmasligi kerak.")
    client = client or client_from_settings()
    ttl = get_settings().worldbank_cache_ttl_hours if ttl_hours is None else ttl_hours
    try:
        results = [await fetch_cached(client, c, countries, year_from, year_to, ttl) for c in codes]
        parsed = build_frame([r for r, _ in results])
    except WorldBankError as e:
        raise DatasetError(STATUS_FOR_KIND.get(e.kind, 502), e.message) from e
    endpoints = sorted({r.endpoint for r, _ in results})
    retrieved = min(r.retrieved_at for r, _ in results)
    parsed.report.insert(
        1,
        f"Manba: World Bank, World Development Indicators ({LICENSE}); API: {', '.join(endpoints)}; "
        f"olingan: {retrieved.date().isoformat()}"
        + ("; keshdan" if any(c for _, c in results) else "")
        + ".",
    )
    provenance = {
        "source": "worldbank",
        "endpoints": endpoints,
        "retrieved_at": retrieved.isoformat(),
        "request_urls": [u for r, _ in results for u in r.request_urls],
        "indicators": {r.code: r.name for r, _ in results},
        "countries": countries,
        "years": [year_from, year_to],
        "license": LICENSE,
        "cached": any(c for _, c in results),
        "is_sample": False,
    }
    default_title = f"World Bank: {', '.join(codes)} ({', '.join(countries)}, {year_from}–{year_to})"
    return save_frame(
        db, user_id, parsed, title=(title.strip() or default_title), source="worldbank", provenance=provenance
    )
