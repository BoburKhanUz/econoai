"""Usage: python3 docs/audit/probes/n1_recommendations.py [repeat]  (running stack, real model)

N-1 check of the recommendations prompt: the demo's hypothesis run on the regional panel (Hausman p ≈ 3.5e-24,
where the LaTeX WARN came from), then evidence-based recommendations N times from that run only ([R], no saved
works, so no OpenAlex call is needed). Prints the number check and whether the text contains LaTeX.
A temporary user is created and deleted; its datasets and runs are deleted with it.
"""

import http.cookiejar
import json
import re
import secrets
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BASE = "http://localhost:8000"
ROOT = Path(__file__).resolve().parents[3]
REPEAT = int(sys.argv[1]) if len(sys.argv) > 1 else 3
HYPOTHESIS = {
    "statement": "Aholi jon boshiga investitsiyalar hududlar YHMini oshiradi",
    "y": "ln_YHM", "x_main": "ln_Investitsiya", "controls": ["Mehnat_ulushi"], "expected_sign": "+",
    "tool": "panel", "entity": "Hudud", "time": "Yil", "time_effects": True,
}  # same as scripts/demo_scenarios.py
QUESTION = "Hududlarda investitsiyalar samaradorligini oshirish uchun qanday choralar ko‘rish mumkin?"
LATEX = re.compile(r"\$|\\(?:mathrm|text|times|cdot|ln|frac)\b")

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(jar))


def req(path, body=None, raw=None, ctype="application/json", accept="application/json", timeout=900):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    r = urllib.request.Request(BASE + path, data=data, method="POST" if data else "GET",
                               headers={"content-type": ctype, "accept": accept, "origin": BASE})
    return opener.open(r, timeout=timeout)


def p(*a):
    print(f"[{time.strftime('%H:%M:%S')}]", *a, flush=True)


compose = ["docker", "compose", "-p", "econoai", "exec", "-T", "api", "python", "-m", "app.cli"]
email, password = f"n1-{secrets.token_hex(4)}@probe.local", secrets.token_urlsafe(16)
subprocess.run(compose + ["create-user", "--email", email, "--name", "N1", "--password-stdin"],
               input=password + "\n", cwd=ROOT, check=True, capture_output=True, text=True)
try:
    req("/api/auth/login", {"email": email, "password": password})
    raw = (ROOT / "demo/data/hududlar_panel_2010_2025.xlsx").read_bytes()
    ds = json.load(req("/api/datasets?filename=hududlar_panel_2010_2025.xlsx", raw=raw,
                       ctype="application/octet-stream"))
    ht = json.load(req("/api/research/hypotheses/test", {"dataset_id": ds["id"], **HYPOTHESIS}, timeout=180))
    run_id = ht["run"]["id"]
    p("dataset", ds["rows"], "rows; hypothesis run", run_id, "verdict", ht["verdict"]["label"],
      "hausman_p", ht["run"]["result"]["summary"].get("hausman_p"))
    for i in range(1, REPEAT + 1):
        t0 = time.monotonic()
        events, event, data = [], None, []
        for line in req("/api/research/recommendations", {"run_id": run_id, "work_ids": [], "question": QUESTION},
                        accept="text/event-stream"):
            line = line.decode().rstrip("\r\n")
            if line == "":
                if event and data:
                    events.append((event, json.loads("\n".join(data))))
                event, data = None, []
            elif line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: "):
                data.append(line[6:])
        text = "".join(d.get("text", "") for e, d in events if e == "delta")
        done = next((d for e, d in events if e == "done"), None)
        err = next((d for e, d in events if e == "error"), None)
        chk = (done or {}).get("check") or {}
        latex = sorted(set(LATEX.findall(text)))
        p(f"recommendations #{i}: {round(time.monotonic() - t0)}s ok={chk.get('ok')} "
          f"numbers={chk.get('numbers')} uncited={len(chk.get('paragraphs_without_citation') or [])} "
          f"latex={latex} error={err}")
        p("   text:", " ".join(text.split()))
finally:
    r = subprocess.run(compose + ["delete-user", "--email", email], cwd=ROOT, capture_output=True, text=True)
    p("cleanup:", r.stdout.strip() or r.stderr.strip())
