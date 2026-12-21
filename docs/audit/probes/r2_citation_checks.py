"""Usage: python3 docs/audit/probes/r2_citation_checks.py OUT.jsonl [n_topics] [n_deep] [first_topic]
(running stack, real model; first_topic is 1-based, to resume after an OpenAlex limit)

R-2 measurement: how the citation check (markers, uncited paragraphs and the author-year detector) behaves on
real model output. Runs the topics assistant for several research areas and deep research for several
questions, and writes one JSON line per run: the full text, the check exactly as the API returned it, and
the sources (n, family names, year), so that every flagged item can be reviewed by hand afterwards
(docs/audit/probes/r2_analyse.py). No PASS/WARN criteria are applied here.
A temporary user is created and deleted; its runs are deleted with it.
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
N_TOPICS = int(sys.argv[2]) if len(sys.argv) > 2 else 7
N_DEEP = int(sys.argv[3]) if len(sys.argv) > 3 else 3
FIRST = int(sys.argv[4]) if len(sys.argv) > 4 else 1
TOPICS = [  # (area, English search keywords) — all within module A/B scope
    ("O‘zbekiston hududlarida investitsiyalar va iqtisodiy o‘sish", "regional investment economic growth Uzbekistan"),
    ("Pul taklifi va inflyatsiya", "money supply inflation"),
    ("Remittanslar va uy xo‘jaliklari iste’moli", "remittances household consumption"),
    ("Markaziy Osiyoda to‘g‘ridan-to‘g‘ri xorijiy investitsiyalar", "foreign direct investment Central Asia"),
    ("Valyuta kursi va eksport", "exchange rate exports"),
    ("Qishloq xo‘jaligi mahsuldorligi va qishloq kambag‘alligi", "agricultural productivity rural poverty"),
    ("Inson kapitali va iqtisodiy o‘sish", "human capital economic growth"),
    ("Soliq yuki va kichik biznes", "tax burden small business"),
    ("Energiya iste’moli va iqtisodiy o‘sish", "energy consumption economic growth"),
    ("Moliyaviy inklyuziya va kambag‘allik", "financial inclusion poverty"),
]
DEEP = [
    "O‘zbekiston hududlarida investitsiyalar iqtisodiy o‘sishga qanday ta’sir qiladi?",
    "Pul-kredit siyosati inflyatsiyani pasaytirishda qanchalik samarali?",
    "Remittanslar uy xo‘jaliklari iste’moli va kambag‘allikka qanday ta’sir qiladi?",
    "Valyuta kursining erkinlashtirilishi eksportga qanday ta’sir qiladi?",
]

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(jar))
HDR = {"content-type": "application/json", "origin": BASE}


def call(path, method="GET", body=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=HDR)
    try:
        r = opener.open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        r = e
    raw = r.read()
    return r.status, (json.loads(raw) if raw and "json" in (r.headers.get("content-type") or "") else None)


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


def authors_of(work: dict) -> list[str]:
    return [a.get("family") or "" for a in work.get("authors") or []] + (
        [work["organization"]] if work.get("organization") else []
    )


compose = ["docker", "compose", "-p", "econoai", "exec", "-T", "api", "python", "-m", "app.cli"]
email, password = f"r2-{secrets.token_hex(4)}@probe.local", secrets.token_urlsafe(16)
subprocess.run(compose + ["create-user", "--email", email, "--name", "R2", "--password-stdin"],
               input=password + "\n", cwd=ROOT, check=True, capture_output=True, text=True)
try:
    assert call("/api/auth/login", "POST", {"email": email, "password": password})[0] == 200
    with OUT.open("a") as out:
        for i, (area, search) in enumerate(TOPICS[FIRST - 1 : FIRST - 1 + N_TOPICS], start=FIRST):
            t0 = time.monotonic()
            events = sse("/api/research/topics", {"area": area, "search_text": search})
            text = "".join(d.get("text", "") for e, d in events if e == "delta")
            meta = next((d for e, d in events if e == "meta"), {})
            done = next((d for e, d in events if e == "done"), None)
            err = next((d for e, d in events if e == "error"), None)
            rec = {
                "kind": "topics", "i": i, "input": area, "seconds": round(time.monotonic() - t0),
                "text": text, "check": done and done["check"], "error": err,
                "llm": done and done.get("llm"),
                "sources": [{"n": s["n"], "authors": authors_of(s["work"]), "year": s["work"].get("year")}
                            for s in meta.get("sources", [])],
            }
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()
            c = rec["check"] or {}
            p(f"topics {i} {rec['seconds']}s ok={c.get('ok')} invalid={c.get('invalid_markers')} "
              f"uncited={len(c.get('paragraphs_without_citation') or [])} "
              f"unverified={(c.get('numbers') or {}).get('unverified')} error={err and err.get('code')}")
        for i, q in enumerate(DEEP[:N_DEEP], start=1):
            t0 = time.monotonic()
            status, run = call("/api/research/deep", "POST", {"question": q})
            assert status == 201, (status, run)
            d = run
            while d.get("status") in ("queued", "running"):
                time.sleep(20)
                _, d = call(f"/api/research/deep/{run['id']}")
            res = d.get("result") or {}
            rec = {
                "kind": "deep", "i": i, "input": q, "seconds": round(time.monotonic() - t0),
                "status": d.get("status"), "error": d.get("error"), "check": res.get("check"),
                "parts": [{k: part.get(k) for k in ("key", "heading", "text", "sources", "check", "revisions")}
                          for part in res.get("parts", [])],
                "sources": [{"n": s["n"], "authors": authors_of(s.get("work") or s), "year": (s.get("work") or s).get("year")}
                            for s in res.get("sources", [])],
                "llm": res.get("llm"),
            }
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()
            c = rec["check"] or {}
            p(f"deep {i}/{N_DEEP} {rec['seconds']}s status={rec['status']} ok={c.get('ok')} "
              f"rounds={c.get('revision_rounds')} failed={c.get('failed_parts')} invalid={c.get('invalid_markers')} "
              f"revisions={[pt['revisions'] for pt in rec['parts']]}")
            call(f"/api/research/deep/{run['id']}", "DELETE")
finally:
    r = subprocess.run(compose + ["delete-user", "--email", email], cwd=ROOT, capture_output=True, text=True)
    p("cleanup:", r.stdout.strip() or r.stderr.strip())
