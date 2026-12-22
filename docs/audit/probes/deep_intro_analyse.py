"""Summary of deep_intro_probe.py runs: check pass rates and the intro's structure sentence.

Usage:
  python3 docs/audit/probes/deep_intro_analyse.py \
    docs/audit/logs/2026-12-22-deep-intro-{baseline,after,after2}.jsonl
"""

import json
import re
import sys

STRUCTURE = re.compile(r"(Ushbu|Mazkur|Bu) (hisobot|tadqiqot)")

for path in sys.argv[1:]:
    rs = [json.loads(line) for line in open(path, encoding="utf-8")]
    rs = [r for r in rs if not r.get("error")]
    first = sum(r["first"]["check"]["ok"] for r in rs)
    final = sum(r["final"]["check"]["ok"] for r in rs)
    rewrites = sum(len(r["rounds"]) for r in rs)
    paras = [len([p for p in r["final"]["text"].split("\n\n") if p.strip()]) for r in rs]
    words = [len(r["final"]["text"].split()) for r in rs]
    struct = cited = present = 0
    for r in rs:
        hit = False
        for s in re.split(r"(?<=[.!?])\s+", r["final"]["text"]):
            if STRUCTURE.search(s):
                struct, hit = struct + 1, True
                cited += bool(re.search(r"\[\d", s))
        present += hit
    print(path)
    print(f"  runs {len(rs)}: first draft ok {first}, final ok {final}, rewrites {rewrites}")
    print(f"  paragraphs {paras}, words {min(words)}–{max(words)}")
    print(f"  structure sentence in {present} texts; {struct} sentences, {cited} with their own [n]")
    for r in rs:
        for stage in ("first", "final"):
            c = r[stage]["check"]
            if not c["ok"]:
                uncited = c["paragraphs_without_citation"]
                print(f"  FAIL {r['source'][:35]} rep {r['rep']} {stage}: uncited={uncited}")
