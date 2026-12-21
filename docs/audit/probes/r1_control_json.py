"""Control for R-1: the old non-streaming POST /api/research/methodology through the web proxy (same slow CPU).

Usage (Ollama limited first, e.g. `docker update --cpus=1 econoai-ollama`): python3 docs/audit/probes/r1_control_json.py
A temporary user is created and deleted.
"""
import http.cookiejar, json, secrets, subprocess, time, urllib.request, urllib.error
from pathlib import Path
BASE="http://localhost:3000"; ROOT=Path(__file__).resolve().parents[3]
Q="Hududlarda aholi jon boshiga investitsiyalar yalpi hududiy mahsulotga qanday ta’sir qiladi?"
jar=http.cookiejar.CookieJar(); op=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(jar))
def req(path, body=None, raw=None, ctype="application/json", timeout=900):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    return op.open(urllib.request.Request(BASE+path, data=data, method="POST" if data else "GET", headers={"content-type": ctype, "origin": BASE}), timeout=timeout)
compose=["docker","compose","-p","econoai","exec","-T","api","python","-m","app.cli"]
email,pw=f"r1c-{secrets.token_hex(4)}@probe.local",secrets.token_urlsafe(16)
subprocess.run(compose+["create-user","--email",email,"--name","R1C","--password-stdin"],input=pw+"\n",cwd=ROOT,check=True,capture_output=True,text=True)
try:
    req("/api/auth/login",{"email":email,"password":pw})
    ds=json.load(req("/api/datasets?filename=p.xlsx",raw=(ROOT/"demo/data/hududlar_panel_2010_2025.xlsx").read_bytes(),ctype="application/octet-stream"))
    t0=time.monotonic()
    try:
        r=req("/api/research/methodology",{"question":Q,"dataset_id":ds["id"]})
        print(f"control: status={r.status} after {time.monotonic()-t0:.0f}s", flush=True)
    except urllib.error.HTTPError as e:
        print(f"control: HTTP {e.code} after {time.monotonic()-t0:.0f}s body={e.read().decode()[:300]}", flush=True)
finally:
    print(subprocess.run(compose+["delete-user","--email",email],cwd=ROOT,capture_output=True,text=True).stdout.strip(), flush=True)
