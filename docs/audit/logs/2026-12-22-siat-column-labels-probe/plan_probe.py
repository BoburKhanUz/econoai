"""Real-model probe: which y/x the AI planner picks on the SIAT dataset (siat_1299 = GRP, siat_1326 = investments).
Usage: python3 plan_probe.py <label> <repeats> [--full]  (reads the session cookie from E2E_STORAGE_STATE; stops after the plan
unless --full, which also streams the interpretation)."""

import json
import os
import sys
import urllib.request

BASE = "http://localhost:3000"
STATE = os.environ["E2E_STORAGE_STATE"]  # Playwright storage state of a logged-in user
QUESTIONS = [
    ("inv->grp", "Asosiy kapitalga investitsiyalar hududlarda yalpi hududiy mahsulotga qanday ta’sir qiladi? "
     "Regressiya bilan baholang.", "siat_1299", "siat_1326"),
    ("grp->inv", "Yalpi hududiy mahsulot hajmi hududlarda asosiy kapitalga investitsiyalar hajmiga qanday "
     "ta’sir qiladi? Regressiya bilan baholang.", "siat_1326", "siat_1299"),
]
label, repeats, full = sys.argv[1], int(sys.argv[2]), "--full" in sys.argv
cookie = "; ".join(f"{c['name']}={c['value']}" for c in json.load(open(STATE))["cookies"])
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def req(path, body=None):
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body else None,
                               headers={"Cookie": cookie, "Content-Type": "application/json"})
    return opener.open(r, timeout=1800)


datasets = json.load(req("/api/datasets"))
datasets = datasets if isinstance(datasets, list) else datasets.get("items", [])
ds = next(d for d in datasets if d.get("source") == "siat" and "1299" in d["title"] and "1326" in d["title"])
out = []
for key, q, want_y, want_x in QUESTIONS:
    for i in range(repeats):
        resp = req("/api/analysis/ask", {"dataset_id": ds["id"], "question": q})
        event, plan, text, check, error = None, None, [], None, None
        for raw in resp:
            line = raw.decode().rstrip("\n")
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:])
                if event == "plan":
                    plan = data
                    if not full:
                        break
                elif event == "delta":
                    text.append(data["text"])
                elif event == "done":
                    check = data.get("check")
                elif event == "error":
                    error = data
                    break
        resp.close()
        p = (plan or {}).get("params") or {}
        x = p.get("x")
        x = x[0] if isinstance(x, list) and x else x
        row = {"label": label, "question": key, "i": i + 1, "tool": (plan or {}).get("tool"), "y": p.get("y"),
               "x": x, "correct": p.get("y") == want_y and x == want_x,
               "error": (error or {}).get("code"), "reason": (plan or {}).get("reason")}
        if full:
            row["interpretation"] = "".join(text)
            row["unverified"] = (check or {}).get("unverified")
        out.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
ok = sum(r["correct"] for r in out)
print(f"SUMMARY {label}: {ok}/{len(out)} plans with the intended y/x")
