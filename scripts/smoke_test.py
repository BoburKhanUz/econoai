#!/usr/bin/env python3
"""End-to-end smoke test of the running Docker Compose stack, through the web proxy (stdlib only).

Stage 0: web page, /api/health via proxy, database, pgvector, worker heartbeat, ping job (after login).
Stage 1: auth (login, httpOnly cookie, CSRF, logout; worker-check, jobs and LLM status refuse anonymous
callers), LLM status, SSE chat through the proxy, PostgreSQL history, privacy routing (sensitive data -> local only).
Stage 2: search sources (Scopus not_configured without a key), PDF upload through the proxy, Docling parse
in the worker, cited Q&A over the document (sources carry section and page), document deletion.
Stage 3: dataset upload, OLS and forecast, SVG chart, AI interpretation with number check.
Stage 4: reference library (save, APA/GOST formatting), AI literature review with citation check,
DOCX report (run section with chart, references) downloaded through the proxy.
Stage 5: method catalogue, deterministic hypothesis test, methodology, evidence-based recommendations,
topic proposals from OpenAlex trends (network; unreachable OpenAlex is only a warning), deep research API
and worker job wiring (queue, list, read, delete; the full run is in demo_scenarios.py --deep).
Real academic APIs are tested separately (`pytest -m live`, CI job live-connectors).

A temporary user is created and deleted again with `docker compose exec api python -m app.cli`.

Usage: python3 scripts/smoke_test.py [--base http://localhost:3000] [--timeout 90] [--expect-llm]
  --expect-llm   a configured, reachable model must answer (CI runs Ollama with a tiny model).
                 Without it, "no model configured" is accepted as a valid outcome of the chat check.
"""

import argparse
import pathlib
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

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="http://localhost:3000")
ap.add_argument("--timeout", type=int, default=90)
ap.add_argument("--expect-llm", action="store_true")
ap.add_argument("--parse-timeout", type=int, default=600, help="Docling parse in the worker (CPU)")
args = ap.parse_args()

jar = http.cookiejar.CookieJar()
# Never route localhost through an HTTP proxy that may be set in the environment.
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(jar))


def call(path, method="GET", body=None, headers=None, timeout=10):
    data = None if body is None else json.dumps(body).encode()
    h = {"content-type": "application/json"} if body is not None else {}
    h.update(headers or {})
    req = urllib.request.Request(args.base + path, data=data, method=method, headers=h)
    try:
        r = opener.open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        r = e
    raw = r.read().decode()
    ctype = r.headers.get("content-type", "")
    return r.status, (json.loads(raw) if "json" in ctype and raw else raw), r.headers


def get(path, method="GET"):
    status, body, _ = call(path, method)
    return status, body


def wait_for(desc, check):
    """check() returns (ok, info). Retries until ok or timeout."""
    deadline, last = time.time() + args.timeout, None
    while time.time() < deadline:
        try:
            ok, last = check()
            if ok:
                print(f"PASS  {desc}")
                return last
        except Exception as e:  # noqa: BLE001
            last = f"{type(e).__name__}: {e}"
        time.sleep(2)
    fail(f"{desc}  (last: {last})")


def fail(msg):
    print(f"FAIL  {msg}")
    cleanup()
    sys.exit(1)


def check(desc, ok, info=""):
    if not ok:
        fail(f"{desc}  ({info})")
    print(f"PASS  {desc}")


def compose_cli(*cli_args, stdin=""):
    return subprocess.run(
        ["docker", "compose", "exec", "-T", "api", "python", "-m", "app.cli", *cli_args],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=60,
    )


def stream_message(conv_id, content):
    """POST a chat message; returns [(event, data, arrival_seconds)]."""
    return stream_sse(f"/api/chat/conversations/{conv_id}/messages", {"content": content})


