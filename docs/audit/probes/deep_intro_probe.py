"""Deep research «Kirish»: how often the written introduction fails the citation check.

Runs only the synthesize(intro) → check → revise (≤ 2 rounds) steps of the deep research graph, with the
real local model, over finished deep research results saved in docs/audit/logs (their real sections and
sources). This isolates the introduction prompt; planning, search and section writing are not repeated.

Usage (from services/api, the stack's Ollama on localhost):
  set -a; . ../../.env; set +a; LLM_OLLAMA_BASE_URL=http://localhost:11434 \
    PYTHONPATH=. uv run python ../../docs/audit/probes/deep_intro_probe.py OUT.jsonl --reps 5
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path

from app.core.config import Settings
from app.llm.complete import complete
from app.llm.runtime import build_runtime
from app.research.deep import prompts as P
from app.research.deep.checks import context_texts, to_sources
from app.research.deep.graph import INTRO_HEADING, Limits, checked, clean_text, is_truncated, problem_count

LOGS = Path(__file__).resolve().parents[1] / "logs"
RESULTS = ["2026-12-20-stage6-deep-rep2-0a9deec.json", "2026-12-20-stage6-deep-rep3-0a9deec.json"]


async def one(runtime, result: dict, limits: Limits) -> dict:
    sources = to_sources(result["sources"])
    contexts = context_texts(result["question"], result["sub_questions"], sources)
    sections = [(p["heading"], p["text"]) for p in result["parts"] if p["kind"] == "section"]
    everything = [s["n"] for s in result["sources"]]
    base = P.synthesis_messages("intro", result["question"], sections, sources)

    async def llm(messages):
        return await complete(
            runtime,
            messages,
            local_only=True,
            sensitive_detected=False,
            max_output_tokens=limits.synthesis_tokens,
        )

    t0 = time.monotonic()
    c = await llm(base)
    part = {"kind": "intro", "heading": INTRO_HEADING, "allowed": everything}
    part["text"] = clean_text(c.text, INTRO_HEADING)
    part["truncated"] = is_truncated(c, limits.synthesis_tokens)
    check = checked(part, len(sources), contexts, sources)
    first = {"text": part["text"], "check": check}
    rounds = []
    for _ in range(limits.max_revisions):
        if check["ok"]:
            break
        found = P.problems(check, everything)
        c = await llm(P.revise_messages(base, part["text"], found))
        candidate = {
            **part,
            "text": clean_text(c.text, INTRO_HEADING),
            "truncated": is_truncated(c, limits.synthesis_tokens),
        }
        new_check = checked(candidate, len(sources), contexts, sources)
        kept = bool(candidate["text"]) and problem_count(new_check) <= problem_count(check)
        rounds.append({"problems": found, "text": candidate["text"], "check": new_check, "kept": kept})
        if kept:
            part, check = candidate, new_check
    return {
        "secs": round(time.monotonic() - t0),
        "first": first,
        "rounds": rounds,
        "final": {"text": part["text"], "check": check},
    }


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--reps", type=int, default=5)
    a = ap.parse_args()
    runtime = build_runtime(Settings())
    limits = Limits()
    results = [(name, json.loads((LOGS / name).read_text())["result"]) for name in RESULTS]
    with open(a.out, "a", encoding="utf-8") as out:
        for rep in range(1, a.reps + 1):
            for name, result in results:
                try:
                    rec = await one(runtime, result, limits)
                    rec["error"] = None
                except Exception as e:  # noqa: BLE001 — a failed call is recorded, the probe goes on
                    rec = {"error": repr(e)}
                rec.update(source=name, rep=rep)
                out.write(json.dumps(rec, ensure_ascii=False) + "\n")
                out.flush()
                f = rec.get("first", {}).get("check", {})
                fin = rec.get("final", {}).get("check", {})
                print(
                    f"[{time.strftime('%H:%M:%S')}] {name[:30]} rep {rep}: {rec.get('secs')}s "
                    f"first_ok={f.get('ok')} uncited={len(f.get('paragraphs_without_citation') or [])} "
                    f"rounds={len(rec.get('rounds', []))} final_ok={fin.get('ok')} error={rec['error']}",
                    flush=True,
                )


if __name__ == "__main__":
    asyncio.run(main())
