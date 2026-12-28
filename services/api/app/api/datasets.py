"""Dataset endpoints (login required). Upload body is the raw CSV/XLSX file (no multipart dependency)."""

import uuid
from typing import Annotated, Any
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import CurrentUser
from app.core.config import get_settings
from app.datasets import service
from app.datasets.service import DatasetError
from app.db.models import Dataset
from app.db.session import get_session

router = APIRouter(prefix="/api/datasets", tags=["datasets"])
SessionDep = Annotated[Session, Depends(get_session, scope="function")]


class WorldBankIn(BaseModel):
    indicators: list[str] = Field(min_length=1, max_length=5, description="WDI codes, e.g. FP.CPI.TOTL.ZG")
    countries: list[str] = Field(min_length=1, max_length=30, description="ISO3 codes, e.g. UZB")
    year_from: int = Field(default=2000, ge=1960, le=2100)
    year_to: int = Field(default=2025, ge=1960, le=2100)
    title: str = Field(default="", max_length=300)


class SiatIn(BaseModel):
    indicators: list[int] = Field(
        min_length=1, max_length=5, description="SIAT indicator ids (siat.stat.uz/data/<id>/), e.g. 246"
    )
    regions: list[str] | None = Field(
        default=None,
        max_length=20,
        description="SOATO codes (1700 = Republic, 1703 = Andijon, ...); empty = all regions, or the "
        "Republic when an indicator has no regional breakdown",
    )
    year_from: int | None = Field(default=None, ge=1900, le=2100, description="empty = first available")
    year_to: int | None = Field(default=None, ge=1900, le=2100, description="empty = last available")
    title: str = Field(default="", max_length=300)


class ImfIn(BaseModel):
    indicators: list[str] = Field(
        min_length=1, max_length=5, description="IMF WEO indicator codes, e.g. NGDP_RPCH, PCPIPCH"
    )
    countries: list[str] = Field(
        default_factory=lambda: ["UZB"], min_length=1, max_length=30, description="ISO3 codes, e.g. UZB"
    )
    year_from: int | None = Field(default=None, ge=1980, le=2100, description="empty = first available")
    year_to: int | None = Field(default=None, ge=1980, le=2100, description="empty = last available")
    include_projections: bool = Field(
        default=False, description="keep IMF staff projections (years after the last actual year)"
    )
    title: str = Field(default="", max_length=300)


class DatasetPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    confidential: bool | None = None


def _err(e: DatasetError) -> JSONResponse:
    return JSONResponse({"detail": e.detail}, status_code=e.status)


@router.post("", status_code=201)
async def upload(
    request: Request,
    user: CurrentUser,
    db: SessionDep,
    filename: Annotated[str, Query(max_length=300)] = "jadval.csv",
    title: Annotated[str, Query(max_length=300)] = "",
    sheet: Annotated[str, Query(max_length=200)] = "",
    confidential: bool = False,
    long_format: Annotated[
        bool, Query(description="years-as-columns table (SIAT export) -> one row per object and year")
    ] = False,
) -> Any:
    limit = get_settings().upload_max_mb * 1024 * 1024
    too_big = DatasetError(413, f"Fayl juda katta (ko‘pi bilan {get_settings().upload_max_mb} MB).")
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        return _err(too_big)
    data = bytearray()
    async for part in request.stream():
        data.extend(part)
        if len(data) > limit:
            return _err(too_big)
    try:
        # Parsing a large table takes seconds (CPU-bound pandas); off the event loop so other
        # requests (SSE progress, health checks) are not frozen meanwhile.
        ds = await run_in_threadpool(
            service.store_upload,
            db,
            user.id,
            bytes(data),
            unquote(filename),
            title=unquote(title),
            sheet=unquote(sheet),
            confidential=confidential,
            long_format=long_format,
        )
    except DatasetError as e:
        return _err(e)
    return {**service.dataset_out(ds), "preview": await run_in_threadpool(service.preview, ds)}


@router.post("/worldbank", status_code=201)
async def import_worldbank(body: WorldBankIn, user: CurrentUser, db: SessionDep) -> Any:
    """Import World Bank WDI indicators as a dataset (v2 API, Data360 fallback, Postgres cache)."""
    from app.datasources.service import import_worldbank as run_import

    codes = list(dict.fromkeys(c.strip().upper() for c in body.indicators))
    countries = list(dict.fromkeys(c.strip().upper() for c in body.countries))
    try:
        ds = await run_import(db, user.id, codes, countries, body.year_from, body.year_to, title=body.title)
    except DatasetError as e:
        return _err(e)
    return {**service.dataset_out(ds), "preview": service.preview(ds)}


