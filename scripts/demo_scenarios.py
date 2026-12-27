#!/usr/bin/env python3
"""Run the MVP demo scenarios end to end against the running stack, through the web proxy (stdlib only).

  1. Tadqiqotchi: topic "O‘zbekistonda inflyatsiya va pul massasi bog‘liqligi" -> (AI query builder) ->
     academic search -> at least 10 works with DOI -> 2 PDFs uploaded, parsed -> 2 cited questions.
  2. Iqtisodchi: real regional panel (demo/data, SIAT, CC BY 4.0) -> panel regression (FE/RE/Hausman)
     -> AI interpretation in Uzbek with number check -> republic-level forecast with chart.
  3. Hisobot: DOCX in APA and GOST with the analysis tables, charts and bibliography; optionally rendered
     with LibreOffice to prove it opens (--render).
  4. Tadqiqot yordamchisi (stage 5): topic proposals from OpenAlex trends (an unreachable OpenAlex is only a
     warning) -> methodology on the regional panel -> deterministic hypothesis test (panel, FE/RE by Hausman)
     -> evidence-based recommendations from that run [R] and the saved works [n]; with --deep also a deep
     research run (LangGraph, worker job) polled until it finishes, and a DOCX with its `research` section.
  5. Xo‘jalik (foyda va rentabellik): a SAMPLE farm (demo/data/namuna_xojalik_2021_2024.xlsx, made up and
     labelled «namuna») -> with --expect-llm the AI plans the profitability tool from the question alone
     (without a model the tool and columns are given) -> profit, loss-making crop, cost structure, AI
     interpretation with number and claim checks -> break-even with rent as the fixed cost, chart ->
     recommendations from that run [R].
  6. AI suhbat (ADR-028, 029, 031): one conversation without any file -> the program loads official
     indicators (live World Bank / SIAT, or the cache) and computes -> the follow-up question is computed on
     the same table -> scientific search, where the program reads the open full text of up to 3 works
     (ADR-032; none read is a warning: the publishers' sites decide) -> the whole conversation as a Word report.
     Needs a model that can plan (--expect-llm); without it only the search and the report are required.

Every repetition uses a new temporary user (created and deleted with `docker compose exec api python -m
app.cli`) and deletes everything it uploaded. Datasets are the committed files in demo/: the SIAT files
(scripts/make_demo_data.py) are real official statistics; the farm of scenario 5 is the one exception, a
made-up sample (scripts/make_demo_farm.py), because no openly licensed farm accounts exist.

Usage: python3 scripts/demo_scenarios.py [--base http://localhost:3000] [--repeat 3] [--expect-llm]
                                         [--render] [--out DIR] [--deep] [--deep-timeout 3600]
  --expect-llm   the configured local model must answer every AI step (query builder, document answers,
                 interpretation, topics, methodology, recommendations, deep research). Without it, an Uzbek
                 "no model" message is accepted for those steps. The quality of AI text (citations, numbers)
                 is reported by the program's check; a failed check is a warning, never hidden.
  --render       convert each DOCX to PDF with LibreOffice (soffice) and check the page count and text.
  --out DIR      keep the DOCX files of the last repetition in DIR.
  --deep         also run deep research in scenario 4 (several LLM calls; takes long on a CPU-only model).
  --deep-timeout seconds to wait for the deep research run (default 3600).
  --only 5       run only the listed scenarios (comma-separated); scenario 3 needs 1 and 2 and runs them too.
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
FARM = ROOT / "demo/data/namuna_xojalik_2021_2024.xlsx"
FARM_QUESTION = (
    "Xo‘jaligimning foydasi va rentabelligi qanday? Qaysi ekin zarar ko‘ryapti? Xo‘jalikni rivojlantirish uchun "
    "nimalarga e’tibor berish kerak?"
)
FARM_COSTS = ["urug", "ogit", "yoqilgi", "ish_haqi", "ijara"]
# Totals of the sample farm, computed from the workbook (sums of its columns; see scripts/make_demo_farm.py):
FARM_REVENUE, FARM_COSTS_TOTAL = 9401050, 7314000
FARM_RECOMMENDATION_QUESTION = "Xo‘jalik foydasini oshirish va zararni kamaytirish uchun nima qilish kerak?"
CHAT_DATA_QUESTION = "O‘zbekistonda investitsiya YaIMga qanday ta’sir qiladi?"
CHAT_FOLLOW_UP = "Endi YaIMni keyingi 3 yilga prognoz qil"
CHAT_SEARCH = "Investitsiya va iqtisodiy o‘sish bog‘liqligi bo‘yicha ilmiy maqolalarni top"
PDFS = [ROOT / "demo/docs/pul_massasi_inflyatsiya.pdf", ROOT / "demo/docs/panel_regressiya.pdf"]
TOPIC = "O‘zbekistonda inflyatsiya va pul massasi bog‘liqligi"
SEARCH_TEXT = "money supply inflation"
ASSISTANT_AREA = "O‘zbekiston hududlarida investitsiyalar va iqtisodiy o‘sish"
ASSISTANT_SEARCH = "regional investment economic growth Uzbekistan"
ASSISTANT_QUESTION = "Hududlarda aholi jon boshiga investitsiyalar yalpi hududiy mahsulotga qanday ta’sir qiladi?"
HYPOTHESIS = {
    "statement": "Aholi jon boshiga investitsiyalar hududlar YHMini oshiradi",
    "y": "ln_YHM", "x_main": "ln_Investitsiya", "controls": ["Mehnat_ulushi"], "expected_sign": "+",
    "tool": "panel", "entity": "Hudud", "time": "Yil", "time_effects": True,  # same model as scenario 2
}
RECOMMENDATION_QUESTION = "Hududlarda investitsiyalar samaradorligini oshirish uchun qanday choralar ko‘rish mumkin?"
DEEP_QUESTION = "O‘zbekiston hududlarida investitsiyalar iqtisodiy o‘sishga qanday ta’sir qiladi?"
VERDICTS = ("supported", "opposite", "not_significant")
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
ap.add_argument("--deep", action="store_true")
ap.add_argument("--deep-timeout", type=int, default=3600)
ap.add_argument("--only", default="", help="comma-separated scenario numbers to run, e.g. 5 (default: all)")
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
        try:
            r = self.opener.open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            # A refusal before the stream starts (JSON detail) becomes an error event, so steps report it.
            body = e.read().decode(errors="replace")
            try:
                detail = json.loads(body).get("detail", body)
            except (ValueError, AttributeError):
                detail = body
            return [("error", {"code": f"http_{e.code}", "message": detail})]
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


def sse_diag(events) -> str:
    """Failure details for an SSE step: the `error` event's payload (Uzbek message, code) first, so the
    400-character cut in step() never hides it, then the event names. Diagnostics only, not a criterion."""
    kinds = [e for e, _ in events]
    errors = [d for e, d in events if e == "error"]
    return (f"error={json.dumps(errors[-1], ensure_ascii=False)} " if errors else "") + f"events={kinds}"


def llm_step(desc, events, expect_kinds=("delta",)):
    """An AI step: the model must answer with --expect-llm; otherwise an Uzbek no-model error is fine."""
    kinds = [e for e, _ in events]
    last = events[-1] if events else ("", {})
    if args.expect_llm:
        step(desc, all(k in kinds for k in expect_kinds) and last[0] == "done", sse_diag(events))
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
    state["panel_dataset"] = panel["id"]
    step("panel: 224 rows, 14 regions × 16 years", panel["rows"] == 224, panel["rows"])
    params = {
        "y": "ln_YHM", "x": ["ln_Investitsiya", "Mehnat_ulushi"], "entity": "Hudud", "time": "Yil",
        "model": "compare", "time_effects": True,
    }
    events = c.sse("/api/analysis/ask", {"dataset_id": panel["id"], "question": "Investitsiyalar hududlar "
                   "YHMiga qanday bog‘liq? Natijani sharhlang.", "tool": "panel", "params": params})
    kinds = [e for e, _ in events]
    step("panel regression computed by linearmodels (plan -> result)", kinds[:3] == ["meta", "plan", "result"],
         sse_diag(events))
    run = events[2][1]["run"]
    summary = run["result"]["summary"]
    step("FE, RE and Hausman test reported", "hausman_p" in summary and summary["entities"] == 14, summary)
    fe = next(t for t in run["result"]["tables"] if t["name"] == "coefficients_fe")
    coef = {r[0]: r[1] for r in fe["rows"]}
    info(f"FE (time effects): ln_Investitsiya={coef['ln_Investitsiya']:.3f}, Hausman p={summary['hausman_p']:.3f}, "
         f"N={summary['n_obs']}")
    done = llm_step("AI interpretation in Uzbek streamed", events)
    if done is not None:
        text = done.get("text") or "".join(d.get("text", "") for e, d in events if e == "delta")
        chk = done["check"]
        info(f"number check: {chk['checked']} numbers, unverified={chk['unverified']}; {' '.join(text.split())[:240]}")
        report_rewrite("AI interpretation", done)
        report_claims("AI interpretation", chk.get("claims"))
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
    # demo/data files declare SIAT (CC BY 4.0) in their «Manba» sheet -> attribution in the report (R-5)
    step(f"{style}: SIAT data source cited with CC BY 4.0",
         "https://siat.stat.uz" in text and "creativecommons.org/licenses/by/4.0" in text
         and "SIAT portali" in text and "[Data set]" in text, text[-800:])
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


# --- scenario 4 ------------------------------------------------------------------------------------


def check_reasons(chk: dict, text: str) -> list[str]:
    """Why the program's check flagged an AI text: each reason with the text it is about."""
    reasons = ["no citation marker at all"] if chk.get("no_citations") else []
    if chk.get("invalid_markers"):
        reasons.append(f"invalid markers: {chk['invalid_markers']}")
    reasons += [f"paragraph without citation: «{p}»" for p in chk.get("paragraphs_without_citation", [])]
    for token in chk.get("numbers", {}).get("unverified", []):
        at = text.find(token)
        around = " ".join(text[max(at - 70, 0):at + len(token) + 70].split()) if at >= 0 else "(not found)"
        reasons.append(f"number not in any result: {token}  …{around}…")
    reasons += [f"contradicts the result ({c['subject']}: {c['claim']}; computed {c['computed']}): «{c['sentence']}»"
                for c in (chk.get("claims") or {}).get("contradictions", [])]
    return reasons


