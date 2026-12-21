"""Usage: python3 docs/audit/probes/probe_features.py [repeat]  (running stack, real model)

Real-stack probe of overnight features on overnight/integration (real Ollama, real World Bank API).

Checks (no PASS/WARN criteria of the demo script are involved; this prints facts):
 1. World Bank import: not flagged confidential, coverage gaps reported, indicator metadata in provenance.
 2. OLS on the republic demo series: diagnostics + VIF tables, condition number; t-based robust inference.
 3. Forecast: holdout RMSE/MAPE and Ljung-Box present.
 4. AI interpretation (real model) of OLS and forecast, N times each: number check result.
 5. DOCX report with the OLS and forecast runs: Uzbek labels, no raw keys.
A temporary user is created and deleted; its datasets are deleted with it.
"""

import http.cookiejar
import io
import json
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile

BASE = "http://localhost:3000"
ROOT = str(__import__("pathlib").Path(__file__).resolve().parents[3])
REPEAT = int(sys.argv[1]) if len(sys.argv) > 1 else 3
jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(jar))


def call(path, method="GET", body=None, raw=None, ctype="application/json", timeout=120):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={"content-type": ctype})
    try:
        r = opener.open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        r = e
    out = r.read()
    if "json" in (r.headers.get("content-type") or ""):
        out = json.loads(out.decode() or "null")
    return r.status, out, r.headers


def sse(path, body, timeout=900):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json"})
    events, ev = [], None
    with opener.open(req, timeout=timeout) as r:
        for line in r:
            line = line.decode().rstrip("\n")
            if line.startswith("event:"):
                ev = line[6:].strip()
            elif line.startswith("data:"):
                try:
                    events.append((ev, json.loads(line[5:].strip())))
                except json.JSONDecodeError:
                    events.append((ev, line[5:].strip()))
    return events


def p(*a):
    print(time.strftime("[%H:%M:%S]", time.gmtime()), *a, flush=True)


email = f"probe-{secrets.token_hex(4)}@example.invalid"
pw = secrets.token_urlsafe(18)
compose = ["docker", "compose", "-p", "econoai", "exec", "-T", "api", "python", "-m", "app.cli"]
subprocess.run(compose + ["create-user", "--email", email, "--name", "Probe", "--password-stdin"],
               input=pw + "\n", text=True, check=True, cwd=ROOT, capture_output=True)
