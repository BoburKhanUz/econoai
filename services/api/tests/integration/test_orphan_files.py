"""Orphan-file cleanup (ADR-024): files under uploads/ and datasets/ that no row points to (synthetic)."""

import os
import time
import uuid
from datetime import timedelta
from pathlib import Path

import pytest

from app.cli import main as cli_main
from app.db.models import Dataset, Document
from app.storage import LocalStorage
from app.storage.orphans import CleanupRefused, delete_orphans, find_orphans
from tests.integration.test_documents import env, login, upload  # noqa: F401 - pytest fixture

pytestmark = pytest.mark.integration
CSV = b"Hudud;Yil;YaIM\nToshkent;2022;100,5\nToshkent;2023;110,2\n"
DAY = 24 * 3600


def _age(path: Path, seconds: float) -> None:
    t = time.time() - seconds
    os.utime(path, (t, t))


def _stray(root: Path, key: str, data: bytes = b"x", age: float = 2 * DAY) -> Path:
    path = root / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    _age(path, age)
    return path


@pytest.fixture
def store(env):  # noqa: F811 - the imported fixture
    """One document and one dataset uploaded through the API (3 referenced files, made old), plus strays."""
    c = login("d1@uni.uz")
    doc_id = upload(c).json()["id"]
    r = c.post(
        "/api/datasets",
        params={"filename": "hududlar.csv"},
        content=CSV,
        headers={"content-type": "application/octet-stream"},
    )
    assert r.status_code == 201, r.text
    db, root = env["db"], env["tmp"]
    doc = db.get(Document, uuid.UUID(doc_id))
    ds = db.get(Dataset, uuid.UUID(r.json()["id"]))
    kept = [Path(doc.storage_path), Path(ds.data_path), Path(ds.original_path)]
    for p in kept:
        _age(p, 3 * DAY)  # old files with rows must stay
    db.expire_all()
    strays = {
        "old_pdf": _stray(root, f"uploads/{uuid.uuid4()}.pdf", b"%PDF-old"),
        "old_csv": _stray(root, f"datasets/{uuid.uuid4()}.csv", b"a,b\n"),
        "old_orig": _stray(root, f"datasets/{uuid.uuid4()}.orig.xlsx", b"PK"),
        "fresh": _stray(root, f"uploads/{uuid.uuid4()}.pdf", b"%PDF-new", age=60),
    }
    other = _stray(root, "hf-cache/model.bin", b"weights")  # outside the scanned prefixes
    return {"db": db, "root": root, "kept": kept, "strays": strays, "other": other}


def test_scan_finds_only_old_files_without_rows(store):
    scan = find_orphans(store["db"], LocalStorage(store["root"]), min_age=timedelta(hours=24))
    s = store["strays"]
    assert {Path(f.location) for f in scan.orphans} == {s["old_pdf"], s["old_csv"], s["old_orig"]}
    assert [Path(f.location) for f in scan.recent] == [s["fresh"]]
    assert scan.scanned == 7 and scan.referenced == 3 and scan.referenced_present == 3
    assert scan.orphan_bytes == len(b"%PDF-old") + len(b"a,b\n") + len(b"PK")
    assert not scan.looks_misconfigured


def test_dry_run_deletes_nothing(store, capsys):
    assert cli_main(["cleanup-orphan-files"]) == 0
    out = capsys.readouterr().out
    assert "dry-run" in out and "yetim: 3" in out and "tegilmaydi): 1" in out
    assert all(p.exists() for p in [*store["kept"], *store["strays"].values(), store["other"]])


