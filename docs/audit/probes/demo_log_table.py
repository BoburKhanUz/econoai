#!/usr/bin/env python3
"""Count PASS / WARN / FAIL per scenario and repetition in a demo_scenarios.py log (stdlib only).

Usage: python3 docs/audit/probes/demo_log_table.py LOG [LOG ...]

Sections: "Kirish" (login line), "Senariy N — ..." headers, "Tozalash" (the cleanup line). The counts are taken
from the log lines as printed by scripts/demo_scenarios.py; nothing is re-judged here.
"""

import re
import sys

SECTIONS = ["Kirish", "1 — Tadqiqotchi", "2 — Iqtisodchi", "3 — Hisobot", "4 — Tadqiqot yordamchisi", "Tozalash"]


def table(path: str) -> str:
    reps: list[dict] = []
    times: list[str] = []
    cur = None
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if m := re.match(r"=== Takrorlash (\d+)/", line):
            reps.append({s: [0, 0, 0] for s in SECTIONS})
            cur = "Kirish"
            continue
        if m := re.match(r"=== \d+/\d+ passed in (\d+) s", line):
            times.append(m.group(1) + " s")
            continue
        if not reps:
            continue
        if m := re.match(r"Senariy (\d) — (.+)", line):
            cur = f"{m.group(1)} — {m.group(2).strip()}"
            continue
        m = re.match(r"\s+(PASS|WARN|FAIL)\s+(.*)", line)
        if not m:
            continue
        sec = "Tozalash" if "uploads and temporary user removed" in m.group(2) else cur
        reps[-1].setdefault(sec, [0, 0, 0])[("PASS", "WARN", "FAIL").index(m.group(1))] += 1
    head = "| Ssenariy | " + " | ".join(f"{i + 1}-urinish" for i in range(len(reps))) + " |"
    out = [head, "|---" * (len(reps) + 1) + "|"]
    for s in SECTIONS:
        out.append(f"| {s} | " + " | ".join(" / ".join(map(str, r.get(s, [0, 0, 0]))) for r in reps) + " |")
    total = [[sum(r[s][k] for s in r) for k in range(3)] for r in reps]
    out.append("| **Jami** | " + " | ".join(" / ".join(map(str, t)) for t in total) + " |")
    out.append("| Davomiylik | " + " | ".join(times + ["—"] * (len(reps) - len(times))) + " |")
    return "\n".join(out)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(f"{p}\n{table(p)}\n")
