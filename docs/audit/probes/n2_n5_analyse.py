"""Usage: cd services/api && PYTHONPATH=. uv run python ../../docs/audit/probes/n2_n5_analyse.py LOG.jsonl [LOG2.jsonl ...]

Applies the claim check (app/analysis/claims.py) to every recorded AI text and prints the text in full, with the
computed values it talks about, so each finding (and each miss) can be judged by reading. For the "after" logs the
check the API itself returned (`done.check.claims`, `first_check`, `rewrites`) is printed as well.
"""

import json
import sys

from app.analysis.claims import check_claims
from app.analysis.types import AnalysisResult


def computed(rec: dict) -> str:
    r = rec["result"]
    out = []
    for t in r["tables"]:
        if t["name"] == "diagnostics":
            out += [f"{row[0].split(' (')[0]} p={row[3]:.4g} -> {row[4]}" for row in t["rows"]]
        if t["name"] == "hausman":
            out.append(f"Hausman p={t['rows'][0][2]:.3g}")
    pref = r["summary"].get("preferred_model")
    name = f"coefficients_{pref}" if pref else "coefficients"
    coef = next((t for t in r["tables"] if t["name"] == name), None)
    if coef:
        out += [f"{row[0]} coef={row[1]:.4g} p={row[4]:.3g}" for row in coef["rows"]]
    return "; ".join(out)


for path in sys.argv[1:]:
    print(f"=== {path}")
    for line in open(path, encoding="utf-8"):
        rec = json.loads(line)
        r = AnalysisResult.model_validate(rec["result"])
        mine = check_claims(rec["text"], r)
        done = rec.get("done") or {}
        api_claims = (done.get("check") or {}).get("claims")
        first = (done.get("first_check") or {}).get("claims")
        print(f"\n--- {rec['kind']} #{rec['i']} ({rec['secs']} s) error={rec.get('error')}")
        print(f"computed: {computed(rec)}")
        print(f"claim check now: checked={mine.checked} contradictions={len(mine.contradictions)}")
        for c in mine.contradictions:
            print(f"  ! {c['subject']}: {c['claim']} | computed {c['computed']} | «{c['sentence']}»")
        if api_claims is not None:
            print(f"API check: contradictions={len(api_claims['contradictions'])} rewrites={done.get('rewrites')} "
                  f"first_check_contradictions={len(first['contradictions']) if first else None} "
                  f"rewrite_kept={done.get('rewrite_kept')} ok={(done.get('check') or {}).get('ok')}")
        print("text:")
        for t in rec["text"].strip().splitlines():
            print(f"  | {t}")
