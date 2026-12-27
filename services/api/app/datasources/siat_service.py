"""SIAT indicators: catalogue search, indicator details and import as a dataset (ADR-019).

Caching (Postgres `connector_cache`, same mechanism as World Bank): the parsed catalogue and each parsed
indicator file are kept for CACHE_TTL_HOURS. SIAT updates monthly and quarterly indicators on a schedule, so a
copy older than a day could hide a fresh release; one day keeps repeated searches and imports off the portal.
If the portal is unreachable, the last real copy is served (stale-if-error, kept up to 30 days by the cache)
and the response says so (`stale: true`, original `retrieved_at`). Nothing is ever filled in or invented.

Dataset shape (long, what the panel / time-series tools take):
- regional:  Hudud, Yil | Davr, siat_<id>, ...    (Republic + 14 regions by SOATO code; districts not used)
- national:  Yil | Davr, siat_<id>, ...           (only the Republic row selected or available)
- other classifier (one indicator only): Kod, Toifa, Yil | Davr, siat_<id>
Annual periods are integers in `Yil`; quarterly / monthly periods are text in `Davr` ("2024-Q1", "2024-01"),
which sorts in time order. Indicators of different frequency are not merged.
"""

import asyncio
import time
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from app.connectors.cache import cache_key, get_payload, put_payload
from app.core.config import get_settings
from app.datasets.declared_source import CC_BY_4, CC_BY_4_URL, SIAT_PUBLISHER, SIAT_TITLE, SIAT_URL
from app.datasets.parsing import ColumnInfo, Parsed
from app.datasets.service import DatasetError, save_frame
from app.datasources.service import _years_text
from app.datasources.siat import (
    CATALOG_URL,
    DATA_URL,
    FREQUENCY_LABEL,
    PAGE_URL,
    REGION_RE,
    REPUBLIC,
    CatalogEntry,
    IndicatorData,
    Row,
    SiatClient,
    SiatError,
    period_year,
    search_catalog,
    validate_id,
)
from app.db.models import Dataset
from app.db.session import get_sessionmaker

SOURCE = "siat"
CACHE_TTL_HOURS = 24.0
STATUS_FOR_KIND = {"bad_request": 422, "not_found": 404, "unavailable": 502}
MAX_INDICATORS = 5
# Whole import (all indicators) must answer within this budget; past it the import fails or uses stale cache.
IMPORT_DEADLINE_SECONDS = 90.0
CATALOG_DEADLINE_SECONDS = 60.0
# The parsed catalogue (~3300 entries) is also kept in process memory briefly, so typing in the search box
# does not re-read ~1 MB of JSON from Postgres on every keystroke.
MEMO_SECONDS = 600.0
LICENSE_BASIS = (
    "SIAT portali har bir ko‘rsatkich sahifasining schema.org Dataset metama’lumotida e’lon qilgan "
    "litsenziya (ADR-015, ADR-019); JSON API ning o‘zida litsenziya maydoni yo‘q."
)
_memo: dict[str, Any] = {}


def clear_memo() -> None:
    _memo.clear()


def client_from_settings() -> SiatClient:
    s = get_settings()
    return SiatClient(user_agent=s.search_user_agent, timeout_seconds=max(30.0, s.search_timeout_seconds))


def _error(e: SiatError) -> DatasetError:
    return DatasetError(STATUS_FOR_KIND.get(e.kind, 502), e.message)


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
            raise SiatError(
                "unavailable", "SIAT (siat.stat.uz) belgilangan vaqt ichida javob bermadi."
            ) from t
    except SiatError as e:
        if e.kind == "unavailable":  # stale-if-error: the last real response, with its original date
            stale = await asyncio.to_thread(read, True)
            if stale is not None:
                return from_payload(stale[0], stale[1]), stale[1], "stale"
        raise
    payload, retrieved = to_payload(obj)

    def write():
        with factory() as db:
            put_payload(db, key, SOURCE, payload, CACHE_TTL_HOURS, url)

    await asyncio.to_thread(write)
    return obj, retrieved, "live"


# --- catalogue ------------------------------------------------------------------------------------------

_ENTRY_FIELDS = [
    "id",
    "code",
    "name",
    "name_uzc",
    "name_ru",
    "name_en",
    "periodicity",
    "status",
    "updated_at",
    "category",
]


