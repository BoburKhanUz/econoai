"""The `Storage` protocol (ADR-024). Small on purpose: what documents and datasets need, nothing more."""

from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import BinaryIO, Protocol, runtime_checkable


class StorageError(ValueError):
    """A key or location this backend cannot handle (programming error, never user input)."""


def validate_key(key: str) -> str:
    """A key is a relative POSIX path inside the storage root: no absolute path, no `..`, no empty part."""
    if not key or PurePosixPath(key).is_absolute() or any(part in ("", ".", "..") for part in key.split("/")):
        raise StorageError(f"invalid storage key: {key!r}")
    return key


@dataclass(frozen=True)
class StoredFile:
    """A file found by `Storage.list_files`: its location (as `save` returns it), size and mtime."""

    location: str
    size: int
    modified: datetime  # timezone-aware (UTC)


@runtime_checkable
class Storage(Protocol):
    """Where user files live.

    - ``save(key, data)`` writes the whole file (replacing one with the same key) and returns its *location*:
      an opaque string the caller stores in the database and passes back to the other methods.
    - ``open(location)`` opens the file for binary reading (a context manager / file object). A missing file
      raises ``FileNotFoundError``.
    - ``local_path(location)`` is a context manager yielding a real filesystem path for libraries that need
      one (Docling, pypdfium2). A remote backend downloads a temporary copy and removes it on exit; the path
      is read-only for the caller.
    - ``delete(location)`` removes the file; a missing file is not an error (idempotent).
    - ``exists(location)`` tells whether the file is there.
    - ``list_files(prefix)`` lists the files under a key prefix (``uploads``), each with the location ``save``
      would have returned for it. Used only by the orphan-file cleanup (`app/storage/orphans.py`).
    """

    def save(self, key: str, data: bytes) -> str: ...

    def open(self, location: str) -> BinaryIO: ...

    def local_path(self, location: str) -> AbstractContextManager[Path]: ...

    def delete(self, location: str) -> None: ...

    def exists(self, location: str) -> bool: ...

    def list_files(self, prefix: str) -> list[StoredFile]: ...
