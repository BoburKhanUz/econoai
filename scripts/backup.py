#!/usr/bin/env python3
"""Backup and restore of the local stack (stdlib only; Linux, macOS and Windows with Docker Desktop).

A backup is a folder with three files:
  db.dump        PostgreSQL custom-format dump (pg_dump -Fc) of the whole application database
  files.tar      uploaded files from the `appdata` volume (uploads/, datasets/; the Docling model cache
                 hf-cache/ only with --with-models — it can be downloaded again, but not without internet)
  manifest.json  time, git commit, Alembic revision, row count per table, sha256 and size of each file

Commands (run from the repository root, with the stack up: docker compose up -d):
  python3 scripts/backup.py create [--out backups] [--with-models]
  python3 scripts/backup.py verify backups/econoai-YYYYMMDD-HHMMSS
  python3 scripts/backup.py restore backups/econoai-YYYYMMDD-HHMMSS --yes
  python3 scripts/backup.py drill --yes      backup -> delete all data -> restore -> compare (rehearsal)

restore REPLACES the database and the uploaded files with the backup's: everything added after the backup
is lost. It stops api, worker and web while it works and starts them again. The backup contains user data
(accounts, password hashes, uploaded documents): keep it off GitHub (backups/ is in .gitignore) and off
shared disks. Guide: docs/user-guide/backup.md.
"""

import argparse
import datetime as dt
import hashlib
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP_SERVICES = ["api", "worker", "web"]
DATA_DIRS = ["uploads", "datasets"]
MODELS_DIR = "hf-cache"
FILES = ("db.dump", "files.tar")
# Inside the postgres container the official image sets POSTGRES_USER/POSTGRES_DB, so .env is not read here.
PSQL = 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At'


class BackupError(Exception):
    pass


def compose(*args: str, stdin=None, stdout=None, text: bool = True) -> subprocess.CompletedProcess:
    cmd = ["docker", "compose", *args]
    r = subprocess.run(cmd, cwd=ROOT, stdin=stdin, stdout=stdout or subprocess.PIPE, stderr=subprocess.PIPE,
                       text=text)
    if r.returncode != 0:
        err = r.stderr if text else r.stderr.decode(errors="replace")
        raise BackupError(f"{' '.join(cmd[:6])} … failed ({r.returncode}): {err.strip()[-800:]}")
    return r


def in_postgres(script: str, **kw) -> subprocess.CompletedProcess:
    return compose("exec", "-T", "postgres", "sh", "-c", script, **kw)


def in_data(script: str, **kw) -> subprocess.CompletedProcess:
    """A one-off container of the api image with the appdata volume at /data (works with api stopped)."""
    return compose("run", "--rm", "--no-deps", "-T", "--entrypoint", "sh", "api", "-c", script, **kw)


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def table_counts() -> dict[str, int]:
    tables = in_postgres(f"{PSQL} -c \"select tablename from pg_tables where schemaname='public' order by 1\"")
    names = [t for t in tables.stdout.split() if t]
    if not names:
        return {}
    union = " union all ".join(f"select '{t}', count(*) from \\\"{t}\\\"" for t in names)
    rows = in_postgres(f'{PSQL} -F " " -c "{union}"').stdout.split("\n")
    return {name: int(n) for name, n in (r.split() for r in rows if r.strip())}


def alembic_revision() -> str | None:
    try:
        return in_postgres(f'{PSQL} -c "select version_num from alembic_version"').stdout.strip() or None
    except BackupError:
        return None


def data_files() -> dict[str, str]:
    """sha256 of every uploaded file (relative path -> digest); the model cache is not listed."""
    dirs = " ".join(DATA_DIRS)
    out = in_data(f"cd /data && mkdir -p {dirs} && find {dirs} -type f -exec sha256sum {{}} +").stdout
    files = {}
    for line in out.splitlines():
        digest, _, name = line.partition("  ")
        if name:
            files[name] = digest
    return files


def git_commit() -> str | None:
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip() or None


def create(out: pathlib.Path, with_models: bool) -> pathlib.Path:
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    target = out / f"econoai-{stamp}"
    target.mkdir(parents=True, exist_ok=False)
    print(f"→ {target}")
    with (target / "db.dump").open("wb") as f:
        in_postgres('pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc', stdout=f, text=False)
    print("  db.dump    — PostgreSQL (pg_dump -Fc)")
    dirs = " ".join([*DATA_DIRS, *([MODELS_DIR] if with_models else [])])
    with (target / "files.tar").open("wb") as f:
        in_data(f"cd /data && mkdir -p {dirs} && tar -cf - {dirs}", stdout=f, text=False)
    print(f"  files.tar  — /data: {dirs}")
    manifest = {
        "format": 1,
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "alembic_revision": alembic_revision(),
        "with_models": with_models,
        "tables": table_counts(),
        "data_files": data_files(),
        "files": {n: {"bytes": (target / n).stat().st_size, "sha256": sha256(target / n)} for n in FILES},
    }
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    rows = sum(manifest["tables"].values())
    print(f"  manifest   — {len(manifest['tables'])} tables, {rows} rows, {len(manifest['data_files'])} files, "
          f"Alembic {manifest['alembic_revision']}")
    return target