async def get_catalog(client: SiatClient | None = None) -> tuple[list[CatalogEntry], datetime, str]:
    memo = _memo.get("catalog")
    if memo and time.monotonic() - memo[0] < MEMO_SECONDS:
        return memo[1], memo[2], "cache"
    client = client or client_from_settings()
    deadline = asyncio.get_running_loop().time() + CATALOG_DEADLINE_SECONDS

    async def fetch():
        return await client.catalog()

    def to_payload(entries):
        rows = [[getattr(e, f) for f in _ENTRY_FIELDS] for e in entries]
        return {"fields": _ENTRY_FIELDS, "entries": rows}, datetime.now(UTC)

    def from_payload(p, _retrieved):
        return [CatalogEntry(**dict(zip(p["fields"], row, strict=True))) for row in p["entries"]]

    try:
        entries, retrieved, status = await _cached(
            cache_key(SOURCE, "catalog", {}), CATALOG_URL, fetch, to_payload, from_payload, deadline
        )
    except SiatError as e:
        raise _error(e) from e
    if status != "stale":
        _memo["catalog"] = (time.monotonic(), entries, retrieved)
    return entries, retrieved, status


def entry_out(e: CatalogEntry) -> dict[str, Any]:
    return {
        "id": e.id,
        "code": e.code,
        "name": e.name,
        "name_ru": e.name_ru,
        "name_en": e.name_en,
        "periodicity": e.periodicity,
        "frequency": e.frequency,
        "status": e.status,
        "updated_at": e.updated_at,
        "category": e.category,
        "page_url": PAGE_URL.format(id=e.id),
    }


async def search_indicators(query: str, limit: int = 20, client: SiatClient | None = None) -> dict[str, Any]:
    entries, retrieved, status = await get_catalog(client)
    total, hits = search_catalog(entries, query, limit)
    return {
        "query": query,
        "total": total,
        "items": [entry_out(e) for e in hits],
        "catalog": {
            "count": len(entries),
            "source_url": CATALOG_URL,
            "retrieved_at": retrieved.isoformat(),
            "cached": status != "live",
            "stale": status == "stale",
        },
    }


# --- indicator files ------------------------------------------------------------------------------------


def _to_payload(d: IndicatorData) -> tuple[dict[str, Any], datetime]:
    p = asdict(d)
    p.pop("retrieved_at")
    p["rows"] = [[r.code, r.name, r.period, r.value] for r in d.rows]
    return p, d.retrieved_at


def _from_payload(p: dict[str, Any], retrieved_at: datetime) -> IndicatorData:
    return IndicatorData(**{**p, "rows": [Row(*r) for r in p["rows"]], "retrieved_at": retrieved_at})


async def fetch_indicator(
    client: SiatClient, indicator_id: int, deadline: float
) -> tuple[IndicatorData, str]:
    validate_id(indicator_id)

    async def fetch():
        return await client.indicator(indicator_id)

    d, retrieved, status = await _cached(
        cache_key(SOURCE, f"data/{indicator_id}", {}),
        DATA_URL.format(id=indicator_id),
        fetch,
        _to_payload,
        _from_payload,
        deadline,
    )
    d.retrieved_at = retrieved
    return d, status


def _regions(d: IndicatorData) -> list[dict[str, str]]:
    seen: dict[str, str] = {}
    for r in d.rows:
        seen.setdefault(r.code, r.name)
    return [{"code": c, "name": n} for c, n in sorted(seen.items())]


async def indicator_details(indicator_id: int, client: SiatClient | None = None) -> dict[str, Any]:
    """What an import of this indicator would contain (name, unit, periods, regions); same cache as import."""
    client = client or client_from_settings()
    try:
        d, status = await fetch_indicator(
            client, indicator_id, asyncio.get_running_loop().time() + IMPORT_DEADLINE_SECONDS
        )
    except SiatError as e:
        raise _error(e) from e
    periods = sorted({r.period for r in d.rows if r.value is not None})
    return {
        "id": d.id,
        "code": d.code,
        "name": d.name,
        "unit": d.meta.get("unit"),
        "periodicity": d.meta.get("periodicity"),
        "frequency": d.frequency,
        "territorial": d.territorial,
        "first_period": periods[0] if periods else None,
        "last_period": periods[-1] if periods else None,
        "periods": len(periods),
        "items": _regions(d),
        "meta": d.meta,
        "page_url": d.page_url,
        "request_url": d.request_url,
        "retrieved_at": d.retrieved_at.isoformat(),
        "cached": status != "live",
        "stale": status == "stale",
        "license": CC_BY_4,
        "license_url": CC_BY_4_URL,
    }


