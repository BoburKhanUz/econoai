#!/usr/bin/env python3
"""End-to-end check of scripts/backup.py on the running stack (stdlib only; used in CI and on the laptop).

1. A temporary user uploads a dataset (demo XLSX) and a PDF (parsed by Docling in the worker), and computes
   an analysis run.
2. `backup.py drill --yes`: backup -> delete the whole database and uploaded files -> restore -> compare row
   counts and file sha256 with the manifest.
3. Through the web proxy, as after a real disaster: the same user logs in again with the same password; the
   dataset preview (read from the restored file), the stored run, the parsed document and a new computation
   on the restored dataset are all there.
The temporary user is removed at the end (its rows also go away from the restored database).

Usage: python3 scripts/backup_check.py [--base http://localhost:3000] [--parse-timeout 900] [--out DIR]
DELETES AND RESTORES ALL DATA of the local stack: run it on a demo or CI stack, after a backup of your own.
"""

import argparse
import http.cookiejar
import json
import pathlib
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATASET = ROOT / "demo/data/respublika_2010_2025.xlsx"
PDF = ROOT / "services/api/tests/fixtures/documents/test_uz_2pages.pdf"
OLS = {"y": "ln_YHM", "x": ["Investitsiya_aholi_boshiga"]}


class Client:
    def __init__(self, base: str):
        self.base = base
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )

    def call(self, path: str, method: str = "GET", body=None, raw: bytes | None = None, timeout: int = 180):
        data, headers = None, {}
        if body is not None:
            data, headers = json.dumps(body).encode(), {"content-type": "application/json"}
        elif raw is not None:
            data, headers = raw, {"content-type": "application/octet-stream"}
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            r = self.opener.open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            r = e
        text = r.read().decode()
        return r.status, json.loads(text) if text else None


def cli(*args: str, stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", "compose", "exec", "-T", "api", "python", "-m", "app.cli", *args],
                          cwd=ROOT, input=stdin, capture_output=True, text=True)


failures: list[str] = []


def check(name: str, ok: bool, detail=None) -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f" — {str(detail)[:300]}"), flush=True)
    if not ok:
        failures.append(name)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:3000")
    ap.add_argument("--parse-timeout", type=int, default=900)
    ap.add_argument("--out", type=pathlib.Path, default=None, help="backup folder (default: temporary)")
    a = ap.parse_args()
    out = a.out or pathlib.Path(tempfile.mkdtemp(prefix="econoai-backup-check-"))
    email, pw = f"backup-check-{secrets.token_hex(4)}@example.invalid", secrets.token_urlsafe(18)
    r = cli("create-user", "--email", email, "--name", "Backup check", "--password-stdin", stdin=pw + "\n")
    if r.returncode != 0:
        print(f"create-user failed: {r.stderr}", file=sys.stderr)
        return 1
    try:
        print("Before the backup:")
        c = Client(a.base)
        check("login", c.call("/api/auth/login", "POST", {"email": email, "password": pw})[0] == 200)
        s, ds = c.call(f"/api/datasets?filename={DATASET.name}", "POST", raw=DATASET.read_bytes())
        check("dataset uploaded", s == 201, ds)
        s, run = c.call("/api/analysis/runs", "POST", {"dataset_id": ds["id"], "tool": "ols", "params": OLS})
        check("OLS run computed", s == 201, run)
        s, doc = c.call(f"/api/documents?filename={PDF.name}", "POST", raw=PDF.read_bytes())
        check("PDF uploaded", s == 201, doc)
        deadline = time.monotonic() + a.parse_timeout
        while time.monotonic() < deadline:
            _, doc = c.call(f"/api/documents/{doc['id']}")
            if doc["status"] in ("ready", "failed"):
                break
            time.sleep(3)
        check("PDF parsed by Docling", doc["status"] == "ready", doc)

        print("Drill (backup -> delete everything -> restore -> compare):", flush=True)
        r = subprocess.run([sys.executable, str(ROOT / "scripts/backup.py"), "drill", "--yes", "--out", str(out)],
                           cwd=ROOT, text=True)
        check("backup.py drill", r.returncode == 0, f"exit {r.returncode}")

        print("After the restore (new session, as after a real loss):")
        c = Client(a.base)
        check("same user logs in with the same password",
              c.call("/api/auth/login", "POST", {"email": email, "password": pw})[0] == 200)
        s, ds2 = c.call(f"/api/datasets/{ds['id']}")
        check("dataset and its preview (restored file)", s == 200 and ds2["rows"] == ds["rows"] and ds2["preview"],
              ds2)
        s, run2 = c.call(f"/api/analysis/runs/{run['id']}")
        check("stored run with the same result", s == 200 and run2["result"] == run["result"], s)
        s, doc2 = c.call(f"/api/documents/{doc['id']}")
        check("parsed document", s == 200 and doc2["status"] == "ready" and doc2 == doc, doc2)
        s, run3 = c.call("/api/analysis/runs", "POST", {"dataset_id": ds["id"], "tool": "ols", "params": OLS})
        check("new computation on the restored dataset gives the same numbers",
              s == 201 and run3["result"] == run["result"], run3)
    finally:
        cli("delete-user", "--email", email)
        print(f"temporary user removed; backup kept in {out}")
    print("BACKUP CHECK PASSED" if not failures else f"BACKUP CHECK FAILED: {', '.join(failures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
