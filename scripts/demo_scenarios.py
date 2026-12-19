#!/usr/bin/env python3
"""Run the three MVP demo scenarios end to end against the running stack, through the web proxy (stdlib only).

  1. Tadqiqotchi: topic "O‘zbekistonda inflyatsiya va pul massasi bog‘liqligi" -> (AI query builder) ->
     academic search -> at least 10 works with DOI -> 2 PDFs uploaded, parsed -> 2 cited questions.
  2. Iqtisodchi: real regional panel (demo/data, SIAT, CC BY 4.0) -> panel regression (FE/RE/Hausman)
     -> AI interpretation in Uzbek with number check -> republic-level forecast with chart.
  3. Hisobot: DOCX in APA and GOST with the analysis tables, charts and bibliography; optionally rendered
     with LibreOffice to prove it opens (--render).

Every repetition uses a new temporary user (created and deleted with `docker compose exec api python -m
app.cli`) and deletes everything it uploaded. Datasets are the committed files in demo/; regenerate them
with scripts/make_demo_data.py. Nothing here is synthetic.

Usage: python3 scripts/demo_scenarios.py [--base http://localhost:3000] [--repeat 3] [--expect-llm]
                                         [--render] [--out DIR]
  --expect-llm   the configured local model must answer every AI step (query builder, document answers,
                 interpretation). Without it, an Uzbek "no model" message is accepted for those steps.
  --render       convert each DOCX to PDF with LibreOffice (soffice) and check the page count and text.
  --out DIR      keep the DOCX files of the last repetition in DIR.
"""

import argparse
import http.cookiejar
import io
import json
import pathlib
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
PANEL = ROOT / "demo/data/hududlar_panel_2010_2025.xlsx"
REPUBLIC = ROOT / "demo/data/respublika_2010_2025.xlsx"
PDFS = [ROOT / "demo/docs/pul_massasi_inflyatsiya.pdf", ROOT / "demo/docs/panel_regressiya.pdf"]
TOPIC = "O‘zbekistonda inflyatsiya va pul massasi bog‘liqligi"
SEARCH_TEXT = "money supply inflation"
QUESTIONS = [
    (0, "Almashinuv tenglamasi M·V = P·Y nimani ifodalaydi?"),
    (1, "Hausman testi nima uchun ishlatiladi?"),
]
NO_MODEL = ("no_provider", "providers_failed")

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="http://localhost:3000")
ap.add_argument("--repeat", type=int, default=1)
ap.add_argument("--expect-llm", action="store_true")
ap.add_argument("--render", action="store_true")
ap.add_argument("--out", default="")
ap.add_argument("--parse-timeout", type=int, default=900)
args = ap.parse_args()


class ScenarioError(Exception):
    pass


class Client:
    def __init__(self, base: str):
        self.base = base
        jar = http.cookiejar.CookieJar()
        # Never route localhost through an HTTP proxy that may be set in the environment.
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(jar)
        )

    def call(self, path, method="GET", body=None, raw=None, ctype=None, timeout=60):
        data, headers = None, {}
        if body is not None:
            data, headers = json.dumps(body).encode(), {"content-type": "application/json"}
        elif raw is not None:
            data, headers = raw, {"content-type": ctype or "application/octet-stream"}
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            r = self.opener.open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            r = e
        payload = r.read()
        kind = r.headers.get("content-type", "")
        if "json" in kind and payload:
            return r.status, json.loads(payload.decode()), r.headers
        return r.status, payload, r.headers

    def sse(self, path, body, timeout=1800):
        req = urllib.request.Request(
            self.base + path,
            data=json.dumps(body).encode(),
            method="POST",
            headers={"content-type": "application/json", "accept": "text/event-stream"},
        )
        r = self.opener.open(req, timeout=timeout)
        events, event, data = [], None, []
        for raw in r:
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


def step(desc, ok, info=""):
    if not ok:
        raise ScenarioError(f"{desc}  ({str(info)[:400]})")
    print(f"  PASS  {desc}")


def info(msg):
    print(f"  INFO  {msg}")


WARNINGS: list[str] = []


def warn(msg):
    WARNINGS.append(msg)
    print(f"  WARN  {msg}")


def compose_cli(*cli_args, stdin=""):
    return subprocess.run(
        ["docker", "compose", "exec", "-T", "api", "python", "-m", "app.cli", *cli_args],
        input=stdin, capture_output=True, text=True, timeout=120, cwd=ROOT,
    )