# --- dataset --------------------------------------------------------------------------------------------


def _column(d: IndicatorData) -> str:
    return f"siat_{d.id}"


def _part(d: IndicatorData, codes: set[str] | None, years: tuple[int | None, int | None], notes: list[str]):
    y1, y2 = years
    rows = [
        r
        for r in d.rows
        if (codes is None or r.code in codes)
        and (y1 is None or period_year(r.period) >= y1)
        and (y2 is None or period_year(r.period) <= y2)
    ]
    col = _column(d)
    part = pd.DataFrame(
        [(r.code, r.period, r.value) for r in rows], columns=["code", "period", col]
    ).drop_duplicates()
    dup = part.duplicated(["code", "period"], keep=False)
    if dup.any():  # the same item twice with different values: never pick one arbitrarily
        clash = part[dup].groupby(["code", "period"])[col].nunique(dropna=False) > 1
        clashing = clash[clash].index.tolist()
        part = part.drop_duplicates(["code", "period"]).set_index(["code", "period"])
        part.loc[clashing, col] = None
        part = part.reset_index()
        if clashing:
            notes.append(
                f"SIAT {d.id}: {len(clashing)} ta (obyekt, davr) uchun faylda bir-biriga zid qiymatlar bor — "
                "qiymat bo‘sh qoldirildi."
            )
    return part