def report_claims(what: str, claims: dict | None) -> None:
    """N-2/N-5: sentences about test verdicts / coefficient significance that contradict the computation."""
    if claims is None:
        return
    found = claims.get("contradictions", [])
    info(f"{what} claim check: {claims.get('checked')} sentences about tests/coefficients, contradictions={len(found)}")
    for c in found:
        warn(f"{what}: contradicts the result ({c['subject']}: {c['claim']}; computed {c['computed']}): "
             f"«{c['sentence']}»")


def show_flagged(what: str, chk: dict, text: str) -> None:
    """A flagged AI text goes into the log whole, with the reasons, so the warning can be judged later."""
    for reason in check_reasons(chk, text) or ["(no reason reported by the check)"]:
        info(f"{what} flag: {reason}")
    info(f"{what} full text ({len(text.split())} words):")
    for line in text.strip().splitlines():
        print(f"        | {line}")


def report_check(what: str, chk: dict, text: str = "") -> None:
    """Print the program's check of an AI text; a failed check is a warning (model quality), never hidden."""
    unverified = chk.get("numbers", {}).get("unverified", [])
    info(f"{what} check: ok={chk.get('ok')} cited={chk.get('cited')} invalid={chk.get('invalid_markers')} "
         f"uncited_paragraphs={len(chk.get('paragraphs_without_citation', []))} unverified_numbers={unverified} "
         f"contradictions={len((chk.get('claims') or {}).get('contradictions', []))}")
    if not chk.get("ok"):
        warn(f"{what}: the program's check flagged the AI text (citations, numbers or claims); shown as such")
        show_flagged(what, chk, text)