def llm_step(desc, events, expect_kinds=("delta",)):
    """An AI step: the model must answer with --expect-llm; otherwise an Uzbek no-model error is fine."""
    kinds = [e for e, _ in events]
    last = events[-1] if events else ("", {})
    if args.expect_llm:
        step(desc, all(k in kinds for k in expect_kinds) and last[0] == "done", kinds)
    else:
        ok = last[0] == "done" or (last[0] == "error" and last[1].get("code") in NO_MODEL)
        step(desc + " (or Uzbek no-model message)", ok, last)
    return last[1] if last[0] == "done" else None


# --- scenario 1 ------------------------------------------------------------------------------------


def scenario_research(c: Client, state: dict) -> None:
    print("Senariy 1 — Tadqiqotchi")
    for attempt in range(1, 4):
        status, qb, _ = c.call("/api/search/query-builder", "POST", {"question": TOPIC}, timeout=900)
        if status == 200 or status == 503:
            break
        info(f"query builder attempt {attempt}: {status} {qb.get('detail') if isinstance(qb, dict) else qb}")
    if status == 200:
        info(f"AI query builder ({qb['llm']['model']}): search_text={qb['search_text']!r}")
        info(f"Scopus query (text to copy, not a result): {qb['scopus_query'][:200]}")
    elif status == 502:
        # The model answered but not in the expected JSON shape: a model-quality outcome, reported, not hidden.
        warn("AI query builder: model output could not be parsed in 3 attempts; the search uses the fixed query")
    elif args.expect_llm:
        step("AI query builder answered", False, (status, qb))
    else:
        info(f"query builder unavailable ({status}); search uses the fixed English query")
    status, res, _ = c.call("/api/search", "POST", {"text": SEARCH_TEXT, "limit": 10}, timeout=120)
    step("academic search answered", status == 200, (status, res))
    sources = {s["source"]: s["status"] for s in res["sources"]}
    info(f"sources: {sources}")
    with_doi = [m["work"] for m in res["works"] if m["work"].get("doi")]
    step(f"at least 10 works with DOI ({len(with_doi)} of {len(res['works'])})", len(with_doi) >= 10, sources)
    for w in with_doi[:10]:
        print(f"        {w.get('year')}  {w['title'][:70]}  doi:{w['doi']}")
    step("Scopus is not_configured without a key (no sample results)", sources.get("scopus") in (None, "not_configured"),
         sources)

    # Three works go to the personal library for the report (scenario 3).
    state["saved"] = []
    for w in with_doi[:3]:
        status, item, _ = c.call("/api/library", "POST", {"work": w}, timeout=60)
        step(f"saved to library: {w['title'][:50]}", status in (200, 201), (status, item))
        state["saved"].append(item["id"])

    state["docs"] = []
    for pdf in PDFS:
        status, doc, _ = c.call(f"/api/documents?filename={pdf.name}", "POST", raw=pdf.read_bytes(),
                                ctype="application/pdf")
        step(f"PDF uploaded: {pdf.name}", status == 201, (status, doc))
        state["docs"].append(doc["id"])
    deadline = time.time() + args.parse_timeout
    pending = set(state["docs"])
    while pending and time.time() < deadline:
        for doc_id in list(pending):
            _, d, _ = c.call(f"/api/documents/{doc_id}")
            if d["status"] == "failed":
                raise ScenarioError(f"document parse failed: {d.get('error')}")
            if d["status"] == "ready":
                pending.discard(doc_id)
                info(f"parsed: {d['filename']} — {d['pages']} pages, {d['chunks']} chunks")
        time.sleep(3)
    step("both PDFs parsed by Docling in the worker", not pending, pending)

    for idx, question in QUESTIONS:
        events = c.sse("/api/documents/ask", {"question": question, "document_ids": state["docs"]})
        meta = events[0][1] if events and events[0][0] == "meta" else {}
        hits = [s for s in meta.get("sources", []) if s["document_id"] == state["docs"][idx]]
        step(f"«{question}» -> sources from {PDFS[idx].name}", bool(hits), meta.get("sources"))
        done = llm_step("answer streamed with [n] citations", events)
        if done is not None:
            answer = "".join(d.get("text", "") for e, d in events if e == "delta")
            info(f"cited={done.get('cited')} uncited={done.get('uncited')} answer: {' '.join(answer.split())[:220]}")
            if args.expect_llm:
                step("answer cites at least one source", bool(done.get("cited")), done)