def build_frame(
    items: list[IndicatorData],
    regions: list[str] | None = None,
    years: tuple[int | None, int | None] = (None, None),
) -> tuple[Parsed, dict[str, Any]]:
    """Long frame of the requested indicators; values exactly as published, nothing filled or interpolated.
    Returns the parsed table and what was selected (level, item codes) for the provenance."""
    freqs = {d.frequency for d in items}
    if len(freqs) > 1:
        detail = ", ".join(f"{d.id} — {FREQUENCY_LABEL[d.frequency]}" for d in items)
        raise SiatError(
            "bad_request", f"Turli davriylikdagi ko‘rsatkichlar bitta jadvalga birlashtirilmaydi ({detail})."
        )
    freq = freqs.pop()
    other = [d for d in items if not d.territorial]
    notes: list[str] = []
    if other:
        if len(items) > 1:
            raise SiatError(
                "bad_request",
                f"SIAT {other[0].id} hududlar kesimida emas (tasniflagich: "
                f"{other[0].meta.get('classifier') or 'boshqa'}). "
                "Bunday ko‘rsatkich bittadan import qilinadi.",
            )
        if regions:
            raise SiatError(
                "bad_request", f"SIAT {other[0].id} hududlar kesimida emas — hudud tanlab bo‘lmaydi."
            )
        level, codes = "classifier", None
    else:
        bad = [c for c in regions or [] if not REGION_RE.match(c)]
        if bad:
            raise SiatError(
                "bad_request",
                f"Hudud kodi noto‘g‘ri (SOATO, masalan 1703; 1700 — respublika): {', '.join(bad)}.",
            )
        have = [{r.code for r in d.rows} for d in items]
        if regions:
            codes = set(regions)
            for d, h in zip(items, have, strict=True):
                missing = sorted(codes - h)
                if missing:
                    notes.append(f"SIAT {d.id}: quyidagi hududlar faylda yo‘q: {', '.join(missing)}.")
        elif all(h - {REPUBLIC} for h in have):
            codes = set().union(*have) - {REPUBLIC}
        else:
            codes = {REPUBLIC}
            if any(h - {REPUBLIC} for h in have):
                notes.append(
                    "Ko‘rsatkichlardan biri faqat respublika darajasida, shuning uchun hammasi uchun "
                    "respublika qatori olindi."
                )
        level = "republic" if codes == {REPUBLIC} else "regions"
        if level == "regions" and REPUBLIC in codes:
            notes.append(
                "«O‘zbekiston Respublikasi» qatori hududlar yig‘indisi — panel tahlilida uni chiqarib "
                "tashlang."
            )
    frame: pd.DataFrame | None = None
    for d in items:
        part = _part(d, codes, years, notes)
        frame = part if frame is None else frame.merge(part, on=["code", "period"], how="outer")
    assert frame is not None
    cols = [_column(d) for d in items]
    frame = frame.dropna(subset=cols, how="all")
    if frame.empty:
        raise SiatError("not_found", "Tanlangan davr va hududlar uchun SIAT da qiymatlar yo‘q.")
    names: dict[str, str] = {}
    for d in items:
        for r in d.rows:
            names.setdefault(r.code, r.name)
    if level == "classifier":  # file order of the classifier items (their codes are not always sortable)
        order = {c: i for i, c in enumerate(dict.fromkeys(r.code for r in items[0].rows))}
    else:
        order = {c: i for i, c in enumerate(sorted(names))}
    frame = frame.assign(_o=frame["code"].map(order)).sort_values(["_o", "period"]).drop(columns="_o")
    frame = frame.reset_index(drop=True)
    period_col = "Yil" if freq == "A" else "Davr"
    out = pd.DataFrame()
    info_cols: list[ColumnInfo] = []
    if level == "regions":
        out["Hudud"] = frame["code"].map(names)
        info_cols.append(ColumnInfo("Hudud", "Hudud", "text", 0, note="Hudud (SIAT, SOATO tasnifi bo‘yicha)"))
    elif level == "classifier":
        out["Kod"] = frame["code"]
        out["Toifa"] = frame["code"].map(names)
        cls = items[0].meta.get("classifier") or "SIAT tasniflagichi"
        info_cols += [
            ColumnInfo("Kod", "Kod", "text", 0, note=f"Tasniflagich kodi ({cls})"),
            ColumnInfo("Toifa", "Toifa", "text", 0, note=f"Tasniflagich bandi ({cls})"),
        ]
    if freq == "A":
        out[period_col] = frame["period"].map(int).astype("int64")
        info_cols.append(ColumnInfo(period_col, period_col, "integer", 0))
    else:
        out[period_col] = frame["period"]
        fmt = "YYYY-Qn" if freq == "Q" else "YYYY-MM"
        info_cols.append(ColumnInfo(period_col, period_col, "text", 0, note=f"Davr ({fmt})"))
    report = []
    y1, y2 = years
    for d in items:
        col = _column(d)
        out[col] = frame[col].astype("float64")
        missing = int(out[col].isna().sum())
        unit = d.meta.get("unit")
        info_cols.append(
            ColumnInfo(col, d.name, "numeric", missing, note=f"{d.name} [{unit}]" if unit else d.name)
        )
        if missing:
            report.append(f"SIAT {d.id}: {missing} ta qatorda qiymat yo‘q (to‘ldirilmadi).")
        if d.non_numeric:
            report.append(
                f"SIAT {d.id}: son bo‘lmagan kataklar bo‘sh qoldirildi ({', '.join(d.non_numeric[:5])})."
            )
        if d.skipped_columns:
            sample = ", ".join(d.skipped_columns[:3]) + (" …" if len(d.skipped_columns) > 3 else "")
            report.append(
                f"SIAT {d.id}: faylda davr bo‘lmagan {len(d.skipped_columns)} ta ustun bor ({sample}) "
                "— olinmadi."
            )
        if d.other_periods:
            report.append(
                f"SIAT {d.id}: boshqa davriylikdagi {d.other_periods} ta qiymat olinmadi "
                f"(jadval {FREQUENCY_LABEL[freq]})."
            )
        if d.district_rows:
            report.append(
                f"SIAT {d.id}: tuman/shahar darajasidagi {d.district_rows} ta qator olinmadi "
                "(faqat respublika va viloyatlar)."
            )
        if freq == "A" and y1 is not None and y2 is not None:
            span = range(y1, y2 + 1)
            present = out[out[col].notna()]
            ent = "Hudud" if "Hudud" in out else "Kod" if "Kod" in out else None
            gaps = []
            groups = present.groupby(ent)[period_col] if ent else [("Respublika", present[period_col])]
            for key, ys in groups:
                miss = [y for y in span if y not in set(ys)]
                if miss:
                    gaps.append(f"{key}: {_years_text(miss)}")
            if gaps:
                report.append(
                    f"SIAT {d.id}: so‘ralgan {y1}–{y2} davrida qiymati yo‘q yillar (to‘ldirilmadi) — "
                    + "; ".join(gaps[:10])
                    + (" …" if len(gaps) > 10 else "")
                    + "."
                )
        if d.meta.get("note"):
            report.append(f"SIAT {d.id} izohi (agentlik): {d.meta['note'][:400]}")
    report = [f"{len(out)} ta qator, {len(out.columns)} ta ustun olindi.", *report, *notes]
    selected = sorted(set(frame["code"]), key=lambda c: order.get(c, 0))
    return Parsed(frame=out, columns=info_cols, report=report), {"level": level, "items": selected}