def report_rewrite(what: str, done: dict) -> None:
    """N-3: whether the first draft failed the check and was rewritten once (the final check decides WARN)."""
    if not done.get("rewrites"):
        return
    first = done.get("first_check") or {}
    outcome = ("rewrite failed: " + done["rewrite_error"]) if done.get("rewrite_error") else (
        "rewrite kept" if done.get("rewrite_kept") else "rewrite had more problems; first draft kept")
    info(f"{what}: first draft failed the check (uncited_paragraphs="
         f"{len(first.get('paragraphs_without_citation', []))} invalid={first.get('invalid_markers')} "
         f"unverified_numbers={first.get('numbers', {}).get('unverified', first.get('unverified'))} "
         f"contradictions={len((first.get('claims') or {}).get('contradictions', []))}); rewritten once, {outcome}")


def assistant_topics(c: Client, state: dict) -> list[str]:
    """Topic proposals; up to 3 of the OpenAlex works (with DOI) are saved for the recommendations step."""
    events = c.sse("/api/research/topics", {"area": ASSISTANT_AREA, "search_text": ASSISTANT_SEARCH})
    last = events[-1] if events else ("", {})
    if last[0] == "error" and last[1].get("code") in ("source_unavailable", "http_503"):
        # Network outcome (OpenAlex unreachable or disabled): reported, the rest of the scenario continues.
        warn(f"topics: OpenAlex unavailable — {last[1].get('message')}")
        return []
    query = next((d for e, d in events if e == "query"), None)
    step("topics: the given English keywords were used (no AI query step)",
         query is not None and query["llm"] is None and query["search_text"] == ASSISTANT_SEARCH, (query, last))
    meta = next((d for e, d in events if e == "meta"), None)
    step("topics: OpenAlex yearly publication counts with provenance", meta is not None
         and meta["trend"]["provenance"]["source"] == "openalex" and meta["trend"]["years"], last)
    years = meta["trend"]["years"]
    step(f"topics: the current year {years[-1]['year']} is marked partial", years[-1]["partial"], years[-1])
    g = meta["trend"]["growth"]
    info(f"trend {years[0]['year']}–{years[-1]['year']}: total {meta['trend']['total']} works; growth "
         + (f"{g['from_year']}→{g['to_year']}: {g['from_count']}→{g['to_count']} ({g['change_pct']:+.1f}%), "
            "computed by the program" if g else "not computed"))
    for s in meta["sources"][:5]:
        w = s["work"]
        print(f"        [{s['n']}] {w.get('year')}  {w['title'][:70]}  doi:{w.get('doi')}")
    if not meta["sources"]:
        warn("topics: OpenAlex returned no works for these keywords")
        return []
    done = llm_step("topic proposals streamed with [n] citations", events)
    if done is not None:
        text = done.get("text") or "".join(d.get("text", "") for e, d in events if e == "delta")
        info(f"topics ({done['llm']['model']}): {' '.join(text.split())[:240]}")
        report_rewrite("topics", done)
        report_check("topics", done["check"], text)
    saved = []
    for src in [x for x in meta["sources"] if x["work"].get("doi")][:3]:
        status, item, _ = c.call("/api/library", "POST", {"work": src["work"]}, timeout=60)
        step(f"saved to library: [{src['n']}] {src['work']['title'][:50]}", status in (200, 201), (status, item))
        state.setdefault("saved", []).append(item["id"])
        saved.append(item["id"])
    return saved


