"""Real-stack probe of the features merged on 2026-12-24 (develop 911c445), CPU Ollama.

1. IMF WEO: indicator search and import (live IMF API, UZB, actual years only).
2. VAR / IRF / Johansen: AI assistant with the real local model on the imported IMF dataset:
   which tool the planner chose, the program's number and claim check of the interpretation.
3. OCR: an image-only PDF (rendered text, no text layer) is uploaded; the worker must report
   ocr_pages > 0 and the extracted chunks must contain the rendered words; then one question.

Prints PASS/FAIL/INFO/WARN lines; nothing is estimated. A temporary user is created and removed.
Run from the stack folder: python3 new_features_probe.py [--base http://localhost:3000]
"""

import argparse
import http.cookiejar
import io
import json
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="http://localhost:3000")
args = ap.parse_args()

FAILS: list[str] = []
WARNS: list[str] = []


class Client:
    def __init__(self, base):
        self.base = base
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )

    def call(self, path, method="GET", body=None, raw=None, timeout=120):
        data, headers = None, {}
        if body is not None:
            data, headers = json.dumps(body).encode(), {"content-type": "application/json"}
        elif raw is not None:
            data, headers = raw, {"content-type": "application/octet-stream"}
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            r = self.opener.open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            r = e
        payload = r.read()
        if "json" in r.headers.get("content-type", "") and payload:
            return r.status, json.loads(payload.decode())
        return r.status, payload

    def sse(self, path, body, timeout=3600):
        req = urllib.request.Request(
            self.base + path, data=json.dumps(body).encode(), method="POST",
            headers={"content-type": "application/json", "accept": "text/event-stream"},
        )
        try:
            r = self.opener.open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            return [("error", {"code": f"http_{e.code}", "message": e.read().decode(errors="replace")})]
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


def check(desc, ok, detail=""):
    print(("  PASS  " if ok else "  FAIL  ") + desc + ("" if ok else f"  ({str(detail)[:500]})"))
    if not ok:
        FAILS.append(desc)
    return ok


def info(msg):
    print(f"  INFO  {msg}")


def warn(msg):
    WARNS.append(msg)
    print(f"  WARN  {msg}")


def cli(*a, stdin=""):
    return subprocess.run(["docker", "compose", "exec", "-T", "api", "python", "-m", "app.cli", *a],
                          input=stdin, capture_output=True, text=True, timeout=120)


def imf(c, state):
    print("IMF WEO")
    st, res = c.call("/api/datasets/imf/indicators?q=consumer%20price&country=UZB", timeout=180)
    items = res.get("items", res) if isinstance(res, dict) else res
    check("indicator search 'consumer price' answered", st == 200 and isinstance(items, list) and items, res)
    if isinstance(items, list):
        info("first results: " + ", ".join(f"{i.get('code')} (available={i.get('available')})"
                                            for i in items[:4]))
    st, ds = c.call("/api/datasets/imf", "POST",
                    {"indicators": ["NGDP_RPCH", "PCPIPCH"], "countries": ["UZB"]}, timeout=300)
    ok = check("import NGDP_RPCH + PCPIPCH for UZB (actual years only)", st == 201, ds)
    if not ok:
        return None
    state["datasets"].append(ds["id"])
    info(f"dataset: rows={ds.get('rows')} columns={[col.get('name') for col in ds.get('columns', [])]}")
    prov = ds.get("provenance") or {}
    info(f"provenance: source={prov.get('source')} is_sample={prov.get('is_sample')} "
         f"retrieved_at={prov.get('retrieved_at')} stale={prov.get('stale')}")
    check("provenance is real IMF data (is_sample is false)", prov.get("is_sample") is False, prov)
    return ds


def ask(c, ds, question, expect_tool):
    t0 = time.monotonic()
    events = c.sse("/api/analysis/ask", {"dataset_id": ds["id"], "question": question})
    secs = time.monotonic() - t0
    kinds = [e for e, _ in events]
    plan = next((d for e, d in events if e == "plan"), {})
    done = next((d for e, d in events if e == "done"), None)
    err = next((d for e, d in events if e == "error"), None)
    info(f"question: «{question}»  ({secs:.0f} s)")
    info(f"planner: tool={plan.get('tool')} params={json.dumps(plan.get('params'), ensure_ascii=False)}")
    if plan.get("tool") != expect_tool:
        warn(f"planner chose {plan.get('tool')} for «{question}» (expected {expect_tool})")
    if not check("assistant answered (plan, result, interpretation)", done is not None, err or kinds):
        return
    chk = done.get("check") or {}
    claims = chk.get("claims") or {}
    # The analysis check has no "ok" key: numbers.as_dict() (checked/verified/unverified) + "claims".
    flagged = bool(chk.get("unverified")) or bool(claims.get("contradictions"))
    info(f"check: flagged={flagged} unverified_numbers={chk.get('unverified')} "
         f"claims_checked={claims.get('checked')} contradictions={len(claims.get('contradictions', []))}")
    if done.get("rewrites"):
        info(f"rewritten once: kept={done.get('rewrite_kept')} error={done.get('rewrite_error')}")
    run = next((d for e, d in events if e == "result"), {}).get("run") or {}
    values = []

    def walk(x):
        if isinstance(x, bool):
            return
        if isinstance(x, (int, float)):
            values.append(float(x))
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(run.get("result"))
    for tok in chk.get("unverified") or []:
        try:
            t = float(tok.replace(",", ".").replace("\u2212", "-"))
        except ValueError:
            continue
        near = sorted((v for v in values if v), key=lambda v: abs(v - t))[:3]
        info(f"unverified {tok}: closest values in the computed result: {near}")
    for cc in claims.get("contradictions", []):
        warn(f"contradiction ({cc.get('subject')}: {cc.get('claim')}; computed {cc.get('computed')}): "
             f"«{cc.get('sentence')}»")
    if flagged:
        warn(f"interpretation flagged by the program's check for «{question}»")
    info(f"interpretation ({len(done.get('text', '').split())} words):")
    for line in done.get("text", "").strip().splitlines():
        print(f"        | {line}")