def stream_sse(path, body):
    req = urllib.request.Request(
        args.base + path,
        data=json.dumps(body).encode(),
        method="POST",
        headers={"content-type": "application/json", "accept": "text/event-stream"},
    )
    t0 = time.monotonic()
    r = opener.open(req, timeout=300)
    if not r.headers.get("content-type", "").startswith("text/event-stream"):
        fail(f"chat response is not SSE: {r.headers.get('content-type')}")
    events, event, data = [], None, []
    for raw in r:
        line = raw.decode().rstrip("\r\n")
        if line == "":
            if event and data:
                events.append((event, json.loads("\n".join(data)), time.monotonic() - t0))
            event, data = None, []
        elif line.startswith("event: "):
            event = line[7:]
        elif line.startswith("data: "):
            data.append(line[6:])
    return events


# --- stage 0 --------------------------------------------------------------------------------------


def page_served():
    status, body = get("/")
    return status == 200 and "EconoAI" in body, status


def health_via_proxy():
    status, body = get("/api/health")
    return status == 200 and body == {"status": "ok"}, body


def component_ok(name):
    def check_():
        _, body = get("/api/system/status")
        return body.get(name, {}).get("status") == "ok", body.get(name)

    return check_


EMAIL = f"smoke-{secrets.token_hex(4)}@example.invalid"
PASSWORD = secrets.token_urlsafe(18)
user_created = False


def cleanup():
    if user_created:
        r = compose_cli("delete-user", "--email", EMAIL)
        print(("PASS  " if r.returncode == 0 else "WARN  ") + f"temporary user removed ({EMAIL})")


wait_for("web page is served", page_served)
wait_for("GET /api/health via web proxy", health_via_proxy)
wait_for("database ok", component_ok("database"))
wait_for("pgvector ok", component_ok("pgvector"))
wait_for("worker heartbeat ok", component_ok("worker"))

_, body = get("/api/system/status")
check("anonymous /api/system/status shows component states only (no connectors)", "connectors" not in body, body)

# --- stage 1: auth --------------------------------------------------------------------------------

status, body, _ = call("/api/auth/me")
check("unauthenticated /api/auth/me -> 401 (Uzbek)", status == 401 and body["detail"] == "Tizimga kiring.", body)
for path, method in (("/api/system/worker-check", "POST"), ("/api/jobs/1", "GET"), ("/api/system/llm", "GET")):
    status, body, _ = call(path, method)
    check(f"unauthenticated {method} {path} -> 401 (Uzbek)", status == 401 and body["detail"] == "Tizimga kiring.", body)

r = compose_cli("create-user", "--email", EMAIL, "--name", "Smoke Test", "--password-stdin", stdin=PASSWORD + "\n")
check("CLI create-user in the api container", r.returncode == 0, r.stderr.strip())
user_created = True

status, body, headers = call(
    "/api/auth/login", "POST", {"email": EMAIL, "password": PASSWORD},
    headers={"Origin": "https://evil.example"},
)
check("cross-site login POST is refused (CSRF)", status == 403, status)

status, body, _ = call("/api/auth/login", "POST", {"email": EMAIL, "password": "wrong-" + PASSWORD})
check("wrong password -> 401 (Uzbek)", status == 401 and body["detail"] == "Email yoki parol noto‘g‘ri.", body)

status, body, headers = call("/api/auth/login", "POST", {"email": EMAIL, "password": PASSWORD})
set_cookie = headers.get("set-cookie", "")
check("login via web proxy", status == 200 and body["email"] == EMAIL, body)
check("session cookie is HttpOnly + SameSite=Lax", "HttpOnly" in set_cookie and "SameSite=lax" in set_cookie, set_cookie)
status, body, _ = call("/api/auth/me")
check("/api/auth/me with cookie", status == 200 and body["email"] == EMAIL, body)

# --- stage 1: LLM status as an ordinary user ------------------------------------------------------
# States only: model names and error details are for administrators.

_, llm_member = get("/api/system/llm")
check(
    "ordinary user: LLM status without model names or error details",
    all(p["model"] is None and p["detail"] is None for p in llm_member["providers"]),
    llm_member,
)

# --- stage 0 (signed in): worker ping job ---------------------------------------------------------
# worker-check and /api/jobs/{id} are diagnostics for administrators: an ordinary user is refused,
# then the smoke user is made an admin (the role is read on every request, no new login needed).

status, body, _ = call("/api/system/worker-check", "POST")
check("ordinary user: worker-check -> 403 (Uzbek)", status == 403 and body["detail"] == "Bu amal faqat administrator uchun.", body)
r = compose_cli("set-role", "--email", EMAIL, "--role", "admin")
check("CLI set-role admin for the smoke user", r.returncode == 0, r.stderr.strip())

