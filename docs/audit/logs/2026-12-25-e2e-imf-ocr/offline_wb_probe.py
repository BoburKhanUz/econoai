"""Offline check of the World Bank (and IMF) import: the API container has no outside network
(docs/audit/logs/2026-12-24-regress-911c445/offline.override.yml, proxy 127.0.0.1:9) and every connector_cache row
is expired. A cached request must be served from the stale cache (HTTP 201, real data: is_sample=False, the original
retrieved_at), and a request that was never cached must fail with a clear Uzbek error (no sample, nothing invented).

Usage: python3 offline_wb_probe.py [--base http://localhost:3000] [--compose-dir <stack folder>]
The cached requests are the warm_cache.py defaults (World Bank FP.CPI.TOTL.ZG UZB 2000–2024; IMF NGDP_RPCH+PCPIPCH UZB).
"""

import argparse
import http.cookiejar
import json
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="http://localhost:3000")
ap.add_argument("--compose-dir", default=".")
args = ap.parse_args()
op = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def call(path, method="GET", body=None):
    req = urllib.request.Request(args.base + path, data=json.dumps(body).encode() if body is not None else None,
                                 method=method, headers={"content-type": "application/json"})
    t0 = time.monotonic()
    try:
        r = op.open(req, timeout=300)
    except urllib.error.HTTPError as e:
        r = e
    raw = r.read()
    return r.status, (json.loads(raw) if raw and "json" in r.headers.get("content-type", "") else raw), time.monotonic() - t0


def cli(*a, stdin=""):
    return subprocess.run(["docker", "compose", "exec", "-T", "api", "python", "-m", "app.cli", *a],
                          input=stdin, capture_output=True, text=True, timeout=120, cwd=args.compose_dir)


fails = 0


def check(name, ok, info=""):
    global fails
    fails += not ok
    print(("PASS" if ok else "FAIL") + f"  {name}" + (f": {info}" if info else ""))


email, pw = f"offline-{secrets.token_hex(4)}@example.invalid", secrets.token_urlsafe(18)
assert cli("create-user", "--email", email, "--name", "Offline", "--password-stdin", stdin=pw + "\n").returncode == 0
try:
    st, _, _ = call("/api/auth/login", "POST", {"email": email, "password": pw})
    check("temporary user logged in", st == 200)

    wb = {"indicators": ["FP.CPI.TOTL.ZG"], "countries": ["UZB"], "year_from": 2000, "year_to": 2024}
    st, ds, sec = call("/api/datasets/worldbank", "POST", wb)
    prov = ds.get("provenance", {}) if isinstance(ds, dict) else {}
    age_h = (datetime.now(UTC) - datetime.fromisoformat(prov["retrieved_at"])).total_seconds() / 3600 if prov else None
    check("cached World Bank import while offline (stale-if-error)",
          st == 201 and prov.get("cached") is True and prov.get("is_sample") is False,
          f"HTTP {st} in {sec:.1f} s, rows={ds.get('rows') if isinstance(ds, dict) else ds}, endpoints={prov.get('endpoints')}, "
          f"cached={prov.get('cached')}, stale={prov.get('stale', '(no flag in this API version)')}, is_sample={prov.get('is_sample')}, "
          f"retrieved_at={prov.get('retrieved_at')} ({age_h:.2f} h ago)" if age_h is not None else f"HTTP {st} {ds}")
    if isinstance(ds, dict):
        for line in ds.get("report", [])[:4]:
            print(f"INFO  report: {line}")
        if ds.get("id"):
            call(f"/api/datasets/{ds['id']}", "DELETE")

    st, res, sec = call("/api/datasets/worldbank", "POST", {**wb, "indicators": ["NY.GDP.MKTP.KD.ZG"]})
    check("never-cached World Bank indicator while offline: clear error, no data",
          st == 502 and isinstance(res, dict) and "javob bermadi" in str(res.get("detail")),
          f"HTTP {st} in {sec:.1f} s, detail={json.dumps(res.get('detail') if isinstance(res, dict) else res, ensure_ascii=False)[:300]}")

    st, ds, sec = call("/api/datasets/imf", "POST", {"indicators": ["NGDP_RPCH", "PCPIPCH"], "countries": ["UZB"]})
    prov = ds.get("provenance", {}) if isinstance(ds, dict) else {}
    check("cached IMF import while offline", st == 201 and prov.get("stale") is True and prov.get("is_sample") is False,
          f"HTTP {st} in {sec:.1f} s, rows={ds.get('rows') if isinstance(ds, dict) else ds}, stale={prov.get('stale')}, "
          f"is_sample={prov.get('is_sample')}, retrieved_at={prov.get('retrieved_at')}")
    if isinstance(ds, dict) and ds.get("id"):
        call(f"/api/datasets/{ds['id']}", "DELETE")
finally:
    r = cli("delete-user", "--email", email)
    print(("PASS" if r.returncode == 0 else "WARN") + "  temporary user removed")
print(f"RESULT: {fails} FAIL")
sys.exit(1 if fails else 0)