# --- scenario 2 ------------------------------------------------------------------------------------


def upload_dataset(c: Client, path: pathlib.Path) -> dict:
    status, ds, _ = c.call(f"/api/datasets?filename={path.name}", "POST", raw=path.read_bytes())
    step(f"dataset uploaded: {path.name} ({ds.get('rows')} rows)", status == 201, (status, ds))
    return ds


def scenario_economist(c: Client, state: dict) -> None:
    print("Senariy 2 — Iqtisodchi")
    panel = upload_dataset(c, PANEL)
    state["datasets"] = [panel["id"]]
    step("panel: 224 rows, 14 regions × 16 years", panel["rows"] == 224, panel["rows"])
    params = {
        "y": "ln_YHM", "x": ["ln_Investitsiya", "Mehnat_ulushi"], "entity": "Hudud", "time": "Yil",
        "model": "compare", "time_effects": True,
    }
    events = c.sse("/api/analysis/ask", {"dataset_id": panel["id"], "question": "Investitsiyalar hududlar "
                   "YHMiga qanday bog‘liq? Natijani sharhlang.", "tool": "panel", "params": params})
    kinds = [e for e, _ in events]
    step("panel regression computed by linearmodels (plan -> result)", kinds[:3] == ["meta", "plan", "result"], kinds)
    run = events[2][1]["run"]
    summary = run["result"]["summary"]
    step("FE, RE and Hausman test reported", "hausman_p" in summary and summary["entities"] == 14, summary)
    fe = next(t for t in run["result"]["tables"] if t["name"] == "coefficients_fe")
    coef = {r[0]: r[1] for r in fe["rows"]}
    info(f"FE (time effects): ln_Investitsiya={coef['ln_Investitsiya']:.3f}, Hausman p={summary['hausman_p']:.3f}, "
         f"N={summary['n_obs']}")
    done = llm_step("AI interpretation in Uzbek streamed", events)
    if done is not None:
        text = "".join(d.get("text", "") for e, d in events if e == "delta")
        chk = done["check"]
        info(f"number check: {chk['checked']} numbers, unverified={chk['unverified']}; {' '.join(text.split())[:240]}")
    state["panel_run"] = run["id"]

    republic = upload_dataset(c, REPUBLIC)
    state["datasets"].append(republic["id"])
    status, fc, _ = c.call("/api/analysis/runs", "POST", {
        "dataset_id": republic["id"], "tool": "forecast",
        "params": {"value": "YHM_aholi_boshiga", "time": "Yil", "horizon": 3},
    }, timeout=180)
    periods = [r[0] for r in fc["result"]["tables"][0]["rows"]] if status == 201 else []
    step("forecast 2026–2028 with confidence interval", status == 201 and periods == [2026, 2027, 2028], fc)
    info(f"model: {fc['result']['summary']['model']}, better than naive: {fc['result']['summary']['better_than_naive']}")
    status, svg, headers = c.call(f"/api/analysis/runs/{fc['id']}/chart.svg")
    step("forecast chart (SVG) served", status == 200 and b"ishonch oralig" in svg, headers.get("content-type"))
    state["forecast_run"] = fc["id"]


# --- scenario 3 ------------------------------------------------------------------------------------


def check_docx(blob: bytes, style: str, state: dict) -> str:
    z = zipfile.ZipFile(io.BytesIO(blob))
    xml = z.read("word/document.xml").decode()
    media = [n for n in z.namelist() if n.startswith("word/media/")]
    text = re.sub(r"<[^>]+>", "", xml)
    step(f"{style}: valid DOCX with 2 charts", len(media) >= 2, media)
    step(f"{style}: tables present", xml.count("<w:tbl>") >= 3, xml.count("<w:tbl>"))
    step(f"{style}: bibliography with saved works, data source and software",
         "Foydalanilgan adabiyotlar" in text and "linearmodels" in text and "statsmodels" in text.lower(),
         text[-500:])
    return text


def render(blob: bytes, style: str) -> None:
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    step("LibreOffice available for --render", soffice is not None)
    with tempfile.TemporaryDirectory() as tmp:
        src = pathlib.Path(tmp) / f"report_{style}.docx"
        src.write_bytes(blob)
        subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", tmp, str(src)],
                       capture_output=True, timeout=180, check=False)
        pdf = src.with_suffix(".pdf")
        step(f"{style}: LibreOffice opened the DOCX and produced a PDF", pdf.exists())
        out = subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True, text=True, check=False).stdout
        pages = out.count("\f")
        step(f"{style}: PDF has {pages} pages and the bibliography", pages >= 3 and "Foydalanilgan adabiyotlar" in out,
             pages)


