"""Orphan-file cleanup (ADR-024 addendum): files in the store that no database row points to.

Before the `delete-user` fix (PR #80) deleting a user removed their document and dataset rows by
`ON DELETE CASCADE` but left the files behind, confidential ones included. An upload that fails after the
file is written and before its row is committed leaves a file too. This module finds such files and, only
when asked, deletes them.

Safety rules:
- Only the key prefixes the app writes user files to are scanned (`SCANNED_PREFIXES`, the same folders as
  `scripts/backup.py` `DATA_DIRS`). Nothing else under STORAGE_DIR (e.g. the model cache) is looked at.
- Files are listed *before* the referenced locations are read, and files younger than `min_age` are never
  orphans: an upload writes its file first and commits its row afterwards (ADR-024 "Yozish butunligi"),
  so a fresh file without a row may be an upload in progress.
- `delete_orphans` refuses to run when the database references files but none of them is in the store:
  that looks like a wrong STORAGE_DIR or database, not like orphans. When the database references no file
  at all, every file is an orphan; that is legitimate (all users deleted) but is also what a wrong or freshly
  restored-empty DATABASE_URL looks like, so it needs an explicit `allow_empty_db`.
"""

import os
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Dataset, Document
from app.storage.base import Storage, StoredFile

SCANNED_PREFIXES = ("uploads", "datasets")
DEFAULT_MIN_AGE = timedelta(hours=24)


def _same(location: str) -> str:
    """Comparison form of a location. Local locations are paths written as ``str(Path(STORAGE_DIR) / key)``;
    a relative STORAGE_DIR (``./data``) and an absolute one name the same file, so compare absolute paths."""
    if "://" in location:  # a future remote backend (s3://bucket/key) compares verbatim
        return location
    return os.path.normpath(os.path.abspath(location))


def referenced_locations(db: Session) -> set[str]:
    """Every file location stored in the database (documents and both dataset files)."""
    found: set[str] = set(db.execute(select(Document.storage_path)).scalars())
    for data_path, original_path in db.execute(select(Dataset.data_path, Dataset.original_path)):
        found.update(p for p in (data_path, original_path) if p)
    return found


@dataclass
class OrphanScan:
    scanned: int = 0  # files listed under SCANNED_PREFIXES
    orphans: list[StoredFile] = field(default_factory=list)  # old enough and no row points to them
    recent: list[StoredFile] = field(default_factory=list)  # no row (yet), but younger than min_age: kept
    referenced: int = 0  # distinct locations stored in the database
    referenced_present: int = 0  # of those, found among the listed files
    min_age: timedelta = DEFAULT_MIN_AGE

    @property
    def orphan_bytes(self) -> int:
        return sum(f.size for f in self.orphans)

    @property
    def looks_misconfigured(self) -> bool:
        """Rows point to files, yet none of them is in this store: wrong STORAGE_DIR or database."""
        return self.referenced > 0 and self.referenced_present == 0 and bool(self.orphans)

    @property
    def database_has_no_files(self) -> bool:
        """No row points to any file, so every listed file is an orphan."""
        return self.referenced == 0 and bool(self.orphans)


def find_orphans(
    db: Session, storage: Storage, *, min_age: timedelta = DEFAULT_MIN_AGE, now: datetime | None = None
) -> OrphanScan:
    """Read-only: list the store, then the database, and classify every listed file."""
    now = now or datetime.now(UTC)
    files = [f for prefix in SCANNED_PREFIXES for f in storage.list_files(prefix)]
    # Read the rows only after listing: a row committed in between can only turn an orphan into a kept file.
    refs = {_same(loc) for loc in referenced_locations(db)}
    scan = OrphanScan(scanned=len(files), referenced=len(refs), min_age=min_age)
    for f in files:
        if _same(f.location) in refs:
            scan.referenced_present += 1
        elif now - f.modified < min_age:
            scan.recent.append(f)
        else:
            scan.orphans.append(f)
    return scan


class CleanupRefused(RuntimeError):
    pass


def delete_orphans(
    db: Session, storage: Storage, scan: OrphanScan, *, allow_empty_db: bool = False
) -> tuple[int, list[tuple[str, str]]]:
    """Delete the files of `scan.orphans`. Each file is checked against the database once more right before
    it is deleted (a row may have appeared since the scan). Returns (deleted, [(location, error), ...])."""
    if scan.looks_misconfigured:
        raise CleanupRefused("database rows point to files, but none of them is in this store")
    if scan.database_has_no_files and not allow_empty_db:
        raise CleanupRefused("the database references no file; allow_empty_db deletes every file")
    deleted, failed = 0, []
    refs = {_same(loc) for loc in referenced_locations(db)}
    for f in scan.orphans:
        if _same(f.location) in refs:
            continue
        try:
            storage.delete(f.location)
        except OSError as e:
            failed.append((f.location, f"{type(e).__name__}: {e}"))
        else:
            deleted += 1
    return deleted, failed