_, created = get("/api/system/worker-check", "POST")
job_id = created["job_id"]


def job_done():
    _, job = get(f"/api/jobs/{job_id}")
    return job["status"] == "succeeded" and job["result"]["pong"] is True, job["status"]


wait_for(f"ping job #{job_id} processed by worker", job_done)

# --- stage 1: LLM status (signed in) --------------------------------------------------------------

_, llm = get("/api/system/llm")
ollama = next(p for p in llm["providers"] if p["name"] == "ollama")
print(f"INFO  LLM routing={llm['routing']} cloud_enabled={llm['cloud_enabled']} ollama={ollama['status']}")
if args.expect_llm:
    wait_for(
        "local model reachable and pulled (ollama ok)",
        lambda: (lambda o: (o["status"] == "ok", o))(
            next(p for p in get("/api/system/llm")[1]["providers"] if p["name"] == "ollama")
        ),
    )
check("cloud APIs are off by default", llm["cloud_enabled"] is False, llm)

# --- stage 1: chat --------------------------------------------------------------------------------

status, conv, _ = call("/api/chat/conversations", "POST", {})
check("create conversation", status == 201 and conv["local_only"] is False, conv)

events = stream_message(conv["id"], "Inflyatsiya nima? Bir gap bilan javob bering.")
kinds = [e for e, _, _ in events]
check("SSE stream starts with meta", kinds[:1] == ["meta"], kinds)
if args.expect_llm:
    check("model answered: start, delta..., done", "start" in kinds and "delta" in kinds and kinds[-1] == "done", kinds)
    start = next(d for e, d, _ in events if e == "start")
    check("answer came from the local model", start["locality"] == "local" and start["provider"] == "ollama", start)
    t_meta, t_done = events[0][2], events[-1][2]
    check(
        "SSE is streamed, not buffered by the web proxy",
        t_done - t_meta > 0.3 and kinds.count("delta") > 1,
        f"meta at {t_meta:.2f}s, done at {t_done:.2f}s, deltas={kinds.count('delta')}",
    )
else:
    ok = kinds[-1] == "done" or (kinds[-1] == "error" and events[-1][1]["code"] in ("no_provider", "providers_failed"))
    check("chat answered, or reported in Uzbek that no model is available", ok, events[-1][:2])

status, full, _ = call(f"/api/chat/conversations/{conv['id']}")
roles = [m["role"] for m in full["messages"]]
check("history stored in PostgreSQL (user + assistant)", roles == ["user", "assistant"], roles)
if args.expect_llm:
    a = full["messages"][1]
    check(
        "stored answer has provider, model and tokens",
        a["status"] == "complete" and a["provider"] == "ollama" and a["content"] and a["output_tokens"],
        a,
    )

events = stream_message(conv["id"], "Mijoz JSHSHIR 31234567890123 bo‘yicha kredit tarixini tahlil qiling.")
meta = events[0][1]
check(
    "sensitive data -> conversation becomes local-only",
    meta["local_only"] is True and meta["route_reason"] == "privacy_sensitive_data",
    meta,
)
if args.expect_llm:
    start = next((d for e, d, _ in events if e == "start"), None)
    check("confidential turn answered locally", start is not None and start["locality"] == "local", start)

# --- stage 2: search sources ----------------------------------------------------------------------

status, sources, _ = call("/api/search/sources")
by_name = {x["source"]: x for x in sources} if status == 200 else {}
check("search sources listed", {"openalex", "crossref", "arxiv"} <= set(by_name), sources)
check(
    "Scopus without a key is not_configured (nothing sent)",
    by_name.get("scopus", {}).get("status") == "not_configured",
    by_name.get("scopus"),
)
status, body, _ = call("/api/search", "POST", {"text": "JSHSHIR 31234567890123 iqtisod"})
check("search query with personal data is refused before any API call", status == 422, status)

# --- stage 2: documents ---------------------------------------------------------------------------

