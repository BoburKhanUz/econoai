"""Dataset storage: original file + cleaned CSV in the file storage (`app/storage`, ADR-024; local layout:
STORAGE_DIR/datasets), schema and report in Postgres."""

import hashlib
import uuid
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.datasets.declared_source import read_declared_source, report_line
from app.datasets.parsing import ColumnInfo, DatasetParseError, Parsed, parse_table, to_long
from app.db.models import Dataset
from app.llm.privacy import detect_sensitive
from app.storage import get_storage

PREVIEW_ROWS = 20
SENSITIVE_SCAN_CHARS = 200_000
ALLOWED_EXT = (".csv", ".txt", ".tsv", ".xlsx", ".xlsm")
SENSITIVE_NOTE = "Shaxsiy/maxfiy ma’lumot aniqlandi — AI sharhi faqat lokal modelda."


class DatasetError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def data_key(ds_id: uuid.UUID) -> str:
    """Storage key of the cleaned CSV (ADR-013 layout: ``<STORAGE_DIR>/datasets/<uuid>.csv``)."""
    return f"datasets/{ds_id}.csv"


def original_key(ds_id: uuid.UUID, ext: str) -> str:
    """Storage key of the uploaded original (``<STORAGE_DIR>/datasets/<uuid>.orig<ext>``, ext with a dot)."""
    return f"datasets/{ds_id}.orig{ext}"


def _sensitive_scan(frame: pd.DataFrame, columns: list[ColumnInfo]) -> list:
    parts = [" ".join(c.original for c in columns)]
    budget = SENSITIVE_SCAN_CHARS
    for c in columns:  # numeric columns too: a 14-digit JSHSHIR is read as an integer
        if c.type == "datetime" or budget <= 0:
            continue
        values = frame[c.name].dropna().head(5000)
        if c.type in ("integer", "numeric"):
            # Identifiers (JSHSHIR, card, account, phone) are whole numbers. Fractional values are not
            # scanned: str(17.5241796514054) has a 13-digit tail that looked like a JSHSHIR, which made
            # every full-precision World Bank import "confidential" (sticky, local-only AI).
            values = values[values.map(lambda v: float(v).is_integer())].map(lambda v: str(int(v)))
        # " ; " cannot be part of any detector pattern, so a match never spans two cells
        # (space-joined years "2001 2002 2003 2004" looked like a card number).
        chunk = " ; ".join(str(v) for v in values)[:budget]
        parts.append(chunk)
        budget -= len(chunk)
    return detect_sensitive("\n".join(parts))


def save_frame(
    db: Session,
    user_id: int,
    parsed: Parsed,
    *,
    title: str,
    source: str,
    confidential: bool = False,
    filename: str | None = None,
    original: bytes | None = None,
    provenance: dict[str, Any] | None = None,
) -> Dataset:
    settings = get_settings()
    storage = get_storage(settings)
    ds_id = uuid.uuid4()
    original_path = None
    if original is not None:
        ext = Path(filename or "").suffix.lower() or ".bin"
        original_path = storage.save(original_key(ds_id, ext), original)
    frame = parsed.frame.copy()
    for c in parsed.columns:
        if c.type == "datetime":
            frame[c.name] = frame[c.name].dt.strftime("%Y-%m-%dT%H:%M:%S")
    # The same bytes `frame.to_csv(path)` wrote: UTF-8, os.linesep line endings.
    data_path = storage.save(data_key(ds_id), frame.to_csv(index=False).encode("utf-8"))
    findings = _sensitive_scan(parsed.frame, parsed.columns)
    reason = "user" if confidential else ("sensitive_data" if findings else None)
    ds = Dataset(
        id=ds_id,
        user_id=user_id,
        title=title[:300],
        source=source,
        filename=filename,
        size_bytes=len(original) if original is not None else None,
        sha256=hashlib.sha256(original).hexdigest() if original is not None else None,
        original_path=original_path,
        data_path=data_path,
        sheet=parsed.sheet,
        rows=len(parsed.frame),
        columns=[c.__dict__ for c in parsed.columns],
        report=parsed.report + ([SENSITIVE_NOTE] if findings else []),
        provenance=provenance,
        confidential=bool(reason),
        confidential_reason=reason,
        privacy_flags=[f.kind for f in findings],
    )
    db.add(ds)
    db.commit()
    return ds


