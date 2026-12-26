"""`LocalStorage`: files in a directory (the `appdata` volume at /data in Docker, ./data in development).

The on-disk layout and the stored locations are exactly those written before the Storage seam existed
(ADR-011, ADR-013): ``<STORAGE_DIR>/uploads/<uuid>.<ext>`` and ``<STORAGE_DIR>/datasets/<uuid>.csv`` /
``<uuid>.orig<ext>``, and the location is ``str(Path(STORAGE_DIR) / key)``. Existing rows, volumes and
`scripts/backup.py` therefore keep working unchanged.

A location is a filesystem path. Like the code before the seam, any path is accepted when reading or
deleting (rows may point outside the current root, e.g. after STORAGE_DIR moved, or `scripts/eval_rag.py`
corpus files); only `save` is confined to the root.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from app.storage.base import StoredFile, validate_key


class LocalStorage:
    def __init__(self, root: str | Path):
        self.root = Path(root)

    def path_for(self, key: str) -> Path:
        """Filesystem path of a key (the old formula: ``Path(STORAGE_DIR) / "uploads" / name``)."""
        return self.root / validate_key(key)

    def save(self, key: str, data: bytes) -> str:
        path = self.path_for(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return str(path)

    def open(self, location: str) -> BinaryIO:
        return open(location, "rb")  # the caller closes it (`with get_storage().open(...) as f`)

    @contextmanager
    def local_path(self, location: str) -> Iterator[Path]:
        # The file is already local: no copy, and no existence check (the parser reports a missing file).
        yield Path(location)

    def delete(self, location: str) -> None:
        Path(location).unlink(missing_ok=True)

    def exists(self, location: str) -> bool:
        return Path(location).is_file()

    def list_files(self, prefix: str) -> list[StoredFile]:
        """Regular files under ``<root>/<prefix>`` (recursive; symlinks are not followed or listed)."""
        base = self.path_for(prefix)
        if not base.is_dir():
            return []
        found = []
        for path in sorted(base.rglob("*")):
            if path.is_symlink() or not path.is_file():
                continue
            st = path.stat()
            found.append(StoredFile(str(path), st.st_size, datetime.fromtimestamp(st.st_mtime, UTC)))
        return found
