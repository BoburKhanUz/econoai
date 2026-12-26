"""Real-model probe of the AI interpretation for the FEVD, Engle–Granger and DiD tools (2026-12-26).

In-process (planner → computation → interpretation → claim/number checks → one rewrite), nothing mocked: the
plan and the text come from the configured model, the numbers from the analysis tools. Datasets (the same as
the 2026-12-25 planner check of the tools branch):
- macro: statsmodels macrodata (public, US), annual means of quarterly levels, logs;
- did: synthetic panel, 20 regions × 2010–2021, policy from 2015 in 8 regions (seed 5) — test data only;
- did_pretrend: the same design with an extra pre-policy trend in the treated regions (seed 7), so that the
  pre-trend test rejects — test data only.

Run from services/api (env: DATABASE_URL of a scratch database, LLM_OLLAMA_*, STORAGE_DIR):
    PYTHONPATH=. uv run python ../../docs/audit/probes/claims_new_tools_probe.py --out <dir> --label after \
        [--cases fevd1,fevd2,eg1,eg2,did1,did2,did_pre]
Each run is written as JSON (<label>-<case>.json): plan, full result, first text, rewrite problems, final
text and check.
"""

import argparse
import asyncio
import json
import time
import uuid
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

CASES = {
    "fevd1": (
        "macro",
        "YaIM prognoz xatosi dispersiyasining qancha qismi investitsiya va iste’mol zarbalari bilan "
        "tushuntiriladi?",
    ),
    "fevd2": (
        "macro",
        "Investitsiya zarbalari YaIM o‘zgarishining necha foizini tushuntiradi? Dispersiya "
        "dekompozitsiyasini hisoblang.",
    ),
    "eg1": ("macro", "ln_istemol va ln_yaim o‘rtasida Engle–Granger usulida kointegratsiya bormi?"),
    "eg2": (
        "macro",
        "Iste’mol va YaIM uzoq muddatda birga harakatlanadimi? Ikki qator uchun kointegratsiyani tekshiring.",
    ),
    "did1": (
        "did",
        "2015 yilda tajriba hududlarida boshlangan islohot bandlikka qanday ta’sir qildi? Farqlar "
        "farqi usulida baholang.",
    ),
    "did2": (
        "did",
        "Islohotdan keyin tajriba guruhidagi hududlarda bandlik nazorat guruhiga nisbatan oshdimi?",
    ),
    "did_pre": (
        "did_pretrend",
        "2015 yilda tajriba hududlarida boshlangan islohot bandlikka qanday ta’sir "
        "qildi? Farqlar farqi usulida baholang va parallel trendlar shartini tekshiring.",
    ),
}


def macro_frame() -> pd.DataFrame:
    m = sm.datasets.macrodata.load_pandas().data
    a = m.groupby("year")[["realgdp", "realcons", "realinv"]].mean()
    return pd.DataFrame(
        {
            "yil": a.index.astype(int),
            "ln_yaim": np.log(a["realgdp"]).to_numpy(),
            "ln_istemol": np.log(a["realcons"]).to_numpy(),
            "ln_investitsiya": np.log(a["realinv"]).to_numpy(),
        }
    )


