"""Real-model probe of the AI analysis interpretation (planner → computation → interpretation → checks).

Runs the assistant in-process (`app.analysis.assistant.stream_ask`) against a Postgres database and the LLM
configured by the usual settings (`DATABASE_URL`, `LLM_OLLAMA_BASE_URL`, `LLM_OLLAMA_MODEL`, ...). Nothing is
mocked: the plan and the interpretation come from the configured model, the numbers from the analysis tools,
and the verdicts from the program's checks (`numbers.py`, `claims.py`).

Cases (the questions of the 2026-12-24 regression probe, docs/audit/logs/2026-12-24-regress-911c445/):
- var, irf, coint: IMF WEO NGDP_RPCH + PCPIPCH for UZB (actual years). The data must already be in the
  database's `connector_cache` (copied from a stack that imported it); the probe does no network call to IMF.
- panel: demo/data/hududlar_panel_2010_2025.xlsx with the panel tool and parameters of demo scenario 2.

Every run's events (plan, result summary, rewrite problems, final text and check) are written as JSON to
--out; a short summary is printed. Usage (from services/api):

    DATABASE_URL=... LLM_OLLAMA_MODEL=... STORAGE_DIR=... \
        uv run python ../../scripts/interpret_probe.py --out <dir> --label after --repeat 2
"""

import argparse
import asyncio
import json
import secrets
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "demo/data/hududlar_panel_2010_2025.xlsx"
QUESTIONS = {
    "var": "Inflyatsiya va YaIM real o‘sishi o‘rtasidagi o‘zaro dinamikani VAR modeli bilan baholang.",
    "irf": "Inflyatsiyadagi kutilmagan zarba YaIM real o‘sishiga necha yil va qanday ta’sir qiladi?",
    "coint": "YaIM real o‘sishi va inflyatsiya o‘rtasida uzoq muddatli muvozanat (kointegratsiya) bormi?",
    "panel": "Investitsiyalar hududlar YHMiga qanday bog‘liq? Natijani sharhlang.",
}
PANEL_PARAMS = {
    "y": "ln_YHM",
    "x": ["ln_Investitsiya", "Mehnat_ulushi"],
    "entity": "Hudud",
    "time": "Yil",
    "model": "compare",
    "time_effects": True,
}


def parse_sse(chunks: list[str]) -> list[tuple[str, dict]]:
    events = []
    for chunk in chunks:
        if chunk.startswith(":"):
            continue
        event, data = None, []
        for line in chunk.strip().split("\n"):
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: "):
                data.append(line[6:])
        if event:
            events.append((event, json.loads("\n".join(data))))
    return events


async def run_case(name: str, ds_id, user_id: int, runtime) -> dict:
    from app.analysis.assistant import prepare, stream_ask
    from app.db.session import get_sessionmaker

    tool, params = ("panel", PANEL_PARAMS) if name == "panel" else (None, None)
    with get_sessionmaker()() as db:
        p = prepare(db, user_id, ds_id, QUESTIONS[name], tool, params)
    started = time.monotonic()
    chunks = [c async for c in stream_ask(p, runtime)]
    events = parse_sse(chunks)
    out: dict = {"case": name, "question": QUESTIONS[name], "seconds": round(time.monotonic() - started)}
    deltas: list[str] = []
    for ev, data in events:
        if ev == "plan":
            out["plan"] = data
        elif ev == "result":
            r = data["run"]["result"]
            out["result"] = {"tool": r["tool"], "summary": r["summary"], "notes": r["notes"]}
        elif ev == "rewrite":
            out["rewrite_problems"] = data["problems"]
            out["first_text"] = "".join(deltas)
            deltas = []
        elif ev == "delta":
            deltas.append(data["text"])
        elif ev == "done":
            out["done"] = data
        elif ev == "error":
            out["error"] = data
    return out


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--label", default="run")
    ap.add_argument("--repeat", type=int, default=2)
    ap.add_argument("--cases", default="var,irf,coint,panel")
    args = ap.parse_args()
    from app.auth.service import create_user
    from app.core.config import get_settings
    from app.datasets.service import store_upload
    from app.datasources.imf_service import import_imf
    from app.db.session import get_sessionmaker
    from app.llm.runtime import build_runtime

    settings = get_settings()
    runtime = build_runtime(settings)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    cases = [c for c in args.cases.split(",") if c]
    with get_sessionmaker()() as db:
        user = create_user(db, f"probe-{secrets.token_hex(4)}@example.invalid", secrets.token_urlsafe(16))
        user_id = user.id
        imf = await import_imf(db, user_id, ["NGDP_RPCH", "PCPIPCH"], ["UZB"])
        panel = store_upload(db, user_id, PANEL.read_bytes(), PANEL.name) if "panel" in cases else None
        ids = {"imf": imf.id, "panel": panel.id if panel else None}
        print(
            f"model={settings.llm_ollama_model} imf rows={imf.rows} panel rows={panel.rows if panel else '-'}"
        )
    for i in range(1, args.repeat + 1):
        for name in cases:
            res = await run_case(name, ids["panel" if name == "panel" else "imf"], user_id, runtime)
            path = out_dir / f"{args.label}-{name}-{i}.json"
            path.write_text(json.dumps(res, ensure_ascii=False, indent=2))
            done = res.get("done") or {}
            check = done.get("check") or {}
            claims = check.get("claims") or {}
            print(
                f"[{args.label} {name} #{i}] {res['seconds']} s tool={(res.get('plan') or {}).get('tool')} "
                f"rewrites={done.get('rewrites')} kept={done.get('rewrite_kept')} "
                f"unverified={check.get('unverified')} "
                f"contradictions={len(claims.get('contradictions') or [])} "
                f"error={res.get('error')}",
                flush=True,
            )
            for c in claims.get("contradictions") or []:
                print(f"    - {c['subject']}: {c['claim']} | {c['sentence']}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