def assistant_methodology(c: Client, panel_id: str) -> None:
    status, methods, _ = c.call("/api/research/methods")
    step("method catalogue: every method has a DOI reference", status == 200 and methods
         and all(r["doi"] and r["url"].startswith("https://doi.org/") for m in methods for r in m["refs"]), methods)
    computed = [m["id"] for m in methods if m["available"]]
    # Since the DiD tool (ADR-023) every catalogue method is computed; a method without a tool would be marked
    # available=false and shown as "not computed".
    step(f"catalogue: {len(methods)} methods, {len(computed)} computed by EconoAI (any other marked not computed)",
         0 < len(computed) <= len(methods) and all(isinstance(m["available"], bool) for m in methods), computed)
    # SSE (R-1): tokens and keep-alive pings flow, so a slow CPU answer is not cut by the web proxy at 300 s.
    events = c.sse("/api/research/methodology/stream", {"question": ASSISTANT_QUESTION, "dataset_id": panel_id},
                   timeout=900)
    kinds = [e for e, _ in events]
    last = events[-1][1] if events else {}
    if kinds and kinds[-1] == "done":
        meth = last
        step("methodology: streamed (meta, plan stage, model tokens, result)",
             kinds[:2] == ["meta", "stage"] and "delta" in kinds, kinds[:4])
        ids = {m["id"] for m in methods}
        step("methodology: methods only from the catalogue, hypotheses with H0/H1",
             all(m["id"] in ids and m["refs"] for m in meth["methods"])
             and all(h["h0"].startswith("H0") and h["h1"].startswith("H1") for h in meth["hypotheses"]), meth)
        step("methodology: answer tied to the uploaded panel", (meth.get("dataset") or {}).get("id") == panel_id,
             meth.get("dataset"))
        info(f"methods ({meth['llm']['model']}, attempt {meth['llm']['attempts']}, "
             f"{meth['latency_ms'] / 1000:.0f} s): "
             + ", ".join(f"{m['id']}{'' if m['available'] else ' (not computed)'}" for m in meth["methods"]))
        for h in meth["hypotheses"]:
            info(f"H{h['n']}: {h['statement'][:90]} — {h['y']} ~ {h['x_main']} ({h['expected_sign']}), "
                 f"testable={h['testable']}")
        if meth["dropped"]:
            info(f"dropped from the model's answer: {meth['dropped'][:3]}")
        if meth["check"]["unverified"]:
            warn(f"methodology: numbers not in the question or columns: {meth['check']['unverified']}")
    elif last.get("code") == "plan_invalid":
        # The model answered but its JSON stayed unusable after one repair: a model-quality outcome, reported.
        warn(f"methodology: model output could not be used ({last.get('message')})")
    elif args.expect_llm:
        step("methodology answered by the model", False, sse_diag(events))
    else:
        step("methodology, or an Uzbek no-model message",
             last.get("code") in ("no_provider", "providers_failed", "local_required"), sse_diag(events))
        info(f"methodology unavailable: {last.get('message')}")


