"""One-off re-check of datasets flagged confidential by the sensitive-data detector (D-01, ADR-018).

Before the detector fix, the fractional digits of full-precision numbers (str(17.5241796514054)) matched the
JSHSHIR pattern, so World Bank imports and ordinary Excel exports were marked `sensitive_data`: sticky and
local-only AI. This module scans each such dataset again with the current detector and, only with
``apply=True``, clears the flag when nothing is found any more.

Rules (ADR-018):
- only `confidential_reason == 'sensitive_data'` is considered; a user-set flag (`'user'`) is never touched;
- if the current detector still finds anything, the flag stays as it is;
- if the stored data file cannot be read, the flag stays as it is;
- a cleared dataset keeps an audit line in its report.

Documents (ADR-033) are checked again on the text stored when they were parsed: no file is parsed twice.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.datasets.parsing import ColumnInfo
from app.datasets.service import SENSITIVE_NOTE, _sensitive_scan, load_frame
from app.db.models import Dataset, Document, DocumentChunk, User
from app.llm.privacy import detect_sensitive_document

KEEP, CLEAR, ERROR = "keep", "clear", "error"


@dataclass
class RescanItem:
    dataset_id: str  # or the document's id, with source "document"
    owner: str
    source: str
    title: str
    old_flags: list[str]
    new_flags: list[str] = field(default_factory=list)
    action: str = KEEP
    error: str | None = None


def cleared_note(old_flags: list[str], when: datetime) -> str:
    flags = ", ".join(old_flags) or "—"
    return (
        f"Maxfiylik belgisi {when:%Y-%m-%d} da qayta tekshiruvda olib tashlandi: tuzatilgan detektor "
        f"hech narsa topmadi (avvalgi belgi: {flags})."
    )


def rescan_confidential(
    db: Session, *, apply: bool = False, source: str | None = None, now: datetime | None = None
) -> list[RescanItem]:
    """Return one item per `sensitive_data` dataset; change rows and commit only when ``apply`` is true."""
    when = now or datetime.now(UTC)
    stmt = (
        select(Dataset, User.email)
        .join(User, User.id == Dataset.user_id)
        .where(Dataset.confidential.is_(True), Dataset.confidential_reason == "sensitive_data")
        .order_by(Dataset.created_at, Dataset.id)
    )
    if source:
        stmt = stmt.where(Dataset.source == source)
    if apply:
        stmt = stmt.with_for_update(of=Dataset)
    items: list[RescanItem] = []
    for ds, email in db.execute(stmt).all():
        item = RescanItem(
            dataset_id=str(ds.id),
            owner=email,
            source=ds.source,
            title=ds.title,
            old_flags=list(ds.privacy_flags or []),
        )
        try:
            columns = [ColumnInfo(**c) for c in ds.columns]
            findings = _sensitive_scan(load_frame(ds), columns)
        except Exception as e:  # noqa: BLE001 - unreadable file or schema: keep the flag, report why
            item.action, item.error = ERROR, f"{type(e).__name__}: {e}"[:200]
            items.append(item)
            continue
        item.new_flags = [f.kind for f in findings]
        item.action = KEEP if findings else CLEAR
        if apply and item.action == CLEAR:
            ds.confidential, ds.confidential_reason, ds.privacy_flags = False, None, []
            ds.report = [line for line in (ds.report or []) if line != SENSITIVE_NOTE] + [
                cleared_note(item.old_flags, when)
            ]
        items.append(item)
    if apply:
        db.commit()
    else:
        db.rollback()
    return items


def rescan_documents(db: Session, *, apply: bool = False) -> list[RescanItem]:
    """The same for documents. One that is not parsed yet is left alone: the worker checks it itself."""
    stmt = (
        select(Document, User.email)
        .join(User, User.id == Document.user_id)
        .where(
            Document.confidential.is_(True),
            Document.confidential_reason == "sensitive_data",
            Document.status == "ready",
        )
        .order_by(Document.created_at, Document.id)
    )
    if apply:
        stmt = stmt.with_for_update(of=Document)
    items: list[RescanItem] = []
    for doc, email in db.execute(stmt).all():
        item = RescanItem(str(doc.id), email, "document", doc.title, list(doc.privacy_flags or []))
        chunks = db.scalars(
            select(DocumentChunk.content)
            .where(DocumentChunk.document_id == doc.id)
            .order_by(DocumentChunk.ord)
        ).all()
        if not chunks:
            item.action, item.error = ERROR, "matn bo‘laklari yo‘q"
        else:
            item.new_flags = [f.kind for f in detect_sensitive_document("\n".join(chunks))]
            item.action = KEEP if item.new_flags else CLEAR
        if apply and item.action == CLEAR:
            doc.confidential, doc.confidential_reason, doc.privacy_flags = False, None, []
        items.append(item)
    if apply:
        db.commit()
    else:
        db.rollback()
    return items
