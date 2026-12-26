"""World Bank stale label on the running stack (PR #75). Run from the stack folder.
Phase `online`: import FP.CPI.TOTL.ZG + NY.GDP.MKTP.KD.ZG for UZB (fills the cache, must be live/cache, stale=False).
Phase `offline` (api container without outside network, worldbank cache rows expired): the same import must be
served from the last real copy with stale=True, is_sample=False and the Uzbek warning in the report; an indicator
that was never cached must fail with a clear error and no sample data."""

import http.cookiejar, json, secrets, subprocess, sys, urllib.error, urllib.request

BASE = "http://localhost:3000"
op = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
PHASE = sys.argv[1]
BODY = {"indicators": ["FP.CPI.TOTL.ZG", "NY.GDP.MKTP.KD.ZG"], "countries": ["UZB"], "year_from": 2010, "year_to": 2024}


def call(path, method="GET", body=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 method=method, headers={"content-type": "application/json"})
    try:
        r = op.open(req, timeout=600)
    except urllib.error.HTTPError as e:
        r = e
    raw = r.read()
    return r.status, (json.loads(raw) if raw and "json" in r.headers.get("content-type", "") else raw)


def cli(*a, stdin=""):
    return subprocess.run(["docker", "compose", "exec", "-T", "api", "python", "-m", "app.cli", *a],
                          input=stdin, capture_output=True, text=True, timeout=120)


email, pw = f"wbstale-{secrets.token_hex(4)}@example.invalid", secrets.token_urlsafe(18)
assert cli("create-user", "--email", email, "--name", "WB stale", "--password-stdin", stdin=pw + "\n").returncode == 0
fails = 0


def check(ok, msg):
    global fails
    fails += not ok
    print(("PASS" if ok else "FAIL") + "  " + msg)


try:
    st, _ = call("/api/auth/login", "POST", {"email": email, "password": pw})
    check(st == 200, "temporary user logged in")
    st, ds = call("/api/datasets/worldbank", "POST", BODY)
    prov = ds.get("provenance", {}) if isinstance(ds, dict) else {}
    report = ds.get("report", []) if isinstance(ds, dict) else []
    print(f"INFO  HTTP {st}; rows={ds.get('rows') if isinstance(ds, dict) else ds!r:.300}; cached={prov.get('cached')} "
          f"stale={prov.get('stale')} is_sample={prov.get('is_sample')}")
    for line in report[:4]:
        print(f"INFO  report: {line}")
    warn = any("World Bank hozir javob bermadi" in line for line in report)
    if PHASE == "online":
        check(st == 201 and prov.get("stale") is False and prov.get("is_sample") is False and not warn,
              "online import: real data, stale=False, no stale warning")
    else:
        check(st == 201 and prov.get("stale") is True and prov.get("is_sample") is False and warn,
              "offline import: last real copy, stale=True, is_sample=False, Uzbek warning in the report")
        st2, res = call("/api/datasets/worldbank", "POST", {**BODY, "indicators": ["SL.UEM.TOTL.ZS"]})
        print(f"INFO  never-cached indicator offline: HTTP {st2} {json.dumps(res, ensure_ascii=False)[:300]}")
        check(st2 >= 400 and isinstance(res, dict) and "detail" in res, "never-cached indicator offline: clear error, no data")
    if isinstance(ds, dict) and ds.get("id"):
        call(f"/api/datasets/{ds['id']}", "DELETE")
finally:
    r = cli("delete-user", "--email", email)
    check(r.returncode == 0, "temporary user removed")
print("ALL PASSED" if fails == 0 else f"{fails} FAILED")
sys.exit(1 if fails else 0)