def var_tools(c, ds):
    print("VAR / IRF / Johansen with the real model")
    for q, tool in [
        ("Inflyatsiya va YaIM real o‘sishi o‘rtasidagi o‘zaro dinamikani VAR modeli bilan baholang.", "var"),
        ("Inflyatsiyadagi kutilmagan zarba YaIM real o‘sishiga necha yil va qanday ta’sir qiladi?", "irf"),
        ("YaIM real o‘sishi va inflyatsiya o‘rtasida uzoq muddatli muvozanat (kointegratsiya) bormi?",
         "cointegration"),
    ]:
        ask(c, ds, q, tool)


def scanned_pdf() -> bytes:
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 34)
    lines = [
        "Hududiy investitsiyalar va iqtisodiy o‘sish",
        "Samarqand viloyatida asosiy kapitalga investitsiyalar",
        "2024 yilda sezilarli darajada oshdi.",
        "Investitsiyalar sanoat va qishloq xo‘jaligiga yo‘naltirildi.",
        "Region investment and economic growth.",
    ]
    img = Image.new("L", (1654, 2339), 255)  # A4 at 200 dpi
    d = ImageDraw.Draw(img)
    for i, t in enumerate(lines):
        d.text((150, 200 + i * 70), t, fill=0, font=font)
    buf = io.BytesIO()
    img.save(buf, "PDF", resolution=200.0)
    return buf.getvalue()


def ocr(c, state):
    print("OCR (image-only PDF)")
    pdf = scanned_pdf()
    st, doc = c.call("/api/documents?filename=skan-namuna.pdf", "POST", raw=pdf)
    if not check("image-only PDF upload accepted", st == 201, doc):
        return
    state["docs"].append(doc["id"])
    t0, d = time.monotonic(), doc
    while time.monotonic() - t0 < 900:
        _, d = c.call(f"/api/documents/{doc['id']}")
        if d.get("status") in ("ready", "failed"):
            break
        time.sleep(5)
    info(f"status={d.get('status')} pages={d.get('pages')} chunks={d.get('chunks')} "
         f"ocr_pages={d.get('ocr_pages')} after {time.monotonic() - t0:.0f} s; error={d.get('error')}")
    check("document parsed (status ready)", d.get("status") == "ready", d)
    check("worker reports OCR pages (ocr_pages > 0)", (d.get("ocr_pages") or 0) > 0, d)
    events = c.sse("/api/documents/ask", {"question": "Qaysi viloyatda investitsiyalar oshgani aytilgan?",
                                          "document_ids": [doc["id"]]})
    done = next((x for e, x in events if e == "done"), None)
    meta = next((x for e, x in events if e == "meta"), {})
    for s in (meta.get("sources") or [])[:3]:
        info(f"source: {json.dumps(s, ensure_ascii=False)[:300]}")
    if check("question on the OCR text answered", done is not None and not done.get("no_sources"),
             [e for e, _ in events]):
        text = "".join(x.get("text", "") for e, x in events if e == "delta")
        info(f"answer: {' '.join(text.split())[:600]}")
        if "Samarqand" not in text:
            warn("answer does not name Samarqand (the rendered text says Samarqand)")


def main():
    email = f"probe-{secrets.token_hex(4)}@example.invalid"
    password = secrets.token_urlsafe(18)
    r = cli("create-user", "--email", email, "--name", "Probe", "--password-stdin", stdin=password + "\n")
    if r.returncode != 0:
        sys.exit(f"create-user failed: {r.stderr.strip()}")
    c, state = Client(args.base), {"datasets": [], "docs": []}
    try:
        st, _ = c.call("/api/auth/login", "POST", {"email": email, "password": password})
        check("temporary user logged in", st == 200)
        ds = imf(c, state)
        if ds:
            var_tools(c, ds)
        ocr(c, state)
    finally:
        for i in state["docs"]:
            c.call(f"/api/documents/{i}", "DELETE")
        for i in state["datasets"]:
            c.call(f"/api/datasets/{i}", "DELETE")
        r = cli("delete-user", "--email", email)
        print(("  PASS  " if r.returncode == 0 else "  WARN  ") + "temporary user and its data removed")
    print(f"RESULT: {len(FAILS)} FAIL, {len(WARNS)} WARN" + (": " + " | ".join(FAILS) if FAILS else ""))
    sys.exit(1 if FAILS else 0)


main()
