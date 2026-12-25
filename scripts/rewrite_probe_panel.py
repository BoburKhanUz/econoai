"""Real-model check of the one automatic rewrite on the demo panel sentence that survived it (12-24 demo).

Draft = a real CPU interpretation of the demo panel (docs/audit/logs/2026-12-23-interpret-rewrite/
natural-cpu-x10.jsonl, run 1, passed the check) whose conclusion sentence is replaced by the sentence the
2026-12-24 demo run kept after its rewrite: «Xulosa qilib aytganda, tanlangan model asosida, Investitsiyalar
YHMga ijobiy bog'liqlikni ko'rsatadi.» (ln_Investitsiya p = 0.07385). The panel result is computed here from
demo/data with the demo parameters; the rewrite request is built by the importable app code (run once with
the old code on PYTHONPATH and once with the new) and sent K times to the configured model.

From services/api: K=3 OUT=<file.jsonl> uv run python ../../scripts/rewrite_probe_panel.py
"""

import asyncio
import json
import os
import time
from pathlib import Path

from app.analysis.assistant import _as_review_check, _problems_of, _relay, interpret_messages
from app.analysis.claims import check_claims
from app.analysis.numbers import check_numbers
from app.analysis.tools import run_tool
from app.analysis.types import result_numbers
from app.core.config import get_settings
from app.datasets.parsing import parse_table
from app.llm.router import plan_route
from app.llm.runtime import build_runtime
from app.llm.types import ChatChunk
from app.research.rewrite import problems, rewrite_messages, strip_preamble

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "demo/data/hududlar_panel_2010_2025.xlsx"
NATURAL = ROOT / "docs/audit/logs/2026-12-23-interpret-rewrite/natural-cpu-x10.jsonl"
Q = "Investitsiyalar hududlar YHMiga qanday bog‘liq? Natijani sharhlang."
PARAMS = {
    "y": "ln_YHM",
    "x": ["ln_Investitsiya", "Mehnat_ulushi"],
    "entity": "Hudud",
    "time": "Yil",
    "model": "compare",
    "time_effects": True,
}
DEMO = "Xulosa qilib aytganda, tanlangan model asosida, Investitsiyalar YHMga ijobiy bog'liqlikni ko'rsatadi."
CONCLUSION = (
    "Bu natijalar shuni ko'rsatadiki, ushbu tadqiqot natijalariga ko'ra, investitsiyalardagi va mehnat "
    "ulushidagi o'zgarishlar hududlarning YHMiga statistik jihatdan sezilarli ta'sir ko'rsatmaydi."
)


def main() -> None:
    k, out_path = int(os.environ.get("K", "3")), os.environ["OUT"]
    base = json.loads(NATURAL.open().readline())["text"]
    assert CONCLUSION in base, "the conclusion sentence to replace is not in the base draft"
    draft = base.replace(CONCLUSION, DEMO)
    frame = parse_table(PANEL.read_bytes(), PANEL.name).frame
    r = run_tool("panel", frame, PARAMS)

    def check_of(t: str) -> dict:
        return {**check_numbers(t, result_numbers(r), [Q]).as_dict(), "claims": check_claims(t, r).as_dict()}

    runtime = build_runtime(get_settings())
    plan = plan_route(
        runtime.providers,
        runtime.settings,
        runtime.book,
        conversation_local_only=True,
        sensitive_detected=False,
    )
    messages = interpret_messages(Q, "panel", PARAMS, r, {})
    first = check_of(draft)
    found = problems(_as_review_check(first), 0)
    print("draft problems:", _problems_of(first), json.dumps(found, ensure_ascii=False), flush=True)
    with open(out_path + ".draft.json", "w") as f:
        json.dump({"draft": draft, "first_check": first, "problems": found}, f, ensure_ascii=False, indent=1)

    async def one() -> tuple[str | None, str | None]:
        parts: list[str] = []
        async for item in _relay(plan, rewrite_messages(messages, draft, found), runtime):
            if isinstance(item, ChatChunk) and item.text:
                parts.append(item.text)
            elif not isinstance(item, str | ChatChunk) and item.__class__.__name__ != "Started":
                return None, repr(item)
        return strip_preamble("".join(parts)), None

    with open(out_path, "w") as out:
        for i in range(1, k + 1):
            t0 = time.monotonic()
            text, err = asyncio.run(one())
            ck = check_of(text) if text else None
            kept = bool(ck is not None and text.strip() and _problems_of(ck) <= _problems_of(first))
            rec = {
                "i": i,
                "seconds": round(time.monotonic() - t0, 1),
                "error": err,
                "kept": kept,
                "problems_after": _problems_of(ck) if ck else None,
                "demo_sentence_still_there": bool(text) and DEMO in text,
                "check": ck,
                "text": text,
            }
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()
            contra = [
                (x["subject"], x["claim"]) for x in (ck or {}).get("claims", {}).get("contradictions", [])
            ]
            print(
                f"{i}: {rec['seconds']} s problems {_problems_of(first)} -> {rec['problems_after']} "
                f"kept={kept} "
                f"demo_sentence={rec['demo_sentence_still_there']} contra={contra} "
                f"unverified={(ck or {}).get('unverified')} err={err}",
                flush=True,
            )


if __name__ == "__main__":
    main()
