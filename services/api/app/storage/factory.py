"""Backend selection by configuration (`STORAGE_BACKEND`, ADR-024). Only `local` exists in the MVP."""

from app.core.config import Settings, get_settings
from app.storage.base import Storage, StorageError
from app.storage.local import LocalStorage


def get_storage(settings: Settings | None = None) -> Storage:
    """The configured backend. Cheap to build: called per operation, so tests that change STORAGE_DIR
    (and clear the settings cache) get a backend for the new directory."""
    settings = settings or get_settings()
    if settings.storage_backend == "local":
        return LocalStorage(settings.storage_dir)
    raise StorageError(f"unknown STORAGE_BACKEND: {settings.storage_backend!r}")