@router.get("/siat/indicators")
async def siat_indicators(
    user: CurrentUser,
    q: Annotated[str, Query(min_length=1, max_length=200, description="name words, id or code prefix")],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> Any:
    """Search the SIAT catalogue (uz / uzc / ru / en names, indicator id, agency code prefix); cached."""
    from app.datasources.siat_service import search_indicators

    try:
        return await search_indicators(q.strip(), limit)
    except DatasetError as e:
        return _err(e)


@router.get("/siat/indicators/{indicator_id}")
async def siat_indicator(indicator_id: int, user: CurrentUser) -> Any:
    """One indicator before import: name, unit, periods, regions / classifier items, agency notes."""
    from app.datasources.siat_service import indicator_details

    try:
        return await indicator_details(indicator_id)
    except DatasetError as e:
        return _err(e)


@router.post("/siat", status_code=201)
async def import_siat(body: SiatIn, user: CurrentUser, db: SessionDep) -> Any:
    """Import SIAT indicators (Statistics Agency of Uzbekistan, CC BY 4.0) as a dataset (Postgres cache)."""
    from app.datasources.siat_service import import_siat as run_import

    regions = list(dict.fromkeys(r.strip() for r in body.regions)) if body.regions else None
    try:
        ds = await run_import(
            db, user.id, body.indicators, regions, body.year_from, body.year_to, title=body.title
        )
    except DatasetError as e:
        return _err(e)
    return {**service.dataset_out(ds), "preview": service.preview(ds)}


@router.get("/imf/indicators")
async def imf_indicators(
    user: CurrentUser,
    q: Annotated[str, Query(min_length=1, max_length=200, description="code or name words (English)")],
    country: Annotated[str, Query(min_length=3, max_length=3, description="ISO3, availability mark")] = "UZB",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> Any:
    """Search the IMF WEO indicator list; marks which indicators have data for `country`; cached."""
    from app.datasources.imf_service import search_indicators

    try:
        return await search_indicators(q.strip(), country.strip().upper(), limit)
    except DatasetError as e:
        return _err(e)


@router.get("/imf/indicators/{code}")
async def imf_indicator(
    code: str,
    user: CurrentUser,
    countries: Annotated[str, Query(max_length=200, description="comma-separated ISO3 codes")] = "UZB",
) -> Any:
    """One WEO indicator before import: per country years, last actual year and projection years."""
    from app.datasources.imf_service import indicator_details

    iso3 = [c.strip().upper() for c in countries.split(",") if c.strip()]
    try:
        return await indicator_details(code.strip().upper(), iso3 or None)
    except DatasetError as e:
        return _err(e)


@router.post("/imf", status_code=201)
async def import_imf(body: ImfIn, user: CurrentUser, db: SessionDep) -> Any:
    """Import IMF World Economic Outlook indicators (attribution to the IMF) as a dataset (Postgres cache)."""
    from app.datasources.imf_service import import_imf as run_import

    codes = [c.strip().upper() for c in body.indicators]
    countries = [c.strip().upper() for c in body.countries]
    try:
        ds = await run_import(
            db,
            user.id,
            codes,
            countries,
            body.year_from,
            body.year_to,
            include_projections=body.include_projections,
            title=body.title,
        )
    except DatasetError as e:
        return _err(e)
    return {**service.dataset_out(ds), "preview": service.preview(ds)}


@router.get("")
def list_datasets(user: CurrentUser, db: SessionDep) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(Dataset).where(Dataset.user_id == user.id).order_by(Dataset.created_at.desc()).limit(200)
    )
    return [service.dataset_out(d) for d in rows]


@router.get("/{dataset_id}", response_model=None)
def get_dataset(dataset_id: uuid.UUID, user: CurrentUser, db: SessionDep) -> Any:
    try:
        ds = service.get_owned(db, user.id, dataset_id)
    except DatasetError as e:
        return _err(e)
    return {**service.dataset_out(ds), "preview": service.preview(ds)}


@router.patch("/{dataset_id}", response_model=None)
def patch_dataset(dataset_id: uuid.UUID, body: DatasetPatch, user: CurrentUser, db: SessionDep) -> Any:
    try:
        ds = service.get_owned(db, user.id, dataset_id)
    except DatasetError as e:
        return _err(e)
    if body.confidential is False and ds.confidential:
        return _err(DatasetError(409, "Maxfiy belgisini olib tashlab bo‘lmaydi."))
    if body.confidential and not ds.confidential:
        ds.confidential, ds.confidential_reason = True, "user"
    if body.title is not None:
        ds.title = body.title.strip()
    db.commit()
    return service.dataset_out(ds)


@router.delete("/{dataset_id}", status_code=204, response_model=None)
def delete_dataset(dataset_id: uuid.UUID, user: CurrentUser, db: SessionDep) -> Any:
    try:
        ds = service.get_owned(db, user.id, dataset_id)
    except DatasetError as e:
        return _err(e)
    service.delete_dataset(db, ds)
    return None