try:
    st, _, _ = call("/api/auth/login", "POST", {"email": email, "password": pw})
    p("login", st)

    # 1. World Bank import
    t0 = time.time()
    st, wb, _ = call("/api/datasets/worldbank", "POST", {
        "indicators": ["FP.CPI.TOTL.ZG", "NY.GDP.MKTP.KD.ZG"], "countries": ["UZB", "KAZ", "TJK"],
        "year_from": 2018, "year_to": 2025}, timeout=180)
    p(f"1. WB import status={st} in {time.time() - t0:.1f}s")
    if st == 201:
        p("   rows", wb.get("rows"), "confidential", wb.get("confidential"),
          "reason", wb.get("confidential_reason"), "privacy_flags", wb.get("privacy_flags"))
        rep = json.dumps(wb.get("report", wb.get("cleaning_report", "")), ensure_ascii=False)
        p("   report (first 600 chars):", rep[:600])
        prov = wb.get("provenance") or {}
        p("   provenance keys:", sorted(prov.keys()))
        p("   indicator_meta:", json.dumps(prov.get("indicator_meta"), ensure_ascii=False)[:400])
    else:
        p("   body:", str(wb)[:500])

    # 2-3. Republic series: OLS and forecast
    raw = open(f"{ROOT}/demo/data/respublika_2010_2025.xlsx", "rb").read()
    st, ds, _ = call("/api/datasets?filename=respublika_2010_2025.xlsx", "POST", raw=raw,
                     ctype="application/octet-stream")
    p("2. republic dataset", st, ds.get("rows"), "confidential", ds.get("confidential"))
    ols_params = {"y": "ln_YHM", "x": ["ln_Investitsiya", "Mehnat_ulushi"], "robust": "HC1"}
    st, ols, _ = call("/api/analysis/runs", "POST", {"dataset_id": ds["id"], "tool": "ols", "params": ols_params})
    if st != 201:  # robust key name may differ; fall back to the default covariance
        p("   OLS with robust failed:", st, str(ols)[:300])
        ols_params.pop("robust")
        st, ols, _ = call("/api/analysis/runs", "POST", {"dataset_id": ds["id"], "tool": "ols", "params": ols_params})
    res = ols["result"]
    p("   OLS status", st, "tables:", [t.get("name") for t in res["tables"]])
    p("   OLS summary keys:", sorted(res.get("summary", {}).keys()))
    for t in res["tables"]:
        if t.get("name") in ("diagnostics", "vif"):
            p(f"   table {t['name']}: columns={t.get('columns')} rows={t.get('rows')}")
    p("   notes:", json.dumps(res.get("notes", []), ensure_ascii=False)[:600])
    st, fc, _ = call("/api/analysis/runs", "POST", {"dataset_id": ds["id"], "tool": "forecast",
                     "params": {"value": "YHM_aholi_boshiga", "time": "Yil", "horizon": 3}}, timeout=300)
    fres = fc["result"]
    p("3. forecast status", st, "tables:", [t.get("name") for t in fres["tables"]])
    p("   forecast summary:", json.dumps(fres.get("summary", {}), ensure_ascii=False)[:600])
    for t in fres["tables"]:
        if t.get("name") not in ("forecast",):
            p(f"   table {t.get('name')}: columns={t.get('columns')} rows={t.get('rows')}")

    # 4. AI interpretation with the real model
    for tool, params in (("ols", ols_params), ("forecast", {"value": "YHM_aholi_boshiga", "time": "Yil"})):
        for i in range(1, REPEAT + 1):
            t0 = time.time()
            ev = sse("/api/analysis/ask", {"dataset_id": ds["id"], "question": "", "tool": tool, "params": params})
            kinds = [k for k, _ in ev]
            last = ev[-1]
            text = "".join(d.get("text", "") for k, d in ev if k == "delta" and isinstance(d, dict))
            if last[0] == "done":
                chk = last[1].get("check", {})
                p(f"4. {tool} #{i}: done in {time.time() - t0:.0f}s, numbers checked={chk.get('checked')} "
                  f"unverified={chk.get('unverified')}")
            else:
                p(f"4. {tool} #{i}: ended with {last[0]} {json.dumps(last[1], ensure_ascii=False)[:300]} kinds={kinds[:6]}")
            p("   text:", text.replace("\n", " ")[:1200])

    # 5. DOCX with the OLS and forecast runs
    sections = [{"kind": "text", "heading": "Kirish", "body": "Probe hisoboti (demo ma’lumotlari)."},
                {"kind": "run", "run_id": ols["id"]}, {"kind": "run", "run_id": fc["id"]}]
    st, docx, h = call("/api/reports/docx", "POST", {"title": "Probe hisobot", "style": "apa",
                       "sections": sections, "references": []}, timeout=180)
    p("5. DOCX status", st, "bytes", len(docx) if isinstance(docx, bytes) else docx)
    if st == 200:
        with zipfile.ZipFile(io.BytesIO(docx)) as z:
            xml = z.read("word/document.xml").decode()
        import re
        text = re.sub(r"<[^>]+>", " ", xml.replace("</w:p>", "\n"))
        for label in ("Model diagnostikasi", "Multikollinearlik (VIF)", "Shart soni", "RMSE", "MAPE", "Ljung"):
            p(f"   label {label!r}: {'yes' if label in text else 'NO'}")
        for raw_key in ("condition_number", "mape_pct", "diagnostics", "ljung_box", "rmse_holdout", " vif "):
            p(f"   raw key {raw_key!r}: {'PRESENT' if raw_key in text else 'absent'}")
        open("probe_report.docx", "wb").write(docx)
finally:
    r = subprocess.run(compose + ["delete-user", "--email", email], cwd=ROOT, capture_output=True, text=True)
    p("temporary user deleted" if r.returncode == 0 else f"delete-user failed: {r.stderr[:200]}")
