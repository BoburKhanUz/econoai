"""P0-2b: UI path «compute panel manually -> AI sharhi» (POST /api/analysis/runs/{id}/interpret), real local model."""

import pathlib
import secrets
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from p0_client import ROOT, C, cli  # noqa: E402

REPEAT = int(sys.argv[1]) if len(sys.argv) > 1 else 2
# "--ui": send an empty question, exactly as the web RunCard «AI sharhi» button does (streamInterpret body {})
QUESTION = "" if "--ui" in sys.argv else "Investitsiyalar hududlar YHMiga qanday bog‘liq? Natijani sharhlang."
PARAMS = {
    "y": "ln_YHM",
    "x": ["ln_Investitsiya", "Mehnat_ulushi"],
    "entity": "Hudud",
    "time": "Yil",
    "model": "compare",
    "time_effects": True,
}  # same settings as the demo guide, scenario 2 step 2
email, pw = f"p0int-{secrets.token_hex(4)}@example.invalid", secrets.token_urlsafe(18)
assert cli("create-user", "--email", email, "--name", "P0", "--password-stdin", stdin=pw + "\n").returncode == 0
c, res = C(), []
try:
    assert c.call("/api/auth/login", "POST", {"email": email, "password": pw})[0] == 200
    s, ds = c.call(
        "/api/datasets?filename=hududlar_panel_2010_2025.xlsx",
        "POST",
        raw=(ROOT / "demo/data/hududlar_panel_2010_2025.xlsx").read_bytes(),
    )
    assert s == 201
    s, run = c.call("/api/analysis/runs", "POST", {"dataset_id": ds["id"], "tool": "panel", "params": PARAMS})
    print(
        f"panel run computed: HTTP {s} hausman_p={run['result']['summary'].get('hausman_p')} "
        f"preferred={run['result']['summary'].get('preferred_model')}",
        flush=True,
    )
    for rep in range(1, REPEAT + 1):
        t0 = time.monotonic()
        events = c.sse(f"/api/analysis/runs/{run['id']}/interpret", {"question": QUESTION})
        done = next((d for e, d in events if e == "done"), None)
        err = next((d for e, d in events if e == "error"), None)
        text = "".join(d.get("text", "") for e, d in events if e == "delta")
        chk = (done or {}).get("check", {})
        verdict = "PASS" if done and not chk.get("unverified") else ("WARN" if done else "FAIL")
        res.append(verdict)
        print(f"  {verdict}  interpret #{rep} {time.monotonic() - t0:4.0f} s  check={chk}  error={err}", flush=True)
        print(f"        sharh: {' '.join(text.split())[:400]}", flush=True)
finally:
    cli("delete-user", "--email", email)
    print(f"temporary user removed; RESULT: {res}", flush=True)