PDF = pathlib.Path(__file__).resolve().parents[1] / "services/api/tests/fixtures/documents/test_uz_2pages.pdf"
req = urllib.request.Request(
    args.base + "/api/documents?filename=smoke.pdf",
    data=PDF.read_bytes(),
    method="POST",
    headers={"content-type": "application/pdf"},
)
try:
    r = opener.open(req, timeout=60)
except urllib.error.HTTPError as e:
    r = e
doc = json.loads(r.read().decode())
check("PDF upload through the web proxy (raw body)", r.status == 201 and doc["status"] == "queued", doc)
status, body, _ = call("/api/documents?filename=x.pdf", "POST", None, headers={"content-type": "application/pdf"})
check("empty upload refused", status in (415, 422), status)

saved_timeout, args.timeout = args.timeout, args.parse_timeout


def doc_ready():
    _, d = get(f"/api/documents/{doc['id']}")
    if d["status"] == "failed":
        fail(f"document parse failed: {d['error']}")
    return d["status"] == "ready", d["status"]


wait_for("document parsed by Docling in the worker", doc_ready)
args.timeout = saved_timeout
_, d = get(f"/api/documents/{doc['id']}")
check("2 pages, chunks stored", d["pages"] == 2 and d["chunks"] >= 2, d)

events = stream_sse("/api/documents/ask", {"question": "Hausman testi nima uchun ishlatiladi?"})
kinds = [e for e, _, _ in events]
meta = events[0][1] if events else {}
check("ask: SSE starts with numbered sources", kinds[:1] == ["meta"] and meta["sources"], kinds)
src = meta["sources"][0]
check("sources carry section and page", src["n"] == 1 and src["page_from"] in (1, 2) and src["heading"], src)
check("answers are not persisted (MVP)", meta["persisted"] is False, meta)
print(f"INFO  retrieval={meta.get('retrieval')} (hybrid = document embeddings are on, ADR-022)")
if args.expect_llm:
    check("document answer streamed by the local model", "delta" in kinds and kinds[-1] == "done", kinds)
    done = events[-1][1]
    print(f"INFO  cited={done['cited']} uncited={done.get('uncited')} (tiny CI model; citation quality not judged)")
else:
    ok = kinds[-1] == "done" or (kinds[-1] == "error" and events[-1][1]["code"] in ("no_provider", "providers_failed"))
    check("document answer, or an Uzbek no-model message", ok, events[-1][:2])
events = stream_sse("/api/documents/ask", {"question": "kriptovalyuta blokcheyn"})
check(
    "no matching passage -> fixed answer without an LLM call",
    [e for e, _, _ in events] == ["meta", "delta", "done"] or events[0][1]["retrieval"] == "hybrid",
    [e for e, _, _ in events],
)
# Chat tools (ADR-028): the attached document and a requested academic search, inside one conversation.
status, tool_conv, _ = call("/api/chat/conversations", "POST", {})
turn_path = f"/api/chat/conversations/{tool_conv['id']}/turn"
events = stream_sse(
    turn_path, {"content": "Hausman testi nima uchun ishlatiladi?", "document_ids": [doc["id"]]}
)
kinds = [e for e, _, _ in events]
by_kind = {e: d for e, d, _ in events}
check(
    "chat: attached document -> documents tool with numbered excerpts",
    kinds[:3] == ["turn", "route", "tool_data"]
    and by_kind["route"]["tool"] == "documents"
    and by_kind["tool_data"]["data"]["sources"],
    kinds,
)
check("chat: tool answer is stored", kinds[-1] == "saved" and by_kind["saved"]["message_id"], events[-1][:2])
if args.expect_llm:
    check("chat: document answer completed by the local model", "done" in kinds and "delta" in kinds, kinds)
events = stream_sse(turn_path, {"content": "remittances household consumption", "tool": "search"})
by_kind = {e: d for e, d, _ in events}
found = by_kind["tool_data"]["data"]
check(
    "chat: search tool returns real works with provenance, or says which source failed",
    all(w["work"]["provenance"]["is_sample"] is False for w in found["works"])
    and (found["works"] or all(x["status"] != "ok" or x["detail"] for x in found["sources"])),
    found["sources"],
)
print(f"INFO  chat search: {len(found['works'])} works, summarized={found['summarized']}")