def assistant_hypothesis(c: Client, panel_id: str) -> int:
    status, ht, _ = c.call("/api/research/hypotheses/test", "POST", {"dataset_id": panel_id, **HYPOTHESIS},
                           timeout=180)
    step("hypothesis test computed by the panel tool (no AI)",
         status == 200 and ht["run"]["origin"] == "hypothesis" and ht["run"]["tool"] == "panel", (status, ht))
    v, summary = ht["verdict"], ht["run"]["result"]["summary"]
    info(ht["h0"])
    info(ht["h1"])
    step(f"verdict computed: {v['label']}", v["status"] in VERDICTS, v)
    hp = summary.get("hausman_p")
    expected_model = ("fe" if hp < 0.05 else "re") if isinstance(hp, int | float) else "fe"
    step(f"model chosen by Hausman: {v['model']} (p = {hp})", v["model"] == expected_model, v)
    table = next(t for t in ht["run"]["result"]["tables"] if t["name"] == f"coefficients_{v['model']}")
    row = dict(zip(table["columns"], next(r for r in table["rows"] if r[0] == v["term"]), strict=True))
    same = all(abs(row[k] - v[k]) <= 1e-12 * max(1.0, abs(row[k])) for k in ("coef", "p_value"))
    step("verdict uses the coefficient and p-value of the computed table", same, (row, v))
    info(v["explanation"])
    return ht["run"]["id"]


def assistant_recommendations(c: Client, run_id: int, work_ids: list[str], question: str = RECOMMENDATION_QUESTION,
                              based_on: str = "hypothesis") -> None:
    events = c.sse("/api/research/recommendations",
                   {"run_id": run_id, "work_ids": work_ids, "question": question})
    meta = events[0][1] if events and events[0][0] == "meta" else {}
    step(f"recommendations: based on {based_on} run #{run_id} [R] and {len(work_ids)} saved works [n]",
         (meta.get("run") or {}).get("id") == run_id and len(meta.get("sources", [])) == len(work_ids), events[:1])
    done = llm_step("recommendations streamed with [R]/[n] evidence", events)
    if done is not None:
        text = done.get("text") or "".join(d.get("text", "") for e, d in events if e == "delta")
        chk = done["check"]
        info(f"recommendations ({done['llm']['model']}): uses_result={chk['uses_result']}; "
             f"{' '.join(text.split())[:240]}")
        report_rewrite("recommendations", done)
        report_check("recommendations", chk, text)


def assistant_deep(c: Client, state: dict, keep: pathlib.Path | None) -> None:
    status, run, _ = c.call("/api/research/deep", "POST", {"question": DEEP_QUESTION})
    step("deep research queued as a worker job", status == 201 and run.get("status") == "queued", (status, run))
    state.setdefault("deep_runs", []).append(run["id"])
    deadline, last, t0 = time.time() + args.deep_timeout, None, time.monotonic()
    while True:
        _, d, _ = c.call(f"/api/research/deep/{run['id']}")
        p = d.get("progress") or {}
        now = (d["status"], p.get("node"), p.get("revision_round"))
        if now != last:
            info(f"{time.monotonic() - t0:5.0f} s  {d['status']}: node={p.get('node')} next={p.get('next')} "
                 f"sub_questions={len(p.get('sub_questions') or [])} sources={p.get('sources')} "
                 f"sections={p.get('sections')} round={p.get('revision_round')} failing={p.get('failing_parts')}")
            last = now
        if d["status"] in ("done", "failed") or time.time() > deadline:
            break
        time.sleep(10)
    if d["status"] == "failed":
        no_model = (d.get("error") or "").startswith("Til modeli")
        step("deep research finished (or the Uzbek no-model message)", no_model and not args.expect_llm, d.get("error"))
        info(f"deep research stopped without a model (accepted without --expect-llm): {d.get('error')}")
        return
    step(f"deep research finished within {args.deep_timeout} s", d["status"] == "done", d["status"])
    res = d["result"]
    sources = res["sources"]
    step(f"deep research: {len(res['sub_questions'])} sub-questions, {len(sources)} sources with provenance",
         sources and all(s["work"]["provenance"]["source"] for s in sources), res.get("warnings"))
    step("every source has a DOI or URL", all(s["work"].get("doi") or s["work"].get("url") for s in sources))
    chk = res["check"]
    info(f"deep research check: ok={chk['ok']} failed_parts={chk['failed_parts']} rounds={chk['revision_rounds']} "
         f"invalid={chk['invalid_markers']} unverified_numbers={chk['unverified_numbers']}")
    if not chk["ok"]:
        warn(f"deep research: {len(chk['failed_parts'])} part(s) still fail the check after revisions; marked so")
        for part in (p for p in res["parts"] if not p["check"]["ok"]):
            info(f"failed part «{part['heading']}» ({part['kind']}): sources={part['sources']} "
                 f"cited={part['check']['cited']} revisions={part['revisions']}")
            show_flagged(f"«{part['heading']}»", part["check"], part["text"])
    for part in (p for p in res["parts"] if p.get("removed_paragraphs")):
        for r in part["removed_paragraphs"]:
            info(f"«{part['heading']}»: uncited paragraph removed after revisions: «{r}»")
    for w in res.get("warnings", []):
        info(f"deep research warning: {w}")
    spec = {"title": "Chuqur tadqiqot", "author": "EconoAI namoyishi", "style": "apa",
            "sections": [{"kind": "research", "run_id": run["id"]}]}
    status, blob, _ = c.call("/api/reports/docx", "POST", spec, timeout=180)
    ok = status == 200 and isinstance(blob, bytes) and blob[:2] == b"PK"
    text = re.sub(r"<[^>]+>", "", zipfile.ZipFile(io.BytesIO(blob)).read("word/document.xml").decode()) if ok else ""
    step("deep research as a DOCX `research` section with the bibliography",
         ok and "Foydalanilgan adabiyotlar" in text, (status, blob[:200] if isinstance(blob, bytes) else blob))
    if keep:
        (keep / "chuqur_tadqiqot.docx").write_bytes(blob)


