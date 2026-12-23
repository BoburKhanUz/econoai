#!/usr/bin/env python3
"""SIAT without internet: does the API serve the last real copy (stale-if-error) for search, the
indicator card and the import, and fail clearly for an indicator that was never cached?

Run it against a stack whose api container cannot reach the internet (see README.md in this folder:
dead HTTP(S) proxy, SIAT cache rows expired). Uses a temporary user (created and deleted through the
CLI, like scripts/warm_cache.py). Prints what the API returned; nothing is generated.

Usage: python3 offline_probe.py [--base http://localhost:3000] [--uncached 2401]
"""

import argparse
import http.cookiejar
import json
import pathlib
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[4]
CACHED = [1299, 1326]

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="http://localhost:3000")
ap.add_argument("--uncached", type=int, default=2401, help="an indicator id that is not in the cache")
args = ap.parse_args()

opener = urllib.request.build_opener(
    urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
)


def call(path, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        args.base + path, data=data, method=method, headers={"content-type": "application/json"}
    )
    t = time.monotonic()
    try:
        r = opener.open(req, timeout=180)
    except urllib.error.HTTPError as e:
        r = e
    raw = r.read()
    payload = json.loads(raw) if raw and "json" in r.headers.get("content-type", "") else raw
    return r.status, payload, time.monotonic() - t


def cli(*a, stdin=""):
    return subprocess.run(
        ["docker", "compose", "exec", "-T", "api", "python", "-m", "app.cli", *a],
        input=stdin, capture_output=True, text=True, timeout=120, cwd=ROOT,
    )


def main() -> int:
    email, password = f"offline-{secrets.token_hex(4)}@example.invalid", secrets.token_urlsafe(18)
    r = cli("create-user", "--email", email, "--name", "Oflayn", "--password-stdin", stdin=password + "\n")
    if r.returncode:
        print("FAIL create-user:", r.stderr.strip())
        return 1
    fails = 0
    try:
        s, me, _ = call("/api/auth/login", "POST", {"email": email, "password": password})
        assert s == 200, me

        s, res, dt = call("/api/datasets/siat/indicators?q=yalpi%20hududiy%20mahsulot&limit=3")
        cat = res.get("catalog", {}) if isinstance(res, dict) else {}
        ok = s == 200 and cat.get("stale") is True and res["items"] and res["items"][0]["id"] == 1299
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'} search: HTTP {s}, {dt:.1f} s, catalog stale={cat.get('stale')} "
              f"retrieved={cat.get('retrieved_at')}, first={res['items'][0]['id'] if ok else res}")

        for i in CACHED:
            s, d, dt = call(f"/api/datasets/siat/indicators/{i}")
            ok = s == 200 and d.get("stale") is True
            fails += not ok
            print(f"{'PASS' if ok else 'FAIL'} card {i}: HTTP {s}, {dt:.1f} s, stale={d.get('stale')} "
                  f"retrieved={d.get('retrieved_at')} periods={d.get('first_period')}–{d.get('last_period')}"
                  if s == 200 else f"FAIL card {i}: HTTP {s} {d}")

        s, ds, dt = call("/api/datasets/siat", "POST",
                         {"indicators": CACHED, "year_from": 2015, "year_to": 2024})
        prov = ds.get("provenance", {}) if isinstance(ds, dict) else {}
        ok = s == 201 and prov.get("stale") is True and prov.get("is_sample") is False
        fails += not ok
        if s == 201:
            print(f"{'PASS' if ok else 'FAIL'} import {CACHED}: HTTP {s}, {dt:.1f} s, "
                  f"title={ds['title']!r}, rows={ds.get('rows')}, "
                  f"columns={[c.get('name') if isinstance(c, dict) else c for c in ds.get('columns') or []]}")
            print(f"     provenance: source={prov.get('source')} cached={prov.get('cached')} "
                  f"stale={prov.get('stale')} is_sample={prov.get('is_sample')} "
                  f"retrieved_at={prov.get('retrieved_at')} license={prov.get('license')}")
            report = ds.get("report")
            lines = report.get("notes") or [] if isinstance(report, dict) else report or []
            for n in (prov.get("notes") or []) + [x for x in lines if isinstance(x, str)]:
                print(f"     report: {n}")
            call(f"/api/datasets/{ds['id']}", "DELETE")
        else:
            print(f"FAIL import {CACHED}: HTTP {s} {ds}")

        s, e, dt = call("/api/datasets/siat", "POST", {"indicators": [args.uncached]})
        ok = s >= 400 and isinstance(e, dict) and "detail" in e
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'} uncached import {args.uncached}: HTTP {s}, {dt:.1f} s, {e}")
    finally:
        r = cli("delete-user", "--email", email)
        print("temporary user removed" if r.returncode == 0 else f"WARN delete-user: {r.stderr.strip()}")
    print("RESULT:", "all passed" if not fails else f"{fails} failed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
