"""Real-model check of the rewrite step (N-3 for the interpretation), with a constructed draft.

Draft = a real gemma4:e4b interpretation of the demo panel run (CPU probe, passed the check) in which the
correct sentence about Mehnat_ulushi is replaced (MODE=replace) by the contradicting sentence from the RTX 3060
run (2026-12-23, 1st repetition), verbatim; MODE=append appends it instead. The rewrite
request is built by the same functions as app/analysis/assistant.py and sent to the real model K times.
Run from services/api: PYTHONPATH=. DRAFT_FROM=<natural jsonl> OUT=<out.jsonl> uv run python ../../docs/audit/probes/interpret_rewrite_forced.py
"""
import asyncio, json, os, secrets, sys
sys.argv = ["demo_scenarios.py", "--base", "http://localhost:3000"]
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3] / "scripts"))
import demo_scenarios as d

from app.analysis.assistant import _as_review_check, _problems_of, _relay, interpret_messages
from app.analysis.claims import check_claims
from app.analysis.numbers import check_numbers
from app.analysis.types import AnalysisResult, result_numbers
from app.core.config import Settings
from app.llm.router import plan_route
from app.llm.runtime import build_runtime
from app.llm.types import ChatChunk
from app.research.rewrite import problems, rewrite_messages, strip_preamble

K = int(os.environ.get("K", "5"))
RTX = "Mehnat ulushi (Mehnat_ulushi) ning koeffitsienti 0.034 bo'lib, bu ham ijobiy ta'sirni ko'rsatadi."
Q = "Investitsiyalar hududlar YHMiga qanday bog‘liq? Natijani sharhlang."
PARAMS = {"y": "ln_YHM", "x": ["ln_Investitsiya", "Mehnat_ulushi"], "entity": "Hudud", "time": "Yil",
          "model": "compare", "time_effects": True}

base_draft = json.loads(open(os.environ["DRAFT_FROM"]).readline())["text"]
CORRECT = "Mehnat ulushi (Mehnat_ulushi) ning koeffitsienti 0.034 bo'lib, u ham 5% darajada ahamiyatli emas."
MODE = os.environ.get("MODE", "replace")
assert MODE == "append" or CORRECT in base_draft, "the correct sentence to replace is not in the base draft"
draft = base_draft.replace(CORRECT, RTX) if MODE == "replace" else base_draft.rstrip() + "\n\n" + RTX

email, pw = f"probe-{secrets.token_hex(4)}@example.invalid", secrets.token_urlsafe(18)
assert d.compose_cli("create-user", "--email", email, "--name", "Probe", "--password-stdin", stdin=pw + "\n").returncode == 0
c = d.Client("http://localhost:3000")
ds = None
try:
    assert c.call("/api/auth/login", "POST", {"email": email, "password": pw})[0] == 200
    _, ds, _ = c.call(f"/api/datasets?filename={d.PANEL.name}", "POST", raw=d.PANEL.read_bytes())
    st, run, _ = c.call("/api/analysis/runs", "POST", {"dataset_id": ds["id"], "tool": "panel", "params": PARAMS})
    assert st == 201, (st, run)
finally:
    if ds:
        c.call(f"/api/datasets/{ds['id']}", "DELETE")
    d.compose_cli("delete-user", "--email", email)

r = AnalysisResult.model_validate(run["result"])
def check_of(t):
    return {**check_numbers(t, result_numbers(r), [Q]).as_dict(), "claims": check_claims(t, r).as_dict()}

settings = Settings(_env_file=None, llm_ollama_base_url="http://localhost:11434", llm_ollama_model="gemma4:e4b",
                    llm_read_timeout_seconds=900)
runtime = build_runtime(settings)
plan = plan_route(runtime.providers, runtime.settings, runtime.book, conversation_local_only=True,
                  sensitive_detected=False)
messages = interpret_messages(Q, "panel", PARAMS, r, {})
first = check_of(draft)
found = problems(_as_review_check(first), 0)
print("draft problems:", _problems_of(first), json.dumps(found, ensure_ascii=False), flush=True)
out = open(os.environ["OUT"], "w")

async def one():
    parts = []
    async for item in _relay(plan, rewrite_messages(messages, draft, found), runtime):
        if isinstance(item, ChatChunk) and item.text:
            parts.append(item.text)
        elif not isinstance(item, (str, ChatChunk)) and item.__class__.__name__ != "Started":
            return None, repr(item)
    return strip_preamble("".join(parts)), None

for i in range(1, K + 1):
    import time; t0 = time.monotonic()
    text, err = asyncio.run(one())
    ck = check_of(text) if text else None
    kept = ck is not None and text.strip() and _problems_of(ck) <= _problems_of(first)
    rec = {"i": i, "seconds": round(time.monotonic() - t0, 1), "error": err, "kept": bool(kept),
           "problems_after": _problems_of(ck) if ck else None, "check": ck, "text": text,
           "rtx_sentence_still_there": bool(text) and RTX in text}
    out.write(json.dumps(rec, ensure_ascii=False) + "\n"); out.flush()
    print(f"{i}: {rec['seconds']} s problems {_problems_of(first)} -> {rec['problems_after']} kept={rec['kept']} "
          f"contra={[x['subject'] for x in (ck or {}).get('claims', {}).get('contradictions', [])]} "
          f"unverified={(ck or {}).get('unverified')} err={err}", flush=True)
json.dump({"draft": draft, "first_check": first, "problems": found}, open(os.environ["OUT"] + ".draft.json", "w"),
          ensure_ascii=False, indent=1)