def scenario_assistant(c: Client, state: dict, keep: pathlib.Path | None) -> None:
    print("Senariy 4 — Tadqiqot yordamchisi")
    topic_works = assistant_topics(c, state)
    panel_id = state.get("panel_dataset")
    if panel_id is None:
        panel_id = upload_dataset(c, PANEL)["id"]
        state.setdefault("datasets", []).append(panel_id)
    assistant_methodology(c, panel_id)
    run_id = assistant_hypothesis(c, panel_id)
    # Sources [n] are the topic step's OpenAlex works; without them the recommendations rest on [R] only.
    assistant_recommendations(c, run_id, topic_works)
    if args.deep:
        assistant_deep(c, state, keep)
    else:
        info("deep research skipped (add --deep; several minutes on a CPU-only model)")


# --- scenario 5 ------------------------------------------------------------------------------------


def scenario_farm(c: Client, state: dict) -> None:
    print("Senariy 5 — Xo‘jalik: foyda va rentabellik (namuna ma’lumot)")
    farm = upload_dataset(c, FARM)
    state.setdefault("datasets", []).append(farm["id"])
    step("sample farm: 16 rows, 4 crops × 2021–2024", farm["rows"] == 16, farm["rows"])
    body = {"dataset_id": farm["id"], "question": FARM_QUESTION}
    if not args.expect_llm:  # no model to plan: give the tool and the columns
        body |= {"tool": "profitability", "params": {"revenue": "tushum", "costs": FARM_COSTS, "group": "ekin"}}
    events = c.sse("/api/analysis/ask", body)
    kinds = [e for e, _ in events]
    step("profitability computed (plan -> result)", kinds[:3] == ["meta", "plan", "result"], sse_diag(events))
    plan = events[1][1]
    params = plan.get("params") or {}
    if args.expect_llm:
        step("AI chose the profitability tool from the question alone", plan.get("tool") == "profitability",
             plan)
        notes = [*(plan.get("column_corrections") or []), *(plan.get("adjustments") or [])]
        info(f"AI plan: {json.dumps(params, ensure_ascii=False)}" + (f"; repairs: {notes}" if notes else ""))
    step("revenue = «tushum» and all five cost columns",
         params.get("revenue") == "tushum" and sorted(params.get("costs") or []) == sorted(FARM_COSTS), params)
    run = events[2][1]["run"]
    summary = run["result"]["summary"]
    step(f"profit = revenue − costs = {FARM_REVENUE - FARM_COSTS_TOTAL}",
         (summary.get("revenue_total"), summary.get("costs_total"), summary.get("profit_total"))
         == (FARM_REVENUE, FARM_COSTS_TOTAL, FARM_REVENUE - FARM_COSTS_TOTAL), summary)
    tables = {t["name"]: t for t in run["result"]["tables"]}
    by_group = tables.get("profitability_by_group", {"rows": []})
    losses = [r[0] for r in by_group["rows"] if isinstance(r[3], int | float) and r[3] < 0]
    if params.get("group") == "ekin":
        step("loss-making crop found: paxta", losses == ["paxta"], by_group["rows"])
    info(f"xarajat rentabelligi {summary.get('cost_profitability_pct'):.2f}%, sotish rentabelligi "
         f"{summary.get('sales_profitability_pct'):.2f}%; zarar: {losses or '—'}")
    done = llm_step("AI interpretation in Uzbek streamed", events)
    if done is not None:
        text = done.get("text") or "".join(d.get("text", "") for e, d in events if e == "delta")
        chk = done["check"]
        info(f"number check: {chk['checked']} numbers, unverified={chk['unverified']}; {' '.join(text.split())[:240]}")
        report_rewrite("AI interpretation", done)
        report_claims("AI interpretation", chk.get("claims"))
    status, be, _ = c.call("/api/analysis/runs", "POST", {
        "dataset_id": farm["id"], "tool": "profitability",
        "params": {"revenue": "tushum", "costs": FARM_COSTS, "group": "ekin", "time": "yil", "area": "maydon_ga",
                   "output": "hosil_t", "fixed_costs": ["ijara"]},
    }, timeout=180)
    rows = next((t["rows"] for t in be["result"]["tables"] if t["name"] == "break_even"), []) if status == 201 else []
    # Cotton's 2024 price (7500) is below its variable cost per tonne (≈8000): it has no break-even output.
    none = sorted(r[0] for r in rows if r[5] is None)
    step("break-even by crop (last year, rent fixed): 3 crops, none for paxta (price < variable cost)",
         len(rows) == 4 and none == ["paxta"], rows)
    info("zararsizlik nuqtasi, t: " + ", ".join(
        f"{r[0]} {r[5]:.1f} (haqiqiy {r[6]})" if r[5] is not None else f"{r[0]} yo‘q (narx {r[3]:.0f} < "
        f"o‘zgaruvchan xarajat {r[2]:.0f})" for r in rows))
    status, svg, headers = c.call(f"/api/analysis/runs/{be['id']}/chart.svg")
    step("profit (loss) chart (SVG) served", status == 200 and b"Foyda (zarar)" in svg, headers.get("content-type"))
    assistant_recommendations(c, run["id"], [], FARM_RECOMMENDATION_QUESTION, "profitability")