def _default_title(items: list[IndicatorData], level: str, n_items: int, out: pd.DataFrame) -> str:
    what = items[0].name if len(items) == 1 else ", ".join(str(d.id) for d in items)
    where = {"regions": f"{n_items} hudud", "republic": "respublika", "classifier": f"{n_items} toifa"}[level]
    period = "Yil" if "Yil" in out else "Davr"
    span = f"{out[period].min()}–{out[period].max()}"
    return f"SIAT: {what} ({where}, {span})"


async def prepare_siat(
    indicator_ids: list[int],
    regions: list[str] | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    *,
    client: SiatClient | None = None,
) -> tuple[Parsed, dict[str, Any], str]:
    """(table, provenance, default title) of an import, not saved (also used by app/datasources/auto.py)."""
    if year_from is not None and year_to is not None and year_from > year_to:
        raise DatasetError(422, "Boshlang‘ich yil oxirgi yildan katta bo‘lmasligi kerak.")
    ids = list(dict.fromkeys(indicator_ids))
    if not 1 <= len(ids) <= MAX_INDICATORS:
        raise DatasetError(422, f"Bir martada 1–{MAX_INDICATORS} ta SIAT ko‘rsatkichi import qilinadi.")
    client = client or client_from_settings()
    try:
        end = asyncio.get_running_loop().time() + IMPORT_DEADLINE_SECONDS
        results = [await fetch_indicator(client, i, end) for i in ids]
        items = [d for d, _ in results]
        parsed, selected = build_frame(items, regions, (year_from, year_to))
    except SiatError as e:
        raise _error(e) from e
    cached = any(s != "live" for _, s in results)
    stale = [d for d, s in results if s == "stale"]
    retrieved = min(d.retrieved_at for d in items)
    parsed.report.insert(
        1,
        f"Manba: {SIAT_PUBLISHER}, {SIAT_TITLE} ({SIAT_URL}), litsenziya {CC_BY_4}; ko‘rsatkichlar: "
        + "; ".join(f"{d.id} — {d.name}" for d in items)
        + f"; olingan: {retrieved.date().isoformat()}"
        + ("; keshdan" if cached else "")
        + ".",
    )
    if stale:
        parsed.report.insert(
            2,
            "Diqqat: SIAT hozir javob bermadi — oxirgi saqlangan nusxa ishlatildi ("
            + ", ".join(f"{d.id}: {d.retrieved_at.date().isoformat()}" for d in stale)
            + "). Ma’lumot eskirgan bo‘lishi mumkin.",
        )
    provenance = {
        "source": SOURCE,
        "via": "siat_api",
        "publisher": SIAT_PUBLISHER,
        "title": SIAT_TITLE,
        "url": SIAT_URL,
        "license": CC_BY_4,
        "license_url": CC_BY_4_URL,
        "license_basis": LICENSE_BASIS,
        "retrieved_at": retrieved.isoformat(),
        "indicators": {d.code: d.name for d in items},
        "pages": [d.page_url for d in items],
        "request_urls": [d.request_url for d in items],
        "indicator_meta": {
            str(d.id): {
                **d.meta,
                "column": _column(d),
                "frequency": d.frequency,
                "page": d.page_url,
                "request_url": d.request_url,
                "retrieved_at": d.retrieved_at.isoformat(),
                "cached": s != "live",
                "stale": s == "stale",
            }
            for d, s in results
        },
        "data_version": sorted({d.meta["last_modified"] for d in items if d.meta.get("last_modified")}),
        "level": selected["level"],
        "items": selected["items"],
        "regions": regions,
        "years": [year_from, year_to],
        "frequency": items[0].frequency,
        "cached": cached,
        "stale": bool(stale),
        "is_sample": False,
    }
    default = _default_title(items, selected["level"], len(selected["items"]), parsed.frame)
    return parsed, provenance, default


async def import_siat(
    db: Session,
    user_id: int,
    indicator_ids: list[int],
    regions: list[str] | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    *,
    title: str = "",
    client: SiatClient | None = None,
) -> Dataset:
    parsed, provenance, default = await prepare_siat(
        indicator_ids, regions, year_from, year_to, client=client
    )
    return save_frame(
        db, user_id, parsed, title=(title.strip() or default), source=SOURCE, provenance=provenance
    )
