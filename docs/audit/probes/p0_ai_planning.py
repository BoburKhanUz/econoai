"""P0-2: AI tool planning (no explicit tool) with the real local model, against the running compose stack.

Acceptance criteria were fixed before the run (see QUESTIONS). Demo data: SIAT (CC BY 4.0). Temporary user removed.
Usage (stack running, see docs/user-guide/namoyish-noutbuk.md): python3 docs/audit/probes/p0_ai_planning.py [repeat]
"""

import json
import pathlib
import secrets
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from p0_client import FILES, QUESTIONS, ROOT, C, cli  # noqa: E402

REPEAT = int(sys.argv[1]) if len(sys.argv) > 1 else 3
email, pw = f"p0plan-{secrets.token_hex(4)}@example.invalid", secrets.token_urlsafe(18)
assert cli("create-user", "--email", email, "--name", "P0", "--password-stdin", stdin=pw + "\n").returncode == 0
c = C()
counts = {"PASS": 0, "WARN": 0, "FAIL": 0}
try:
    assert c.call("/api/auth/login", "POST", {"email": email, "password": pw})[0] == 200
    ds = {}
    for k, f in FILES.items():
        s, d = c.call(f"/api/datasets?filename={f}", "POST", raw=(ROOT / "demo/data" / f).read_bytes())
        assert s == 201, (s, d)
        ds[k] = d["id"]
    for rep in range(1, REPEAT + 1):
        print(f"=== Takrorlash {rep}/{REPEAT} ===", flush=True)
        for qi, (dk, q, expected, alt) in enumerate(QUESTIONS, 1):
            t0 = time.monotonic()
            events = c.sse("/api/analysis/ask", {"dataset_id": ds[dk], "question": q})
            dt = time.monotonic() - t0
            kinds = [e for e, _ in events]
            plan = next((d for e, d in events if e == "plan"), None)
            err = next((d for e, d in events if e == "error"), None)
            done = next((d for e, d in events if e == "done"), None)
            tool = plan.get("tool") if plan else "—"
            unverified = (done or {}).get("check", {}).get("unverified")
            if expected == {None}:
                ok = plan is not None and tool is None and err and err.get("code") == "not_applicable"
                verdict = "PASS" if ok else "FAIL"
            elif plan is None or tool not in expected | alt or "result" not in kinds:
                verdict = "FAIL"
            elif tool in alt or unverified or done is None:
                verdict = "WARN"
            else:
                verdict = "PASS"
            counts[verdict] += 1
            params = json.dumps(plan.get("params") if plan else None, ensure_ascii=False)
            keys = ("attempts", "column_corrections", "adjustments", "model", "reason")
            extra = {k: plan.get(k) for k in keys if plan and plan.get(k)}
            print(
                f"  {verdict}  Q{qi} [{dk}] {dt:5.0f} s  tool={tool} expected={sorted(map(str, expected))} "
                f"params={params} {json.dumps(extra, ensure_ascii=False)}",
                flush=True,
            )
            if err:
                print(f"        error: {err.get('code')}: {err.get('message')}", flush=True)
            if done is not None:
                text = "".join(d.get("text", "") for e, d in events if e == "delta")
                print(
                    f"        number check: {done.get('check')}  model={done.get('llm', {}).get('model')}", flush=True
                )
                print(f"        sharh: {' '.join(text.split())[:300]}", flush=True)
finally:
    cli("delete-user", "--email", email)
    print(
        f"temporary user removed; RESULT: PASS={counts['PASS']} WARN={counts['WARN']} FAIL={counts['FAIL']}", flush=True
    )
