"""Usage: python3 docs/audit/probes/n3_citation_warn.py OUT.jsonl LABEL [n_topics] [n_recs]
(running stack on localhost:8000, real model)

N-3 measurement: how often the program's citation check flags the topics and recommendations texts
(`check.ok == false`, the demo's WARN). Runs the topics assistant `n_topics` times (default 10) over the
research areas whose OpenAlex responses are already in the stack's cache (the keyless OpenAlex budget runs out
after a few uncached requests; a cached or stale-if-error response is the same real data), then the
recommendations `n_recs` times (default 10) on the demo's hypothesis run with three saved works from the first
topics run. One JSON line per run: the full text, the final check exactly as the API returned it and, when the
API reports them, the first draft's check and the number of automatic rewrites. The criterion (`check.ok`) is
the API's own and is not changed here. A temporary user is created and deleted with everything it made.
"""

import http.cookiejar
import json
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = "http://localhost:8000"
ROOT = Path(__file__).resolve().parents[3]
OUT = Path(sys.argv[1])
LABEL = sys.argv[2]
N_TOPICS = int(sys.argv[3]) if len(sys.argv) > 3 else 10
N_RECS = int(sys.argv[4]) if len(sys.argv) > 4 else 10
PANEL = ROOT / "demo/data/hududlar_panel_2010_2025.xlsx"
# Areas of the R-2 probe whose OpenAlex responses were fetched successfully (cached in the stack's database).
TOPICS = [
    ("O‘zbekiston hududlarida investitsiyalar va iqtisodiy o‘sish", "regional investment economic growth Uzbekistan"),
    ("Pul taklifi va inflyatsiya", "money supply inflation"),
    ("Markaziy Osiyoda to‘g‘ridan-to‘g‘ri xorijiy investitsiyalar", "foreign direct investment Central Asia"),
    ("Valyuta kursi va eksport", "exchange rate exports"),
    ("Soliq yuki va kichik biznes", "tax burden small business"),
    ("Energiya iste’moli va iqtisodiy o‘sish", "energy consumption economic growth"),
    ("Moliyaviy inklyuziya va kambag‘allik", "financial inclusion poverty"),
]
HYPOTHESIS = {  # the demo's scenario 4 hypothesis (scripts/demo_scenarios.py)
    "statement": "Aholi jon boshiga investitsiyalar hududlar YHMini oshiradi",
    "y": "ln_YHM", "x_main": "ln_Investitsiya", "controls": ["Mehnat_ulushi"], "expected_sign": "+",
    "tool": "panel", "entity": "Hudud", "time": "Yil", "time_effects": True,
}
QUESTION = "Hududlarda investitsiyalar samaradorligini oshirish uchun qanday choralar ko‘rish mumkin?"

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(jar))
HDR = {"content-type": "application/json", "origin": BASE}


def call(path, method="GET", body=None, timeout=120, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    headers = {**HDR, "content-type": "application/octet-stream"} if raw is not None else HDR
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        r = opener.open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        r = e
    body_raw = r.read()
    ctype = r.headers.get("content-type") or ""
    return r.status, (json.loads(body_raw) if body_raw and "json" in ctype else None)


def sse(path, body, timeout=1800):
    req = urllib.request.Request(
        BASE + path, data=json.dumps(body).encode(), method="POST", headers={**HDR, "accept": "text/event-stream"}
    )
    events, event, data = [], None, []
    for raw in opener.open(req, timeout=timeout):
        line = raw.decode().rstrip("\r\n")
        if line == "":
            if event and data:
                events.append((event, json.loads("\n".join(data))))
            event, data = None, []
        elif line.startswith("event: "):
            event = line[7:]
        elif line.startswith("data: "):
            data.append(line[6:])
    return events


def p(*a):
    print(f"[{time.strftime('%H:%M:%S')}]", *a, flush=True)


def final_text(events):
    """The text the user ends up with: `done.text` when the API sends it (N-3), else the streamed deltas (the
    API before N-3 streamed exactly the checked text)."""
    done = next((d for e, d in events if e == "done"), None)
    if done is not None and isinstance(done.get("text"), str):
        return done["text"]
    return "".join(d.get("text", "") for e, d in events if e == "delta")


def summary(c):
    c = c or {}
    return (f"ok={c.get('ok')} uncited={len(c.get('paragraphs_without_citation') or [])} "
            f"invalid={c.get('invalid_markers')} unverified={(c.get('numbers') or {}).get('unverified')}")


def record(out, kind, i, inp, t0, events):
    done = next((d for e, d in events if e == "done"), None)
    err = next((d for e, d in events if e == "error"), None)
    rec = {
        "label": LABEL, "kind": kind, "i": i, "input": inp, "seconds": round(time.monotonic() - t0),
        "text": final_text(events), "check": done and done.get("check"),
        "first_check": done and done.get("first_check"), "rewrites": done and done.get("rewrites"),
        "rewrite_kept": done and done.get("rewrite_kept"), "rewrite_error": done and done.get("rewrite_error"),
        "stages": [d.get("stage") for e, d in events if e == "stage"],
        "error": err, "llm": done and done.get("llm"),
    }
    out.write(json.dumps(rec, ensure_ascii=False) + "\n")
    out.flush()
    first = f" first[{summary(rec['first_check'])}]" if rec["first_check"] else ""
    p(f"{LABEL} {kind} {i} {rec['seconds']}s {summary(rec['check'])} rewrites={rec['rewrites']}{first} "
      f"error={err and err.get('code')}")
    return events


compose = ["docker", "compose", "-p", "econoai", "exec", "-T", "api", "python", "-m", "app.cli"]
email, password = f"n3-{secrets.token_hex(4)}@probe.local", secrets.token_urlsafe(16)
subprocess.run(compose + ["create-user", "--email", email, "--name", "N3", "--password-stdin"],
               input=password + "\n", cwd=ROOT, check=True, capture_output=True, text=True)
try:
    assert call("/api/auth/login", "POST", {"email": email, "password": password})[0] == 200
    work_ids: list[str] = []
    with OUT.open("a") as out:
        for i in range(1, N_TOPICS + 1):
            area, search = TOPICS[(i - 1) % len(TOPICS)]
            t0 = time.monotonic()
            events = record(out, "topics", i, area, t0,
                            sse("/api/research/topics", {"area": area, "search_text": search}))
            if not work_ids:
                meta = next((d for e, d in events if e == "meta"), {})
                for s in [x for x in meta.get("sources", []) if x["work"].get("doi")][:3]:
                    status, item = call("/api/library", "POST", {"work": s["work"]})
                    assert status in (200, 201), (status, item)
                    work_ids.append(item["id"])
        if N_RECS:
            status, ds = call(f"/api/datasets?filename={PANEL.name}", "POST", raw=PANEL.read_bytes())
            assert status == 201, (status, ds)
            status, ht = call("/api/research/hypotheses/test", "POST", {"dataset_id": ds["id"], **HYPOTHESIS},
                              timeout=300)
            assert status == 200, (status, ht)
            run_id = ht["run"]["id"]
            p(f"hypothesis run #{run_id}, works {len(work_ids)}")
            for i in range(1, N_RECS + 1):
                t0 = time.monotonic()
                record(out, "recommendations", i, QUESTION, t0,
                       sse("/api/research/recommendations",
                           {"run_id": run_id, "work_ids": work_ids, "question": QUESTION}))
finally:
    r = subprocess.run(compose + ["delete-user", "--email", email], cwd=ROOT, capture_output=True, text=True)
    p("cleanup:", r.stdout.strip() or r.stderr.strip())
