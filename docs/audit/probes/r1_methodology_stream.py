"""Usage: python3 docs/audit/probes/r1_methodology_stream.py [repeat] [label]  (running stack, real model)

R-1 check: methodology through the web proxy (http://localhost:3000, as the browser calls it) as SSE, on the
demo's regional panel and question. For every run prints when the response headers arrived, when the first
model token came, how many keep-alive pings there were, the stages, the total time and the result
(methods, hypotheses, attempts, unverified numbers) or the Uzbek error.

A run longer than 300 s is the case the stream exists for: the old non-streaming call was cut there by the
proxy's header timeout. A temporary user is created and deleted; its dataset is deleted with it.
"""

import http.cookiejar
import json
import secrets
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BASE = "http://localhost:3000"
ROOT = Path(__file__).resolve().parents[3]
REPEAT = int(sys.argv[1]) if len(sys.argv) > 1 else 3
LABEL = sys.argv[2] if len(sys.argv) > 2 else "normal"
QUESTION = "Hududlarda aholi jon boshiga investitsiyalar yalpi hududiy mahsulotga qanday ta’sir qiladi?"  # demo

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(jar))


def req(path, body=None, raw=None, ctype="application/json", accept="application/json", timeout=900):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    r = urllib.request.Request(
        BASE + path,
        data=data,
        method="POST" if data else "GET",
        headers={"content-type": ctype, "accept": accept, "origin": BASE},
    )
    return opener.open(r, timeout=timeout)


def p(*a):
    print(f"[{time.strftime('%H:%M:%S')}]", *a, flush=True)


compose = ["docker", "compose", "-p", "econoai", "exec", "-T", "api", "python", "-m", "app.cli"]
email, password = f"r1-{secrets.token_hex(4)}@probe.local", secrets.token_urlsafe(16)
subprocess.run(
    compose + ["create-user", "--email", email, "--name", "R1", "--password-stdin"],
    input=password + "\n", cwd=ROOT, check=True, capture_output=True, text=True,
)
try:
    req("/api/auth/login", {"email": email, "password": password})
    raw = (ROOT / "demo/data/hududlar_panel_2010_2025.xlsx").read_bytes()
    ds = json.load(
        req("/api/datasets?filename=hududlar_panel_2010_2025.xlsx", raw=raw, ctype="application/octet-stream")
    )
    p(f"label={LABEL} dataset {ds['rows']} rows, via {BASE} (web proxy)")
    for i in range(1, REPEAT + 1):
        t0 = time.monotonic()
        r = req(
            "/api/research/methodology/stream",
            {"question": QUESTION, "dataset_id": ds["id"]},
            accept="text/event-stream",
            timeout=120,  # socket read timeout: pings every 15 s must keep it alive
        )
        t_headers = time.monotonic() - t0
        events, event, data, pings, first_delta, chars = [], None, [], 0, None, 0
        for line in r:
            line = line.decode().rstrip("\r\n")
            if line.startswith(":"):
                pings += 1
            elif line == "":
                if event and data:
                    d = json.loads("\n".join(data))
                    events.append((event, d, round(time.monotonic() - t0)))
                    if event == "delta":
                        chars += len(d["text"])
                        first_delta = first_delta or round(time.monotonic() - t0)
                event, data = None, []
            elif line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: "):
                data.append(line[6:])
        total = round(time.monotonic() - t0)
        stages = [(d["stage"], d["attempt"], s) for e, d, s in events if e == "stage"]
        done = next((d for e, d, _ in events if e == "done"), None)
        err = next((d for e, d, _ in events if e == "error"), None)
        p(
            f"run #{i} [{LABEL}]: status={r.status} content-type={r.headers.get('content-type')} "
            f"headers={t_headers:.1f}s first_token={first_delta}s total={total}s pings={pings} "
            f"chars={chars} stages={stages}"
        )
        if done:
            p(
                f"   done: attempts={done['llm']['attempts']} model={done['llm']['model']} "
                f"latency_ms={done['latency_ms']} methods={[m['id'] for m in done['methods']]} "
                f"hypotheses={len(done['hypotheses'])} testable={sum(h['testable'] for h in done['hypotheses'])} "
                f"unverified={done['check']['unverified']} dropped={done['dropped'][:3]}"
            )
            for h in done["hypotheses"]:
                p(f"   H{h['n']}: {h['statement'][:90]} — {h['y']} ~ {h['x_main']} ({h['expected_sign']})")
        else:
            p(f"   error: {err}")
finally:
    out = subprocess.run(compose + ["delete-user", "--email", email], cwd=ROOT, capture_output=True, text=True)
    p("cleanup:", out.stdout.strip() or out.stderr.strip())