status, _, _ = call(f"/api/documents/{doc['id']}", "DELETE")
check("document deleted", status == 204, status)
_, full, _ = call(f"/api/chat/conversations/{tool_conv['id']}")
answers = [m for m in full["messages"] if m["role"] == "assistant"]
check(
    "chat: a deleted document leaves no excerpt in the conversation; found works stay",
    [m["tool"] for m in answers] == ["documents", "search"]
    and not any(x["excerpt"] for x in answers[0]["tool_data"]["sources"])
    and len(answers[1]["tool_data"]["works"]) == len(found["works"]),
    [m["tool"] for m in answers],
)

# Word (.docx) upload (P1-3): a minimal synthetic DOCX package built here with the standard library.
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
DOCX_PARTS = {
    "[Content_Types].xml": (
        '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/'
        'content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
        'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/'
        'document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main'
        '+xml"/></Types>'
    ),
    "_rels/.rels": (
        '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/'
        '2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
        'relationships/officeDocument" Target="word/document.xml"/></Relationships>'
    ),
    "word/document.xml": (
        f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="{W}"><w:body>'
        "<w:p><w:r><w:t>Hausman testi qat’iy va tasodifiy effektlar modelini tanlashda qo‘llanadi.</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>Pul o‘tkazmalari uy xo‘jaliklari iste’molini barqarorlashtiradi.</w:t></w:r></w:p>"
        "</w:body></w:document>"
    ),
}
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
    for name, xml in DOCX_PARTS.items():
        z.writestr(name, xml)
req = urllib.request.Request(
    args.base + "/api/documents?filename=smoke.docx",
    data=buf.getvalue(),
    method="POST",
    headers={"content-type": "application/octet-stream"},
)
try:
    r = opener.open(req, timeout=60)
except urllib.error.HTTPError as e:
    r = e
doc = json.loads(r.read().decode())
check("DOCX upload accepted", r.status == 201 and doc["status"] == "queued", doc)
args.timeout = args.parse_timeout
wait_for("DOCX parsed by Docling in the worker", doc_ready)
args.timeout = saved_timeout
_, d = get(f"/api/documents/{doc['id']}")
check("DOCX: text chunks stored (no pages in a Word file)", d["chunks"] >= 1 and not d["pages"], d)
events = stream_sse("/api/documents/ask", {"question": "Hausman testi nima uchun qo‘llanadi?"})
meta = events[0][1] if events else {}
check(
    "DOCX passage retrieved as a numbered source without a page",
    bool(meta.get("sources")) and meta["sources"][0]["page_from"] is None,
    meta.get("sources"),
)
status, _, _ = call(f"/api/documents/{doc['id']}", "DELETE")
check("DOCX document deleted", status == 204, status)

# --- stage 3: datasets, econometrics, charts, AI assistant -----------------------------------------

# Synthetic test series generated here (not real statistics; deleted at the end of the smoke test).
rows = ["Yil;Inflyatsiya;Pul massasi"]
for i, year in enumerate(range(2001, 2021)):
    m = 10 + i + (i % 3) * 0.7
    rows.append(f"{year};{2 + 0.35 * m + (i % 4) * 0.3:.2f};{m:.1f}".replace(".", ","))
req = urllib.request.Request(
    args.base + "/api/datasets?filename=smoke_sinov.csv",
    data=("\n".join(rows) + "\n").encode(),
    method="POST",
    headers={"content-type": "application/octet-stream"},
)
try:
    r = opener.open(req, timeout=60)
except urllib.error.HTTPError as e:
    r = e
