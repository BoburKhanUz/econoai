"""File storage seam (ADR-007, ADR-024): every user file (uploaded documents, dataset originals and cleaned
CSVs) is written, read and deleted through a `Storage`. MVP backend: `LocalStorage` (the `appdata` volume).

Callers name a file by a *key* relative to the storage root (``uploads/<uuid>.pdf``); `save` returns the
*location* string that is stored in the database (`documents.storage_path`, `datasets.data_path`,
`datasets.original_path`). Later calls take that location back, so rows written before a change of backend
keep pointing at their file.
"""

from app.storage.base import Storage, StorageError, StoredFile, validate_key
from app.storage.factory import get_storage
from app.storage.local import LocalStorage

__all__ = ["LocalStorage", "Storage", "StorageError", "StoredFile", "get_storage", "validate_key"]
