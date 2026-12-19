"""Reference library: save search results (enriched from Crossref by DOI), list, delete, format."""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.connectors.crossref import CrossrefConnector
from app.connectors.types import ConnectorError, Provenance, Work, normalize_doi
from app.db.models import SavedWork
from app.references.crossref import lookup_doi
from app.references.model import Reference, reference_from_work
from app.references.styles import Style, format_reference

MAX_ITEMS = 1000


class LibraryError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def work_key(work: Work) -> str:
    return f"doi:{work.doi}" if work.doi else f"{work.provenance.source}:{work.source_id}"[:400]


def _existing(db: Session, user_id: int, key: str) -> SavedWork | None:
    return db.scalar(select(SavedWork).where(SavedWork.user_id == user_id, SavedWork.key == key))


def _check_capacity(db: Session, user_id: int) -> None:
    n = db.scalar(select(func.count()).select_from(SavedWork).where(SavedWork.user_id == user_id)) or 0
    if n >= MAX_ITEMS:
        raise LibraryError(409, f"Kutubxonada eng ko‘pi {MAX_ITEMS} ta manba saqlanadi.")


async def save_work(
    db: Session, user_id: int, work: Work, crossref: CrossrefConnector | None, ttl_hours: float
) -> tuple[SavedWork, bool]:
    """Returns (row, created). A work with a DOI is looked up on Crossref; on failure the search result's
    own metadata is used and the failure is recorded in meta_provenance."""
    key = work_key(work)
    found = _existing(db, user_id, key)
    if found is not None:
        return found, False
    _check_capacity(db, user_id)
    reference: Reference = reference_from_work(work)
    meta: dict[str, Any] = {**work.provenance.model_dump(mode="json"), "basis": "search_result"}
    if work.doi and crossref is not None:
        try:
            hit = await lookup_doi(crossref, work.doi, db, ttl_hours)
            reference = hit.reference
            meta = {**hit.provenance, "basis": "crossref_doi"}
        except ConnectorError as e:
            meta["enrichment_error"] = f"crossref: {e.kind}"
    row = SavedWork(
        user_id=user_id,
        key=key,
        doi=work.doi,
        reference=reference.model_dump(mode="json", exclude_none=True),
        work=work.model_dump(mode="json"),
        meta_provenance=meta,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row, True


async def save_doi(
    db: Session, user_id: int, raw_doi: str, crossref: CrossrefConnector, ttl_hours: float
) -> tuple[SavedWork, bool]:
    doi = normalize_doi(raw_doi)
    if not doi:
        raise LibraryError(422, "DOI noto‘g‘ri. Masalan: 10.1016/j.worlddev.2010.10.006")
    found = _existing(db, user_id, f"doi:{doi}")
    if found is not None:
        return found, False
    _check_capacity(db, user_id)
    try:
        hit = await lookup_doi(crossref, doi, db, ttl_hours)
    except ConnectorError as e:
        if e.kind == "bad_request":
            raise LibraryError(404, "Bu DOI Crossref’da topilmadi.") from e
        raise LibraryError(503, "Crossref hozir javob bermayapti. Keyinroq urinib ko‘ring.") from e
    prov = Provenance.model_validate(
        {k: v for k, v in hit.provenance.items() if k in Provenance.model_fields}
    )
    _, works = crossref.parse({"message": {"items": [hit.message]}}, prov)
    row = SavedWork(
        user_id=user_id,
        key=f"doi:{doi}",
        doi=doi,
        reference=hit.reference.model_dump(mode="json", exclude_none=True),
        work=works[0].model_dump(mode="json") if works else None,
        meta_provenance={**hit.provenance, "basis": "crossref_doi"},
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row, True


def list_saved(db: Session, user_id: int) -> list[SavedWork]:
    return list(
        db.scalars(
            select(SavedWork).where(SavedWork.user_id == user_id).order_by(SavedWork.created_at.desc())
        )
    )


def get_owned(db: Session, user_id: int, item_id: uuid.UUID) -> SavedWork:
    row = db.get(SavedWork, item_id)
    if row is None or row.user_id != user_id:
        raise LibraryError(404, "Manba topilmadi.")
    return row


def get_many(db: Session, user_id: int, ids: list[uuid.UUID]) -> list[SavedWork]:
    if not ids:
        return []
    rows = {
        r.id: r
        for r in db.scalars(select(SavedWork).where(SavedWork.user_id == user_id, SavedWork.id.in_(ids)))
    }
    missing = [str(i) for i in ids if i not in rows]
    if missing:
        raise LibraryError(404, "Ba’zi manbalar topilmadi: " + ", ".join(missing[:5]))
    return [rows[i] for i in ids]


def reference_of(row: SavedWork) -> Reference:
    return Reference.model_validate(row.reference)


def abstract_of(row: SavedWork) -> str | None:
    return (row.work or {}).get("abstract") or None


def saved_out(row: SavedWork, style: Style) -> dict[str, Any]:
    ref = reference_of(row)
    formatted = format_reference(ref, style)
    return {
        "id": str(row.id),
        "doi": row.doi,
        "title": ref.full_title(),
        "year": ref.year,
        "type": ref.type,
        "formatted": formatted.model_dump(),
        "has_abstract": bool(abstract_of(row)),
        "meta_provenance": row.meta_provenance,
        "work_source": (row.work or {}).get("provenance", {}).get("source"),
        "created_at": row.created_at.isoformat(),
    }
