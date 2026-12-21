"""Usage: python3 docs/audit/probes/n2_n5_probe.py OUT.jsonl [--ols N] [--recs N]  (running stack, real model)

N-2 / N-5 measurement. Writes one JSON line per AI answer with the full text and the computed values it describes:
- N-2: AI interpretation (POST /api/analysis/runs/{id}/interpret, empty question as the web «AI sharhi» button)
  of the republic OLS (ln_YHM ~ ln_Investitsiya + Mehnat_ulushi, HC1), whose result carries the Breusch–Pagan,
  Jarque–Bera (and Ljung–Box) rows. Same run as the overnight probe where the BP H0 was inverted.
- N-5: evidence-based recommendations from the demo hypothesis run (regional panel), no saved works.
The texts are analysed afterwards (docs/audit/probes/n2_n5_analyse.py). A temporary user is created and deleted.
"""

import json
import secrets
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from n2_client import HYPOTHESIS, QUESTION, Client, cli  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
args = sys.argv[1:]
out = Path(args[0])
n_ols = int(args[args.index("--ols") + 1]) if "--ols" in args else 5
n_recs = int(args[args.index("--recs") + 1]) if "--recs" in args else 5
OLS = {"y": "ln_YHM", "x": ["ln_Investitsiya", "Mehnat_ulushi"], "robust": "HC1"}


def p(*a):
    print(f"[{time.strftime('%H:%M:%S')}]", *a, flush=True)


def write(rec: dict) -> None:
    with out.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


email, password = f"n2-{secrets.token_hex(4)}@probe.local", secrets.token_urlsafe(16)
cli(["create-user", "--email", email, "--name", "N2", "--password-stdin"], password + "\n")
c = Client()
try:
    c.json("/api/auth/login", {"email": email, "password": password})
    if n_ols:
        raw = (ROOT / "demo/data/respublika_2010_2025.xlsx").read_bytes()
        ds = c.json("/api/datasets?filename=respublika_2010_2025.xlsx", raw=raw)
        run = c.json("/api/analysis/runs", {"dataset_id": ds["id"], "tool": "ols", "params": OLS})
        diag = next((t for t in run["result"]["tables"] if t.get("name") == "diagnostics"), None)
        p("ols run", run["id"], "diagnostics", diag and diag["rows"])
        for i in range(1, n_ols + 1):
            t0 = time.monotonic()
            ev = c.sse(f"/api/analysis/runs/{run['id']}/interpret", {"question": ""})
            text = "".join(d.get("text", "") for e, d in ev if e == "delta")
            done = next((d for e, d in ev if e == "done"), None) or {}
            err = next((d for e, d in ev if e == "error"), None)
            secs = round(time.monotonic() - t0)
            write({"kind": "ols", "i": i, "secs": secs, "text": text, "done": done, "error": err,
                   "diagnostics": diag, "result": run["result"]})
            p(f"ols #{i}: {secs}s error={err} done_keys={sorted(done)}")
    if n_recs:
        raw = (ROOT / "demo/data/hududlar_panel_2010_2025.xlsx").read_bytes()
        ds = c.json("/api/datasets?filename=hududlar_panel_2010_2025.xlsx", raw=raw)
        ht = c.json("/api/research/hypotheses/test", {"dataset_id": ds["id"], **HYPOTHESIS}, timeout=300)
        run = ht["run"]
        p("hypothesis run", run["id"], "verdict", ht["verdict"])
        for i in range(1, n_recs + 1):
            t0 = time.monotonic()
            ev = c.sse("/api/research/recommendations", {"run_id": run["id"], "work_ids": [], "question": QUESTION})
            done = next((d for e, d in ev if e == "done"), None) or {}
            err = next((d for e, d in ev if e == "error"), None)
            text = done.get("text") or "".join(d.get("text", "") for e, d in ev if e == "delta")
            secs = round(time.monotonic() - t0)
            write({"kind": "recs", "i": i, "secs": secs, "text": text, "done": done, "error": err,
                   "verdict": ht["verdict"], "result": run["result"]})
            p(f"recs #{i}: {secs}s error={err} check_ok={(done.get('check') or {}).get('ok')}")
finally:
    p("cleanup:", cli(["delete-user", "--email", email]))
