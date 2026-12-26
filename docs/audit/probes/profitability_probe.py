"""Real-model probe of the profitability tool (2026-12-26): planner choice, computation, AI interpretation.

In-process (planner → computation → interpretation → claim/number checks → one rewrite), nothing mocked: the
plan and the text come from the configured model, the numbers from `app/analysis/profitability.py`.

Dataset: a farm built for this probe — TEST DATA ONLY, not a real farm (rule 6). Four crops × 2021–2024,
amounts in thousand so‘m, deterministic (no random numbers): cotton turns loss-making in 2023–2024, vegetables
have the highest margin, rent is the fixed cost.

Run from services/api (env: DATABASE_URL of a scratch database, LLM_OLLAMA_*, STORAGE_DIR):
    PYTHONPATH=. uv run python ../../docs/audit/probes/profitability_probe.py --out <dir> --label a \
        [--cases p1,p2]
Each run is written as JSON (<label>-<case>.json): plan, full result, first text, rewrite problems, final
text and check.
"""

import argparse
import asyncio
import json
import time
import uuid
from pathlib import Path

import pandas as pd

CASES = {
    "p1": ("farm", "Xo‘jaligimning foydasi va rentabelligi qanday? Qaysi ekin zarar ko‘ryapti?"),
    "p2": (
        "farm",
        "Har bir ekin bo‘yicha 1 gektar hisobiga foyda va xarajatlar tarkibini hisoblang. Xo‘jalikni "
        "rivojlantirish uchun nimalarga e’tibor berish kerak?",
    ),
    "p3": (
        "farm",
        "Ekinlar bo‘yicha zararsizlik nuqtasi qancha? Ijara — doimiy xarajat, qolganlari o‘zgaruvchan.",
    ),
    "p4": (
        "farm",
        "Yillar bo‘yicha xo‘jalik foydasi qanday o‘zgargan, xarajatlar daromaddan tezroq o‘syaptimi?",
    ),
}

# crop: (area ha, yield t/ha by year, price thousand so‘m/t by year, cost per ha by item and year)
CROPS = {
    "bug‘doy": (40, [5.0, 5.2, 4.8, 5.3], [3000, 3200, 3500, 3600], [11000, 11800, 12600, 13200]),
    "paxta": (30, [3.0, 2.9, 2.7, 2.6], [7000, 7300, 7400, 7500], [18000, 19000, 20000, 20800]),
    "sabzavot": (10, [25.0, 26.0, 24.0, 27.0], [1800, 1900, 2100, 2200], [28000, 30000, 32500, 34000]),
    "bog‘": (15, [8.0, 9.0, 7.5, 9.5], [4000, 4200, 4500, 4600], [20000, 21500, 23000, 24500]),
}
SHARES = {"urug": 0.12, "ogit": 0.28, "yoqilgi": 0.18, "ish_haqi": 0.30}  # of the variable cost per ha
RENT_PER_HA = 1200  # thousand so‘m per ha and year: the fixed cost


def farm_frame() -> pd.DataFrame:
    rows = []
    for crop, (area, yields, prices, cost_ha) in CROPS.items():
        for i, year in enumerate(range(2021, 2025)):
            output = round(area * yields[i], 1)
            row = {
                "yil": year,
                "ekin": crop,
                "maydon_ga": area,
                "hosil_t": output,
                "tushum": output * prices[i],
            }
            variable = area * cost_ha[i]
            for item, share in SHARES.items():
                row[item] = round(variable * share / sum(SHARES.values()))
            row["ijara"] = area * RENT_PER_HA
            rows.append(row)
    return pd.DataFrame(rows)


FRAMES = {"farm": (farm_frame, "Sinov: xo‘jalik daromad va xarajatlari, ming so‘m (namuna, faqat test)")}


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
    ap.add_argument("--cases", default="p1,p2,p3,p4")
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