def chat_fulltext(found: dict) -> None:
    """The open full texts the program read by itself, with where each one came from."""
    works = found["works"]
    info(f"qidiruv: «{found.get('query')}», manbalar: "
         + ", ".join(f"{x['source']}={x['status']}" for x in found.get("sources") or []))
    read = [w for w in works if w.get("fulltext")]
    if not read:
        return warn("no open full text could be read; the answer uses abstracts only")
    step(f"{len(read)} open full texts read, each among the {found['summarized']} works of the answer",
         found["read"] == len(read) and all(w["n"] <= found["summarized"] for w in read), found["read"])
    step("every passage has its page, every text its PDF link and time",
         all(w["fulltext"]["passages"] and w["fulltext"]["url"].startswith("http") and w["fulltext"]["retrieved_at"]
             and all(1 <= p["page"] <= w["fulltext"]["n_pages"] and p["text"] for p in w["fulltext"]["passages"])
             for w in read), [w["fulltext"] for w in read])
    for w in read:
        t = w["fulltext"]
        info(f"[{w['n']}] {w['work']['title'][:90]} — betlar: {[p['page'] for p in t['passages']]} / {t['n_pages']}, "
             f"litsenziya: {t['license'] or 'ko‘rsatilmagan'}")


# --- scenario 6 ------------------------------------------------------------------------------------


def chat_turn(c: Client, conv: str, content: str) -> tuple[list, dict]:
    """(events, the event payloads by name: the last of each kind)."""
    t0 = time.monotonic()
    events = c.sse(f"/api/chat/conversations/{conv}/turn", {"content": content})
    by = dict(events)
    route = by.get("route") or {}
    info(f"«{content}» -> {route.get('tool')} (tanladi: {route.get('by')}), {time.monotonic() - t0:.0f} s")
    return [e for e in events if e[0] != "saved"], by  # `llm_step` reads the last event of the answer


def chat_analysis(c: Client, conv: str, state: dict, question: str) -> tuple[dict, dict] | None:
    """A question answered from official data: (tool_data, run); None without a model."""
    events, by = chat_turn(c, conv, question)
    data = (by.get("tool_data") or {}).get("data") or {}
    if data.get("kind") == "data":
        state.setdefault("datasets", []).append(data["dataset"]["id"])
    if not args.expect_llm and "result" not in by:
        step("official data question (or a plain Uzbek error without a model)", bool(by.get("error", {}).get("message")), sse_diag(events))
        return None
    step("AI uses official data, no file attached", (by.get("route") or {}).get("tool") == "data", sse_diag(events))
    step("computed and saved in the conversation", "result" in by and by["saved"]["run_id"] is not None, sse_diag(events))
    done = llm_step("AI interpretation in Uzbek streamed", events, ("result", "delta"))
    if done is not None:
        chk = done["check"]
        info(f"number check: {chk['checked']} numbers, unverified={chk['unverified']}; {' '.join(done['text'].split())[:240]}")
        report_rewrite("chat interpretation", done)
        report_claims("chat interpretation", chk.get("claims"))
    return data, by["result"]["run"]


