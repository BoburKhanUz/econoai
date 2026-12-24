"""Offline check of the IMF import: the API container has no outside network (offline.override.yml) and every
connector_cache row is expired. The import must come from the stale cache (stale=True, is_sample=False), and an
indicator that was never cached must fail with a clear Uzbek error. Run from the stack folder."""

import http.cookiejar
import json
import secrets
import subprocess
import sys
import urllib.error
import urllib.request

BASE = "http://localhost:3000"
op = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def call(path, method="GET", body=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 method=method, headers={"content-type": "application/json"})
    try:
        r = op.open(req, timeout=300)
    except urllib.error.HTTPError as e:
        r = e
    raw = r.read()
    return r.status, (json.loads(raw) if raw and "json" in r.headers.get("content-type", "") else raw)


def cli(*a, stdin=""):
    return subprocess.run(["docker", "compose", "exec", "-T", "api", "python", "-m", "app.cli", *a],
                          input=stdin, capture_output=True, text=True, timeout=120)


email, pw = f"offline-{secrets.token_hex(4)}@example.invalid", secrets.token_urlsafe(18)
assert cli("create-user", "--email", email, "--name", "Offline", "--password-stdin", stdin=pw + "\n").returncode == 0
fails = 0
try:
    st, _ = call("/api/auth/login", "POST", {"email": email, "password": pw})
    print(("PASS" if st == 200 else "FAIL") + "  temporary user logged in")
    st, ds = call("/api/datasets/imf", "POST", {"indicators": ["NGDP_RPCH", "PCPIPCH"], "countries": ["UZB"]})
    prov = ds.get("provenance", {}) if isinstance(ds, dict) else {}
    ok = st == 201 and prov.get("stale") is True and prov.get("is_sample") is False
    fails += not ok
    print(("PASS" if ok else "FAIL") + f"  cached IMF import while offline: HTTP {st}, rows={ds.get('rows') if isinstance(ds, dict) else None}, "
          f"stale={prov.get('stale')}, is_sample={prov.get('is_sample')}")
    for k in ("warnings", "warning", "notes"):
        if prov.get(k):
            print(f"INFO  provenance {k}: {json.dumps(prov[k], ensure_ascii=False)[:400]}")
    if isinstance(ds, dict) and ds.get("id"):
        call(f"/api/datasets/{ds['id']}", "DELETE")
    st, res = call("/api/datasets/imf", "POST", {"indicators": ["LUR"], "countries": ["UZB"]})
    ok = st >= 400 and isinstance(res, dict) and "detail" in res
    fails += not ok
    print(("PASS" if ok else "FAIL") + f"  never-cached indicator LUR while offline: HTTP {st}, detail={json.dumps(res.get('detail') if isinstance(res, dict) else res, ensure_ascii=False)[:300]}")
finally:
    r = cli("delete-user", "--email", email)
    print(("PASS" if r.returncode == 0 else "WARN") + "  temporary user removed")
print(f"RESULT: {fails} FAIL")
sys.exit(1 if fails else 0)