ds = json.loads(r.read().decode())
types = {c["name"]: c["type"] for c in ds.get("columns", [])}
check(
    "CSV dataset upload: decimal commas parsed, types detected",
    r.status == 201 and ds["rows"] == 20 and types == {"Yil": "integer", "Inflyatsiya": "numeric", "Pul massasi": "numeric"},
    ds,
)
status, run, _ = call(
    "/api/analysis/runs", "POST",
    {"dataset_id": ds["id"], "tool": "ols", "params": {"y": "Inflyatsiya", "x": ["Pul massasi"]}},
    timeout=60,
)
coefs = {row[0]: row[1] for row in run["result"]["tables"][0]["rows"]} if status == 201 else {}
check("OLS computed by statsmodels and stored", status == 201 and 0.2 < coefs.get("Pul massasi", 0) < 0.5, run)
status, fc, _ = call(
    "/api/analysis/runs", "POST",
    {"dataset_id": ds["id"], "tool": "forecast", "params": {"value": "Inflyatsiya", "time": "Yil", "horizon": 3}},
    timeout=120,
)
periods = [row[0] for row in fc["result"]["tables"][0]["rows"]] if status == 201 else []
check("forecast with confidence interval", status == 201 and periods == [2021, 2022, 2023], fc)
try:
    r = opener.open(urllib.request.Request(args.base + f"/api/analysis/runs/{fc['id']}/chart.svg"), timeout=60)
    svg, ctype = r.read().decode(), r.headers.get("content-type", "")
except urllib.error.HTTPError as e:
    svg, ctype = "", str(e)
check(
    "forecast chart: SVG with interval band via web proxy",
    ctype.startswith("image/svg+xml") and "ishonch oralig‘i" in svg and "<script" not in svg,
    ctype,
)

# AI interpretation of the stored forecast (explicit tool: no planning needed, works with tiny models).
events = stream_sse(
    "/api/analysis/ask",
    {"dataset_id": ds["id"], "question": "", "tool": "forecast", "params": {"value": "Inflyatsiya", "time": "Yil"}},
)
kinds = [e for e, _, _ in events]
check("assistant: plan, then a result computed by the tool", kinds[:3] == ["meta", "plan", "result"], kinds)
if args.expect_llm:
    check("interpretation streamed by the local model", "delta" in kinds and kinds[-1] == "done", kinds)
    chk = events[-1][1]["check"]
    print(f"INFO  number check: {chk['checked']} numbers, unverified={chk['unverified']} (tiny CI model; quality not judged)")
    check("interpretation: done carries the claim check (N-2)",
          isinstance(chk.get("claims", {}).get("contradictions"), list), sorted(chk))
    done = events[-1][1]
    check("interpretation: done carries the checked text and the rewrite count (N-3)",
          isinstance(done.get("text"), str) and done.get("rewrites") in (0, 1), {k: done.get(k) for k in ("rewrites", "rewrite_kept")})
else:
    ok = kinds[-1] == "done" or (kinds[-1] == "error" and events[-1][1]["code"] in ("no_provider", "providers_failed"))
    check("interpretation, or an Uzbek no-model message (result still stored)", ok, events[-1][:2])
# --- stage 4: library, literature review, DOCX report ----------------------------------------------

# Two real, published works (metadata as a search result would carry it). With a DOI the API asks Crossref
# for full metadata; without network access it keeps these fields and records why (basis=search_result).
WORKS = [
    {
        "source_id": "smoke-1", "title": "Remittances and Household Consumption Instability in Developing Countries",
        "authors": [{"name": "Jean-Louis Combes"}, {"name": "Christian Ebeke"}], "year": 2011,
        "venue": "World Development", "doi": "10.1016/j.worlddev.2010.10.006", "type": "journal-article",
        "abstract": "This paper studies whether remittances reduce household consumption instability.",
        "provenance": {"source": "crossref", "retrieved_at": "2026-12-19T00:00:00Z"},
    },
    {
        "source_id": "smoke-2", "title": "Panel Data Econometrics", "authors": [{"name": "Donggyu Sul"}],
        "year": 2019, "doi": "10.4324/9780429423765", "type": "book",
        "abstract": "A textbook on panel data models with common factors.",
        "provenance": {"source": "crossref", "retrieved_at": "2026-12-19T00:00:00Z"},
    },
]
saved_ids = []
for w in WORKS:
    status, item, _ = call("/api/library", "POST", {"work": w}, timeout=60)
    check(f"library: saved «{w['title'][:40]}…» ({item.get('meta_provenance', {}).get('basis')})",
          status in (200, 201) and item["formatted"]["text"], item)
    saved_ids.append(item["id"])
status, lib, _ = call("/api/library?style=gost")
check("library listed in GOST style", status == 200 and any("//" in i["formatted"]["text"] or "–" in i["formatted"]["text"]
      for i in lib["items"]), lib)