def scenario_chat(c: Client, state: dict, keep: pathlib.Path | None) -> None:
    print("Senariy 6 — AI suhbat: faylsiz savol, davom savoli, ilmiy qidiruv, Word hisobot")
    status, conv, _ = c.call("/api/chat/conversations", "POST", {})
    step("conversation created", status == 201, conv)
    conv = conv["id"]
    state.setdefault("conversations", []).append(conv)
    first = chat_analysis(c, conv, state, CHAT_DATA_QUESTION)
    if first:
        data, run = first
        ids = [i["id"] for i in data["indicators"]]
        step("both indicators of the question loaded, each with its source link",
             len(ids) >= 2 and all(i["url"].startswith("https://") for i in data["indicators"]), data)
        info(f"ko‘rsatkichlar: {[i['name'] for i in data['indicators']]}; vosita: {run['tool']}")
        second = chat_analysis(c, conv, state, CHAT_FOLLOW_UP)
        if second:
            step("follow-up computed on the same table: forecast",
                 second[0]["dataset"]["id"] == data["dataset"]["id"] and second[1]["tool"] == "forecast",
                 (second[0]["dataset"], second[1]["tool"], second[1]["params"]))
    events, by = chat_turn(c, conv, CHAT_SEARCH)
    found = (by.get("tool_data") or {}).get("data") or {}
    step("scientific search chosen from the question", found.get("kind") == "search", sse_diag(events))
    works = found.get("works") or []
    if works:
        step(f"{len(works)} real works, none sample", not any(w["work"]["provenance"]["is_sample"] for w in works))
        chat_fulltext(found)
        llm_step("AI summary of the works streamed", events)
        chk = found.get("check") or (by.get("done") or {}).get("check")
        if chk and (chk["uncited"] or chk["invalid_markers"] or chk["numbers"]["unverified"]):
            warn(f"search summary check: {json.dumps(chk, ensure_ascii=False)[:300]}")
    else:
        warn(f"search found nothing: {found.get('query')} {found.get('sources')}")
    status, blob, headers = c.call(f"/api/reports/conversations/{conv}", "POST", {}, timeout=180)
    if status == 422 and not first and not args.expect_llm:
        info(f"no finished answer without a model: {blob}")
        return
    step(f"conversation as DOCX ({len(blob) if isinstance(blob, bytes) else 0} bytes)",
         status == 200 and isinstance(blob, bytes) and blob[:2] == b"PK", (status, blob))
    z = zipfile.ZipFile(io.BytesIO(blob))
    text = re.sub(r"<[^>]+>", "", z.read("word/document.xml").decode())
    step("report has every question as a section", all(q in text for q in (
        [CHAT_DATA_QUESTION, CHAT_FOLLOW_UP] if first else []) + ([CHAT_SEARCH] if "done" in by else [])), text[:400])
    if first:
        step("report has the computed charts and the data source",
             any(n.startswith("word/media/") for n in z.namelist())
             and ("World Bank" in text or "siat.stat.uz" in text), z.namelist())
    if args.render:
        render(blob, "suhbat")
    if keep:
        (keep / "suhbat_hisoboti.docx").write_bytes(blob)


# --- driver ----------------------------------------------------------------------------------------


def cleanup(c: Client, state: dict) -> None:
    for run_id in state.get("deep_runs", []):
        c.call(f"/api/research/deep/{run_id}", "DELETE")
    for conv_id in state.get("conversations", []):
        c.call(f"/api/chat/conversations/{conv_id}", "DELETE")
    for doc_id in state.get("docs", []):
        c.call(f"/api/documents/{doc_id}", "DELETE")
    for ds_id in state.get("datasets", []):
        c.call(f"/api/datasets/{ds_id}", "DELETE")
    for item in state.get("saved", []):
        c.call(f"/api/library/{item}", "DELETE")


def wanted(n: int) -> bool:
    return not args.only or str(n) in {x.strip() for x in args.only.split(",")}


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
        if wanted(1) or wanted(3):
            scenario_research(c, state)
        if wanted(2) or wanted(3):
            scenario_economist(c, state)
        if wanted(3):
            scenario_report(c, state, keep)
        if wanted(4):
            scenario_assistant(c, state, keep)
        if wanted(5):
            scenario_farm(c, state)
        if wanted(6):
            scenario_chat(c, state, keep)
    finally:
        cleanup(c, state)
        r = compose_cli("delete-user", "--email", email)
        print(("  PASS  " if r.returncode == 0 else "  WARN  ") + f"[{n}] uploads and temporary user removed")
    return time.monotonic() - t0


def main() -> None:
    for f in [PANEL, REPUBLIC, FARM, *PDFS]:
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