def verify(target: pathlib.Path) -> dict:
    mpath = target / "manifest.json"
    if not mpath.is_file():
        raise BackupError(f"{mpath} yo‘q — bu zaxira papkasi emas.")
    manifest = json.loads(mpath.read_text())
    for name in FILES:
        expect, path = manifest["files"][name], target / name
        if not path.is_file():
            raise BackupError(f"{name} yo‘q.")
        if path.stat().st_size != expect["bytes"] or sha256(path) != expect["sha256"]:
            raise BackupError(f"{name} buzilgan: hajm yoki sha256 manifestga mos emas.")
    print(f"✓ {target.name}: db.dump va files.tar butun (sha256 mos), yaratilgan {manifest['created_at']}")
    return manifest


def wipe() -> None:
    """Delete the application database and the uploaded files (api/worker/web must be stopped)."""
    in_postgres(
        'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres '
        '-c "DROP DATABASE IF EXISTS \\"$POSTGRES_DB\\" WITH (FORCE)" '
        '-c "CREATE DATABASE \\"$POSTGRES_DB\\" OWNER \\"$POSTGRES_USER\\""'
    )
    in_data(f"cd /data && rm -rf {' '.join(DATA_DIRS)}")


def restore(target: pathlib.Path, start: bool = True) -> dict:
    manifest = verify(target)
    print(f"  stopping {', '.join(APP_SERVICES)} …")
    compose("stop", *APP_SERVICES)
    wipe()
    with (target / "db.dump").open("rb") as f:
        in_postgres('pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --exit-on-error', stdin=f,
                    text=False)
    print(f"  database restored (Alembic {manifest['alembic_revision']})")
    with (target / "files.tar").open("rb") as f:
        in_data("cd /data && tar -xf -", stdin=f, text=False)
    print("  files restored")
    if start:
        start_app()
    return manifest


def start_app() -> None:
    print(f"  starting {', '.join(APP_SERVICES)} …")
    compose("up", "-d", "--wait", *APP_SERVICES)


def compare(manifest: dict) -> list[str]:
    problems = []
    now_tables, now_files = table_counts(), data_files()
    for t in sorted(set(manifest["tables"]) | set(now_tables)):
        before, after = manifest["tables"].get(t), now_tables.get(t)
        status = "ok" if before == after else "FARQ"
        print(f"    {status:4}  {t:22} {before!s:>6} → {after!s:>6}")
        if before != after:
            problems.append(f"table {t}: {before} → {after}")
    same = sum(1 for k, v in manifest["data_files"].items() if now_files.get(k) == v)
    print(f"    files: {same}/{len(manifest['data_files'])} sha256 mos, hozir {len(now_files)} ta")
    if now_files != manifest["data_files"]:
        problems.append("uploaded files differ")
    return problems


def drill(out: pathlib.Path) -> int:
    """Rehearsal on this machine: backup, delete everything, restore, compare with the manifest."""
    print("1/4 api, worker va web to‘xtatiladi (manifest va zaxira bir holatda bo‘lishi uchun)")
    compose("stop", *APP_SERVICES)
    try:
        print("2/4 zaxira")
        target = create(out, with_models=False)
        print("3/4 barcha ma’lumot o‘chiriladi")
        wipe()
        left = table_counts()
        print(f"    o‘chirishdan keyin: {len(left)} jadval, {len(data_files())} fayl")
        if left:
            raise BackupError("o‘chirish ishlamadi")
        print("4/4 tiklash va solishtirish")
        manifest = restore(target, start=False)
        problems = compare(manifest)
    finally:
        start_app()
    print("DRILL PASSED" if not problems else f"DRILL FAILED: {'; '.join(problems)}")
    return 1 if problems else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create", help="zaxira nusxa yaratish")
    c.add_argument("--out", type=pathlib.Path, default=ROOT / "backups")
    c.add_argument("--with-models", action="store_true", help="Docling model keshini ham qo‘shish (katta)")
    v = sub.add_parser("verify", help="zaxira butunligini tekshirish (sha256)")
    v.add_argument("path", type=pathlib.Path)
    r = sub.add_parser("restore", help="zaxiradan tiklash (joriy ma’lumot almashtiriladi)")
    r.add_argument("path", type=pathlib.Path)
    r.add_argument("--yes", action="store_true")
    d = sub.add_parser("drill", help="zaxira → o‘chirish → tiklash → solishtirish (mashq)")
    d.add_argument("--out", type=pathlib.Path, default=ROOT / "backups")
    d.add_argument("--yes", action="store_true")
    a = ap.parse_args()
    try:
        if a.cmd == "create":
            create(a.out, a.with_models)
        elif a.cmd == "verify":
            verify(a.path)
        elif a.cmd in ("restore", "drill") and not a.yes:
            print("Bu buyruq joriy ma’lumotlar bazasi va yuklangan fayllarni almashtiradi. Davom etish uchun --yes.")
            return 2
        elif a.cmd == "restore":
            restore(a.path)
            print("✓ tiklandi")
        else:
            return drill(a.out)
    except BackupError as e:
        print(f"XATO: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
