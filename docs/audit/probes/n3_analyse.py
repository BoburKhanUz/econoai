"""Usage: python3 docs/audit/probes/n3_analyse.py RUNS.jsonl [RUNS2.jsonl ...]

Tallies the N-3 probe output (n3_citation_warn.py): per label and kind, how many runs ended with
`check.ok == false` (the demo's WARN), the same for the first draft when the API reports it, the rewrites and
their outcome, and the reasons (uncited paragraphs, invalid markers, unverified numbers). Every flagged text's
reasons are printed in full so they can be reviewed by hand. Nothing is re-checked or re-judged here.
"""

import json
import sys
from collections import defaultdict


def reasons(c):
    c = c or {}
    out = []
    if c.get("no_citations"):
        out.append("no citations")
    out += [f"invalid {m}" for m in c.get("invalid_markers") or []]
    out += [f"uncited «{p}»" for p in c.get("paragraphs_without_citation") or []]
    out += [f"number {n}" for n in (c.get("numbers") or {}).get("unverified") or []]
    return out


rows = [json.loads(line) for path in sys.argv[1:] for line in open(path, encoding="utf-8") if line.strip()]
groups = defaultdict(list)
for r in rows:
    groups[(r["label"], r["kind"])].append(r)

print("| label | kind | runs | errors | WARN (final) | first draft failed | rewrites kept/dropped/failed | median s |")
print("|---|---|---|---|---|---|---|---|")
for (label, kind), rs in sorted(groups.items()):
    done = [r for r in rs if r["check"] is not None]
    warn = [r for r in done if not r["check"].get("ok")]
    first_failed = [r for r in done if (r.get("first_check") or r["check"]).get("ok") is False]
    rewritten = [r for r in done if r.get("rewrites")]
    kept = sum(1 for r in rewritten if r.get("rewrite_kept"))
    failed = sum(1 for r in rewritten if r.get("rewrite_error"))
    secs = sorted(r["seconds"] for r in rs)
    median = secs[len(secs) // 2] if secs else "-"
    print(f"| {label} | {kind} | {len(rs)} | {len(rs) - len(done)} | {len(warn)}/{len(done)} | "
          f"{len(first_failed)}/{len(done)} | {kept}/{len(rewritten) - kept - failed}/{failed} | {median} |")

print()
for (label, kind), rs in sorted(groups.items()):
    for r in rs:
        first, final = r.get("first_check"), r["check"]
        if r["check"] is None:
            print(f"{label} {kind} {r['i']}: ERROR {r.get('error')}")
            continue
        if first:
            outcome = r.get("rewrite_error") or ("kept" if r.get("rewrite_kept") else "dropped (more problems)")
            print(f"{label} {kind} {r['i']}: first draft: {'; '.join(reasons(first))} -> rewrite {outcome}")
        if not final.get("ok"):
            print(f"{label} {kind} {r['i']}: FINAL WARN: {'; '.join(reasons(final))}")
        elif first:
            print(f"{label} {kind} {r['i']}: final ok after rewrite")