def scenario_report(c: Client, state: dict, keep: pathlib.Path | None) -> None:
    print("Senariy 3 — Hisobot")
    for style in ("apa", "gost"):
        spec = {
            "title": "Hududlarda investitsiyalar va iqtisodiy o‘sish",
            "author": "EconoAI namoyishi",
            "style": style,
            "sections": [
                {"kind": "text", "heading": "Kirish", "body": (
                    "Ushbu hisobot EconoAI platformasida tayyorlandi. Ma’lumotlar O‘zbekiston Respublikasi "
                    "Statistika agentligining SIAT portalidan olingan (CC BY 4.0). Mavzu bo‘yicha adabiyotlar "
                    "ro‘yxati shaxsiy kutubxonadan qo‘shildi.")},
                {"kind": "run", "run_id": state["panel_run"], "heading": "Panel regressiya"},
                {"kind": "run", "run_id": state["forecast_run"], "heading": "Prognoz"},
            ],
            "references": state["saved"],
        }
        status, blob, headers = c.call("/api/reports/docx", "POST", spec, timeout=180)
        disposition = headers.get("content-disposition", "")
        step(f"{style}: DOCX downloaded ({len(blob) if isinstance(blob, bytes) else 0} bytes)",
             status == 200 and isinstance(blob, bytes) and blob[:2] == b"PK", (status, blob))
        step(f"{style}: file name with date", ".docx" in disposition, disposition)
        check_docx(blob, style, state)
        if args.render:
            render(blob, style)
        if keep:
            (keep / f"hisobot_{style}.docx").write_bytes(blob)


# --- driver ----------------------------------------------------------------------------------------


def cleanup(c: Client, state: dict) -> None:
    for doc_id in state.get("docs", []):
        c.call(f"/api/documents/{doc_id}", "DELETE")
    for ds_id in state.get("datasets", []):
        c.call(f"/api/datasets/{ds_id}", "DELETE")
    for item in state.get("saved", []):
        c.call(f"/api/library/{item}", "DELETE")


def run_once(n: int, keep: pathlib.Path | None) -> float:
    email = f"demo-{secrets.token_hex(4)}@example.invalid"
    password = secrets.token_urlsafe(18)
    c, state, t0 = Client(args.base), {}, time.monotonic()
    r = compose_cli("create-user", "--email", email, "--name", "Namoyish", "--password-stdin", stdin=password + "\n")
    if r.returncode != 0:
        raise ScenarioError(f"create-user failed: {r.stderr.strip()}")
    try:
        status, me, _ = c.call("/api/auth/login", "POST", {"email": email, "password": password})
        step(f"[{n}] temporary user logged in", status == 200, me)
        scenario_research(c, state)
        scenario_economist(c, state)
        scenario_report(c, state, keep)
    finally:
        cleanup(c, state)
        r = compose_cli("delete-user", "--email", email)
        print(("  PASS  " if r.returncode == 0 else "  WARN  ") + f"[{n}] uploads and temporary user removed")
    return time.monotonic() - t0


def main() -> None:
    for f in [PANEL, REPUBLIC, *PDFS]:
        if not f.exists():
            sys.exit(f"missing demo file: {f}")
    keep = pathlib.Path(args.out) if args.out else None
    if keep:
        keep.mkdir(parents=True, exist_ok=True)
    times = []
    for n in range(1, args.repeat + 1):
        print(f"=== Takrorlash {n}/{args.repeat} ===")
        try:
            times.append(run_once(n, keep if n == args.repeat else None))
        except ScenarioError as e:
            print(f"  FAIL  {e}")
            print(f"RESULT: failed in repetition {n}; {len(times)} of {args.repeat} passed")
            sys.exit(1)
        print(f"=== {n}/{args.repeat} passed in {times[-1]:.0f} s ===")
    print(f"RESULT: all {args.repeat} repetitions passed (" + ", ".join(f"{t:.0f} s" for t in times) + ")"
          + (f"; {len(WARNINGS)} warning(s): " + " | ".join(WARNINGS) if WARNINGS else "; no warnings"))


if __name__ == "__main__":
    main()