def test_apply_deletes_old_orphans_and_keeps_everything_else(store, capsys):
    assert cli_main(["cleanup-orphan-files", "--apply"]) == 0
    assert "O‘chirildi: 3 ta fayl; o‘chirib bo‘lmadi: 0." in capsys.readouterr().out
    s = store["strays"]
    assert not any(p.exists() for p in (s["old_pdf"], s["old_csv"], s["old_orig"]))
    assert all(p.exists() for p in [*store["kept"], s["fresh"], store["other"]])
    # The app still reads the kept files.
    c = login("d1@uni.uz")
    assert c.get("/api/documents").status_code == 200
    # Idempotent: a second run finds nothing.
    assert cli_main(["cleanup-orphan-files", "--apply"]) == 0
    assert "O‘chirildi: 0 ta fayl" in capsys.readouterr().out


def test_min_age_zero_includes_fresh_files(store):
    assert cli_main(["cleanup-orphan-files", "--apply", "--min-age-hours", "0"]) == 0
    assert not store["strays"]["fresh"].exists()
    assert all(p.exists() for p in store["kept"])


def test_relative_and_absolute_storage_dir_name_the_same_files(store, monkeypatch):
    """Rows hold the absolute tmp path; a relative STORAGE_DIR pointing to the same folder still matches."""
    monkeypatch.chdir(store["root"].parent)
    scan = find_orphans(store["db"], LocalStorage(store["root"].name))
    assert scan.referenced_present == 3 and len(scan.orphans) == 3


def test_wrong_storage_dir_is_refused(store, tmp_path_factory, monkeypatch, capsys):
    """Rows point to files, none of them is in the configured store: a misconfiguration, not orphans."""
    elsewhere = tmp_path_factory.mktemp("elsewhere")
    lonely = _stray(elsewhere, f"uploads/{uuid.uuid4()}.pdf")
    monkeypatch.setenv("STORAGE_DIR", str(elsewhere))
    from app.core.config import get_settings

    get_settings.cache_clear()
    assert cli_main(["cleanup-orphan-files", "--apply"]) == 2
    assert "To‘xtatildi" in capsys.readouterr().err
    assert lonely.exists()
    scan = find_orphans(store["db"], LocalStorage(elsewhere))
    with pytest.raises(CleanupRefused):
        delete_orphans(store["db"], LocalStorage(elsewhere), scan)
    assert lonely.exists()


def test_row_created_after_the_scan_keeps_its_file(store):
    """delete_orphans re-reads the rows: a file that got a row since the scan is not deleted."""
    db, root = store["db"], store["root"]
    scan = find_orphans(db, LocalStorage(root))
    adopted = store["strays"]["old_pdf"]
    doc = db.query(Document).one()
    db.add(
        Document(
            user_id=doc.user_id,
            title="kech",
            filename="kech.pdf",
            mime=doc.mime,
            size_bytes=8,
            sha256=doc.sha256,
            storage_path=str(adopted),
        )
    )
    db.commit()
    deleted, failed = delete_orphans(db, LocalStorage(root), scan)
    assert (deleted, failed) == (2, []) and adopted.exists()


def test_negative_min_age_is_rejected(store):
    assert cli_main(["cleanup-orphan-files", "--min-age-hours", "-1"]) == 2


def test_empty_database_needs_allow_empty_db(env, capsys):  # noqa: F811 - the imported fixture
    """No row points to any file (all users deleted — or a wrong DATABASE_URL): --apply alone refuses."""
    root = env["tmp"]
    files = [_stray(root, f"uploads/{uuid.uuid4()}.pdf"), _stray(root, f"datasets/{uuid.uuid4()}.csv")]
    assert cli_main(["cleanup-orphan-files"]) == 0  # dry-run lists them and warns
    out = capsys.readouterr()
    assert "yetim: 2" in out.out and "--allow-empty-db" in out.err
    assert cli_main(["cleanup-orphan-files", "--apply"]) == 2
    assert all(p.exists() for p in files)
    scan = find_orphans(env["db"], LocalStorage(root))
    with pytest.raises(CleanupRefused):
        delete_orphans(env["db"], LocalStorage(root), scan)
    assert all(p.exists() for p in files)
    assert cli_main(["cleanup-orphan-files", "--apply", "--allow-empty-db"]) == 0
    assert not any(p.exists() for p in files)