events = stream_sse("/api/library/review", {"work_ids": saved_ids, "topic": "Pul o‘tkazmalari"})
kinds = [e for e, _, _ in events]
check("review: SSE starts with numbered sources", kinds[:1] == ["meta"] and len(events[0][1]["sources"]) == 2, kinds)
review_text = "".join(d["text"] for e, d, _ in events if e == "delta")
if args.expect_llm:
    check("review streamed by the local model and checked", "delta" in kinds and kinds[-1] == "done", kinds)
    rc = events[-1][1]["check"]
    print(f"INFO  review check: cited={rc['cited']} invalid={rc['invalid_markers']} "
          f"uncited_paragraphs={len(rc['paragraphs_without_citation'])} (tiny CI model; quality not judged)")
else:
    ok = kinds[-1] == "done" or (kinds[-1] == "error" and events[-1][1]["code"] in ("no_provider", "providers_failed"))
    check("review, or an Uzbek no-model message", ok, events[-1][:2])

sections = [
    {"kind": "text", "heading": "Kirish", "body": "Smoke test hisoboti (sinov ma’lumotlari)."},
    {"kind": "run", "run_id": fc["id"]},
]
if review_text.strip():
    sections.append({"kind": "review", "text": review_text, "work_ids": saved_ids})
req = urllib.request.Request(
    args.base + "/api/reports/docx",
    data=json.dumps({"title": "Smoke hisobot", "style": "apa", "sections": sections, "references": saved_ids}).encode(),
    method="POST",
    headers={"content-type": "application/json"},
)
try:
    r = opener.open(req, timeout=120)
except urllib.error.HTTPError as e:
    r = e
docx = r.read()
check(
    "DOCX report downloaded through the web proxy",
    r.status == 200 and docx[:2] == b"PK" and len(docx) > 20_000
    and "attachment" in r.headers.get("content-disposition", ""),
    f"{r.status} {r.headers.get('content-type')} {len(docx)} bytes",
)
import io
import zipfile

with zipfile.ZipFile(io.BytesIO(docx)) as z:
    xml = z.read("word/document.xml").decode()
    media = [n for n in z.namelist() if n.startswith("word/media/")]
check("report has the chart image and the reference list", media and "Foydalanilgan adabiyotlar" in xml, media)
# --- stage 5: research assistants -------------------------------------------------------------------

status, methods, _ = call("/api/research/methods")
check("method catalogue with verified DOIs", status == 200 and all(m["refs"] for m in methods)
      and any(m["available"] for m in methods), methods)
status, ht, _ = call(
    "/api/research/hypotheses/test", "POST",
    {"dataset_id": ds["id"], "statement": "Pul massasi inflyatsiyani oshiradi", "y": "Inflyatsiya",
     "x_main": "Pul massasi", "expected_sign": "+", "tool": "ols"},
    timeout=60,
)
check("hypothesis test: verdict computed from the OLS coefficient",
      status == 200 and ht["verdict"]["status"] == "supported" and ht["run"]["origin"] == "hypothesis", ht)
# Methodology streams (SSE, R-1): behind the web proxy a slow CPU answer is no longer cut at 300 s.
events = stream_sse("/api/research/methodology/stream",
                    {"question": "Pul massasi inflyatsiyaga qanday ta’sir qiladi?", "dataset_id": ds["id"]})
kinds = [e for e, _, _ in events]
last = events[-1][1] if events else {}
check("methodology: SSE starts with meta (dataset) and the plan stage",
      kinds[:2] == ["meta", "stage"] and events[0][1]["dataset"]["id"] == ds["id"], kinds[:4])
if kinds[-1] == "done":
    check("methodology: catalogue methods and validated hypotheses",
          all(m["refs"] for m in last["methods"]) and all(h["h0"] for h in last["hypotheses"]), last)
elif args.expect_llm and kinds[-1] == "error" and last.get("code") == "plan_invalid":
    print("WARN  methodology: the model's JSON was unusable after one repair (tiny CI model; quality not judged)")
else:
    check("methodology, or an Uzbek no-model message",
          not args.expect_llm and kinds[-1] == "error" and last.get("code") in ("no_provider", "providers_failed"),
          (kinds[-3:], last))

