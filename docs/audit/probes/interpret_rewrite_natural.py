"""Real-model probe: N interpretations of the demo panel run; draft (first_check) vs final check (N-3)."""
import json, secrets, sys, time
sys.argv = ["demo_scenarios.py", "--base", "http://localhost:3000", "--expect-llm"]
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3] / "scripts"))
import demo_scenarios as d

N = int(__import__("os").environ.get("N", "10"))
out = open(__import__("os").environ["OUT"], "w")
email = f"probe-{secrets.token_hex(4)}@example.invalid"
pw = secrets.token_urlsafe(18)
r = d.compose_cli("create-user", "--email", email, "--name", "Probe", "--password-stdin", stdin=pw + "\n")
assert r.returncode == 0, r.stderr
c = d.Client("http://localhost:3000")
ds = None
try:
    assert c.call("/api/auth/login", "POST", {"email": email, "password": pw})[0] == 200
    st, ds, _ = c.call(f"/api/datasets?filename={d.PANEL.name}", "POST", raw=d.PANEL.read_bytes())
    params = {"y": "ln_YHM", "x": ["ln_Investitsiya", "Mehnat_ulushi"], "entity": "Hudud", "time": "Yil",
              "model": "compare", "time_effects": True}
    q = "Investitsiyalar hududlar YHMiga qanday bog‘liq? Natijani sharhlang."
    run_id = None
    for i in range(1, N + 1):
        t0 = time.monotonic()
        if run_id is None:
            events = c.sse("/api/analysis/ask", {"dataset_id": ds["id"], "question": q, "tool": "panel", "params": params})
            run_id = events[2][1]["run"]["id"]
        else:
            events = c.sse(f"/api/analysis/runs/{run_id}/interpret", {})
        kinds = [e for e, _ in events]
        cut = kinds.index("rewrite") if "rewrite" in kinds else len(kinds)
        draft = "".join(x.get("text", "") for e, x in events[:cut] if e == "delta")
        done = events[-1][1] if kinds[-1] == "done" else {}
        rec = {
            "i": i, "seconds": round(time.monotonic() - t0, 1), "last": kinds[-1],
            "rewrites": done.get("rewrites"), "rewrite_kept": done.get("rewrite_kept"),
            "rewrite_error": done.get("rewrite_error"),
            "problems": next((x["problems"] for e, x in events if e == "rewrite"), None),
            "first_check": done.get("first_check"), "check": done.get("check"),
            "draft": draft, "text": done.get("text"),
            "error": events[-1][1] if kinds[-1] == "error" else None,
        }
        out.write(json.dumps(rec, ensure_ascii=False) + "\n"); out.flush()
        fc = rec["first_check"] or rec["check"] or {}
        ck = rec["check"] or {}
        n = lambda k: (len(k.get("unverified") or []), len((k.get("claims") or {}).get("contradictions") or []))
        print(f"{i}: {rec['seconds']} s last={rec['last']} draft(unverified,contra)={n(fc)} final={n(ck)} "
              f"rewrites={rec['rewrites']} kept={rec['rewrite_kept']} err={rec['rewrite_error']}", flush=True)
finally:
    if ds:
        c.call(f"/api/datasets/{ds['id']}", "DELETE")
    d.compose_cli("delete-user", "--email", email)
