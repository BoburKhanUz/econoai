"""LocalStorage (ADR-024) in a temporary directory: the seam must keep the pre-seam layout and semantics."""

import os
import uuid
from pathlib import Path

import pandas as pd
import pytest

from app.datasets.service import data_key, original_key
from app.documents.service import upload_key
from app.storage import LocalStorage, Storage, StorageError, get_storage, validate_key


def test_local_storage_satisfies_the_protocol(tmp_path):
    assert isinstance(LocalStorage(tmp_path), Storage)


def test_save_returns_the_path_and_creates_folders(tmp_path):
    s = LocalStorage(tmp_path)
    loc = s.save("uploads/a.pdf", b"%PDF-1")
    assert loc == str(tmp_path / "uploads" / "a.pdf")
    assert Path(loc).read_bytes() == b"%PDF-1"
    assert s.exists(loc)
    # Saving the same key replaces the file.
    assert s.save("uploads/a.pdf", b"%PDF-2") == loc and Path(loc).read_bytes() == b"%PDF-2"


def test_open_reads_bytes_and_missing_file_raises(tmp_path):
    s = LocalStorage(tmp_path)
    loc = s.save("datasets/x.csv", b"a,b\n1,2\n")
    with s.open(loc) as f:
        assert f.read() == b"a,b\n1,2\n"
    with pytest.raises(FileNotFoundError):
        s.open(str(tmp_path / "datasets" / "missing.csv"))


def test_local_path_is_the_file_itself(tmp_path):
    s = LocalStorage(tmp_path)
    loc = s.save("uploads/b.pdf", b"%PDF-")
    with s.local_path(loc) as p:
        assert p == Path(loc) and p.read_bytes() == b"%PDF-"
    assert Path(loc).exists()  # no temporary copy, so nothing is removed on exit
    with s.local_path("/nonexistent/t.pdf") as p:  # like before: the parser reports a missing file
        assert p == Path("/nonexistent/t.pdf")


def test_delete_is_idempotent(tmp_path):
    s = LocalStorage(tmp_path)
    loc = s.save("uploads/c.pdf", b"%PDF-")
    s.delete(loc)
    assert not s.exists(loc) and not Path(loc).exists()
    s.delete(loc)  # missing file: no error


def test_locations_outside_the_root_are_read_and_deleted_as_before(tmp_path):
    """Rows may point outside the current root (STORAGE_DIR moved, eval corpus): only `save` is confined."""
    outside = tmp_path / "elsewhere.csv"
    outside.write_bytes(b"x\n1\n")
    s = LocalStorage(tmp_path / "root")
    with s.open(str(outside)) as f:
        assert f.read() == b"x\n1\n"
    s.delete(str(outside))
    assert not outside.exists()


@pytest.mark.parametrize(
    "key", ["", "/etc/passwd", "../x", "uploads/../../x", "uploads//x", "./x", "uploads/"]
)
def test_invalid_keys_are_refused(tmp_path, key):
    with pytest.raises(StorageError):
        validate_key(key)
    with pytest.raises(StorageError):
        LocalStorage(tmp_path).save(key, b"x")
    assert list(tmp_path.iterdir()) == []


def test_relative_storage_dir_keeps_relative_locations():
    # The default STORAGE_DIR is "./data": the old code stored str(Path("./data") / "uploads" / name).
    assert LocalStorage("./data").path_for("uploads/a.pdf") == Path("./data") / "uploads" / "a.pdf"


def test_layout_equals_the_pre_seam_path_formulas(tmp_path):
    """Document and dataset files land exactly where the old code put them (existing volumes, backup.py)."""
    s = LocalStorage(tmp_path)
    i = uuid.uuid4()
    assert s.path_for(upload_key(i, "pdf")) == Path(tmp_path) / "uploads" / f"{i}.pdf"
    assert s.path_for(upload_key(i, "docx")) == Path(tmp_path) / "uploads" / f"{i}.docx"
    assert s.path_for(data_key(i)) == Path(tmp_path) / "datasets" / f"{i}.csv"
    assert s.path_for(original_key(i, ".xlsx")) == Path(tmp_path) / "datasets" / f"{i}.orig.xlsx"


def test_csv_bytes_equal_what_to_csv_path_wrote(tmp_path):
    frame = pd.DataFrame(
        {
            "Hudud": ["Toshkent", "Qo‘qon", None],
            "YaIM": [100.5, float("nan"), 1e-7],
            "Yil": [2022, 2023, 2024],
        }
    )
    old = tmp_path / "old.csv"
    frame.to_csv(old, index=False)
    assert frame.to_csv(index=False).encode("utf-8") == old.read_bytes()
    assert os.linesep.encode() in old.read_bytes()


def test_get_storage_follows_settings(tmp_path, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        s = get_storage()
        assert isinstance(s, LocalStorage) and s.root == tmp_path
        assert get_settings().storage_backend == "local"
    finally:
        get_settings.cache_clear()


def test_unknown_backend_is_refused_by_configuration(monkeypatch):
    from pydantic import ValidationError

    from app.core.config import Settings

    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    with pytest.raises(ValidationError):
        Settings()


def test_list_files_lists_regular_files_under_a_prefix(tmp_path):
    s = LocalStorage(tmp_path)
    assert s.list_files("uploads") == []  # missing folder: nothing, no error
    a = s.save("uploads/a.pdf", b"%PDF-1")
    b = s.save("uploads/sub/b.pdf", b"%PDF-22")
    s.save("datasets/c.csv", b"x")
    (tmp_path / "uploads" / "link.pdf").symlink_to(tmp_path / "datasets" / "c.csv")
    found = s.list_files("uploads")
    assert [f.location for f in found] == [a, b]  # same strings `save` returned; the symlink is skipped
    assert [f.size for f in found] == [6, 7]
    assert all(f.modified.tzinfo is not None for f in found)
    with pytest.raises(StorageError):
        s.list_files("../etc")