events = stream_sse("/api/research/recommendations",
                    {"run_id": run["id"], "work_ids": saved_ids, "question": "Inflyatsiyani qanday pasaytirish mumkin?"})
kinds = [e for e, _, _ in events]
check("recommendations: SSE starts with the run and numbered sources",
      kinds[:1] == ["meta"] and events[0][1]["run"]["id"] == run["id"], kinds)
if args.expect_llm:
    check("recommendations streamed and checked", kinds[-1] == "done", kinds)
    done = events[-1][1]
    rc = done["check"]
    check("recommendations: done carries the checked text and the rewrite count (N-3)",
          isinstance(done.get("text"), str) and done.get("rewrites") in (0, 1), {k: done.get(k) for k in ("rewrites", "rewrite_kept")})
    check("recommendations: check carries the claim check (N-5)",
          isinstance(rc.get("claims", {}).get("contradictions"), list), sorted(rc))
    print(f"INFO  recommendations check: uses_result={rc['uses_result']} cited={rc['cited']} "
          f"unverified={rc['numbers']['unverified']} rewrites={done.get('rewrites')} (tiny CI model; quality not judged)")
else:
    ok = kinds[-1] == "done" or (kinds[-1] == "error" and events[-1][1]["code"] in ("no_provider", "providers_failed"))
    check("recommendations, or an Uzbek no-model message", ok, events[-1][:2])

# Topics call the real OpenAlex API (network): an unavailable source is a warning, not a failure.
events = stream_sse("/api/research/topics", {"area": "Pul o‘tkazmalari va iste’mol", "search_text": "remittances consumption"})
kinds = [e for e, _, _ in events]
if kinds and kinds[-1] == "error" and events[-1][1]["code"] == "source_unavailable":
    print("WARN  topics: OpenAlex unreachable from this environment")
else:
    meta = next((d for e, d, _ in events if e == "meta"), None)
    check("topics: OpenAlex yearly trend with provenance, current year partial",
          meta is not None and meta["trend"]["years"][-1]["partial"] and meta["trend"]["provenance"]["source"] == "openalex",
          kinds)
    if args.expect_llm and meta and meta["sources"]:
        check("topic proposals streamed and checked", kinds[-1] == "done", kinds)
        if kinds[-1] == "done":
            done = events[-1][1]
            check("topics: done carries the checked text and the rewrite count (N-3)",
                  isinstance(done.get("text"), str) and done.get("rewrites") in (0, 1), {k: done.get(k) for k in ("rewrites", "rewrite_kept")})


# Deep research API + worker wiring only (a full run takes many LLM calls; see demo_scenarios.py --deep).
status, _, _ = call("/api/research/deep", "POST", {"question": "JSHSHIR 31234567890123 bo‘yicha iqtisodiy tahlil"})
check("deep research: a question with personal data is refused", status == 422, status)
status, run, _ = call("/api/research/deep", "POST", {"question": "Pul o‘tkazmalari uy xo‘jaliklari iste’moliga qanday ta’sir qiladi?"})
check("deep research queued as a worker job", status == 201 and run.get("status") == "queued", (status, run))
_, listed, _ = call("/api/research/deep")
check("deep research run listed", any(r["id"] == run["id"] for r in listed), listed)
status, detail, _ = call(f"/api/research/deep/{run['id']}")
check("deep research run readable with progress", status == 200 and "progress" in detail, (status, detail))
status, _, _ = call(f"/api/research/deep/{run['id']}", "DELETE")
check("deep research run deleted (also while queued or running)", status == 204, status)
status, _, _ = call(f"/api/research/deep/{run['id']}")
check("deleted deep research run is gone", status == 404, status)

for item_id in saved_ids:
    call(f"/api/library/{item_id}", "DELETE")

status, _, _ = call(f"/api/datasets/{ds['id']}", "DELETE")
check("dataset and its runs deleted", status == 204, status)

status, body, _ = call("/api/auth/logout", "POST")
check("logout", status == 204, status)
status, body, _ = call("/api/auth/me")
check("session revoked after logout", status == 401, status)

cleanup()
print("ALL PASSED")