def store_upload(
    db: Session,
    user_id: int,
    data: bytes,
    filename: str,
    *,
    title: str = "",
    sheet: str | None = None,
    confidential: bool = False,
    long_format: bool = False,
) -> Dataset:
    settings = get_settings()
    if len(data) > settings.upload_max_mb * 1024 * 1024:
        raise DatasetError(413, f"Fayl juda katta (ko‘pi bilan {settings.upload_max_mb} MB).")
    filename = (Path(filename).name or "jadval.csv")[:300]
    if not filename.lower().endswith(ALLOWED_EXT) and not data.startswith(b"PK\x03\x04"):
        raise DatasetError(415, "Faqat CSV yoki XLSX fayllar qabul qilinadi.")
    try:
        parsed = parse_table(data, filename, sheet=sheet or None)
        if long_format:
            parsed = to_long(parsed)
    except DatasetParseError as e:
        raise DatasetError(422, e.message) from e
    # Source declared in the file itself (SIAT «Manba» sheet, R-5); None for any other upload.
    provenance = read_declared_source(data)
    if provenance is not None:
        provenance["long_format"] = long_format
        parsed.report.insert(0, report_line(provenance))
    return save_frame(
        db,
        user_id,
        parsed,
        title=title.strip() or Path(filename).stem,
        source="upload",
        confidential=confidential,
        filename=filename,
        original=data,
        provenance=provenance,
    )


def load_frame(ds: Dataset, nrows: int | None = None) -> pd.DataFrame:
    types = {c["name"]: c["type"] for c in ds.columns}
    dtypes = {n: "string" for n, t in types.items() if t == "text"}
    with get_storage().open(ds.data_path) as f:
        frame = pd.read_csv(f, dtype=dtypes, keep_default_na=True, nrows=nrows)
    for n, t in types.items():
        if t == "datetime":
            frame[n] = pd.to_datetime(frame[n], errors="coerce")
        elif t == "text":
            frame[n] = frame[n].astype(object).where(frame[n].notna(), None)
    return frame


def get_owned(db: Session, user_id: int, dataset_id: uuid.UUID) -> Dataset:
    ds = db.get(Dataset, dataset_id)
    if ds is None or ds.user_id != user_id:
        raise DatasetError(404, "Ma’lumotlar to‘plami topilmadi.")
    return ds


def dataset_out(ds: Dataset) -> dict[str, Any]:
    return {
        "id": str(ds.id),
        "title": ds.title,
        "source": ds.source,
        "filename": ds.filename,
        "size_bytes": ds.size_bytes,
        "sheet": ds.sheet,
        "rows": ds.rows,
        "columns": ds.columns,
        "report": ds.report,
        "provenance": ds.provenance,
        "confidential": ds.confidential,
        "confidential_reason": ds.confidential_reason,
        "created_at": ds.created_at.isoformat() if ds.created_at else None,
    }


def preview(ds: Dataset, n: int = PREVIEW_ROWS) -> list[list[Any]]:
    head = load_frame(ds, nrows=n)  # not the whole file: GET /datasets/{id} calls this every time
    rows = []
    for rec in head.itertuples(index=False):
        out = []
        for v in rec:
            if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NaT:
                out.append(None)
            elif isinstance(v, pd.Timestamp):
                out.append(v.isoformat())
            elif hasattr(v, "item"):
                out.append(v.item())
            else:
                out.append(v)
        rows.append(out)
    return rows


def delete_dataset(db: Session, ds: Dataset) -> None:
    storage = get_storage()
    for p in (ds.data_path, ds.original_path):
        if p:
            storage.delete(p)
    db.delete(ds)
    db.commit()