def did_frame(seed: int = 5, pre_slope: float = 0.0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(20):
        treated = int(i < 8)
        a = rng.normal(0, 1.5)
        for t in range(2010, 2022):
            post = int(t >= 2015)
            inv = rng.normal(10, 2)
            y = 50 + a + 0.4 * (t - 2010) + 0.3 * inv + 2.0 * treated * post + rng.normal(scale=0.8)
            y += pre_slope * treated * min(t - 2010, 5)  # extra treated trend up to the policy year
            rows.append(
                {
                    "hudud": f"Hudud_{i:02d}",
                    "yil": t,
                    "tajriba": treated,
                    "keyin": post,
                    "investitsiya": inv,
                    "bandlik": y,
                }
            )
    return pd.DataFrame(rows)


FRAMES = {
    "macro": (macro_frame, "AQSh makro (statsmodels macrodata, yillik o‘rtacha, log)"),
    "did": (did_frame, "Sinov: sintetik panel (namuna, faqat test)"),
    "did_pretrend": (
        lambda: did_frame(7, 0.6),
        "Sinov: sintetik panel, oldingi trend bilan (namuna, faqat test)",
    ),
}


def parse_sse(chunks: list[str]) -> list[tuple[str, dict]]:
    out = []
    for block in "".join(chunks).split("\n\n"):
        ev, data = None, None
        for line in block.splitlines():
            if line.startswith("event: "):
                ev = line[7:]
            elif line.startswith("data: "):
                data = json.loads(line[6:])
        if ev:
            out.append((ev, data))
    return out


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--cases", default="fevd1,fevd2,eg1,eg2,did1,did2")
    args = ap.parse_args()
    from alembic import command
    from alembic.config import Config

    from app.analysis import assistant
    from app.auth.service import create_user
    from app.datasets.parsing import parse_table
    from app.datasets.service import save_frame
    from app.db.session import get_sessionmaker
    from app.llm.runtime import get_llm_runtime

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    cases = [c for c in args.cases.split(",") if c]
    command.upgrade(Config("alembic.ini"), "head")
    runtime = get_llm_runtime()
    with get_sessionmaker()() as db:
        user = create_user(db, f"probe-{uuid.uuid4().hex[:8]}@example.invalid", "Sinov-parol-12345")
        ids = {}
        for key in dict.fromkeys(CASES[c][0] for c in cases):
            make, title = FRAMES[key]
            parsed = parse_table(make().to_csv(index=False).encode(), f"{key}.csv")
            ids[key] = save_frame(db, user.id, parsed, title=title, source="upload").id
        uid = user.id
    for case in cases:
        key, question = CASES[case]
        started = time.monotonic()
        with get_sessionmaker()() as db:
            p = assistant.prepare(db, uid, ids[key], question, None, None)
        chunks = []
        try:
            async for ev in assistant.stream_ask(p, runtime):
                chunks.append(ev)
        except Exception as e:  # record and go on
            chunks.append(f"event: exception\ndata: {json.dumps({'error': repr(e)})}\n\n")
        events = parse_sse(chunks)
        rec: dict = {"case": case, "question": question}
        deltas: list[str] = []
        for ev, data in events:
            if ev == "plan":
                rec["plan"] = data
            elif ev == "result":
                rec["result"] = data["run"]["result"]
            elif ev == "rewrite":
                rec["rewrite_problems"] = data["problems"]
                rec["first_text"] = "".join(deltas)
                deltas = []
            elif ev == "delta":
                deltas.append(data["text"])
            elif ev == "done":
                rec["done"] = data
            elif ev in ("error", "exception"):
                rec.setdefault("errors", []).append(data)
        rec["seconds"] = round(time.monotonic() - started, 1)
        (out / f"{args.label}-{case}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2))
        done = rec.get("done") or {}
        check = done.get("check") or {}
        first = done.get("first_check") or {}
        print(
            f"[{args.label} {case}] {rec['seconds']} s tool={(rec.get('plan') or {}).get('tool')} "
            f"rewrites={done.get('rewrites')} kept={done.get('rewrite_kept')} "
            f"first: unverified={first.get('unverified')} "
            f"contradictions={len((first.get('claims') or {}).get('contradictions') or [])} | "
            f"final: unverified={check.get('unverified')} "
            f"contradictions={len((check.get('claims') or {}).get('contradictions') or [])} "
            f"errors={rec.get('errors')}",
            flush=True,
        )
        for c in (first.get("claims") or {}).get("contradictions") or []:
            print(f"    first - {c['subject']}: {c['claim']} | {c['sentence']}", flush=True)
        for c in (check.get("claims") or {}).get("contradictions") or []:
            print(f"    final - {c['subject']}: {c['claim']} | {c['sentence']}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
