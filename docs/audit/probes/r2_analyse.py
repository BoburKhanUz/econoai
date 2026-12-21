"""Usage: cd services/api && uv run python ../../docs/audit/probes/r2_analyse.py OUT.jsonl

Reads the R-2 probe output and prints, for every run and part:
- the check as stored (ok, invalid markers, uncited paragraphs, unverified numbers);
- every author-year-looking span in the text (a wide pattern, wider than the detector) with the detector's
  verdict and whether the cited name/year belongs to one of the given sources, for manual classification
  (true positive / false positive / missed).
"""

import json
import re
import sys
from types import SimpleNamespace

from app.references.review import MARKER, author_year_citations

WIDE = re.compile(
    r"\([^()\n]{0,120}?(?:1[6-9]\d{2}|20\d{2})[a-z]?[^()\n]{0,40}?\)"  # (… 2019 …)
    r"|[^\W\d_][\w\u2018\u2019\u02bb\u02bc'`-]+(?:\s+(?:va|and|&|et al\.?)\s*[\w\u2018\u2019\u02bb\u02bc'`.-]*)?\s+\((?:1[6-9]\d{2}|20\d{2})[a-z]?\)"
)
YEARISH = re.compile(r"^\((?:1[6-9]\d{2}|20\d{2})(?:\s*[-–]\s*(?:1[6-9]\d{2}|20\d{2}))?(?:\s*-?yil\w*)?\)$")


def sources_ns(items):
    return [
        SimpleNamespace(
            n=s["n"],
            reference=SimpleNamespace(
                authors=[SimpleNamespace(family=a) for a in s["authors"] if a], organization=None, year=s["year"]
            ),
        )
        for s in items
    ]


def review(label, text, check, sources):
    flagged = set(author_year_citations(text, sources))
    known = {(a.casefold(), s["year"]) for s in raw_sources for a in s["authors"] if a}
    c = check or {}
    print(f"\n## {label}")
    print(
        f"   ok={c.get('ok')} invalid={c.get('invalid_markers')} "
        f"uncited={len(c.get('paragraphs_without_citation') or [])} "
        f"unverified={(c.get('numbers') or {}).get('unverified')} markers={len(MARKER.findall(text))}"
    )
    for p in c.get("paragraphs_without_citation") or []:
        print(f"   uncited: {p}")
    spans = list(dict.fromkeys(m.group(0) for m in WIDE.finditer(text)))
    spans = [s for s in spans if not YEARISH.match(s.strip())]  # "(2019)", "(2019–2023)" alone: a period
    for s in spans:
        years = re.findall(r"(?:1[6-9]\d{2}|20\d{2})", s)
        in_sources = any((w.casefold(), int(y)) in known for y in years for w in re.findall(r"[^\W\d_]+", s))
        print(f"   span: {s!r}  detector={'FLAG' if s in flagged else '-'}  name+year_in_sources={in_sources}")
    for f in flagged - set(spans):
        print(f"   detector-only: {f!r}")
    return len(flagged)


rows = [json.loads(line) for line in open(sys.argv[1])]
totals = {"topics": [0, 0], "deep_parts": [0, 0], "deep_runs": [0, 0]}
for r in rows:
    raw_sources = r["sources"]
    srcs = sources_ns(raw_sources)
    if r["kind"] == "topics":
        if r["check"]:  # runs that stopped with an error (e.g. OpenAlex 429) have no check
            totals["topics"][0] += 1
            totals["topics"][1] += not r["check"]["ok"]
        print(f"\n# topics {r['i']} «{r['input']}» {r['seconds']} s error={r.get('error')}")
        if r["check"]:
            review("text", r["text"], r["check"], srcs)
    else:
        if r["check"]:
            totals["deep_runs"][0] += 1
            totals["deep_runs"][1] += not r["check"]["ok"]
        c = r["check"] or {}
        print(
            f"\n# deep {r['i']} «{r['input']}» {r['seconds']} s status={r['status']} ok={c.get('ok')} "
            f"rounds={c.get('revision_rounds')} failed={c.get('failed_parts')} error={r.get('error')}"
        )
        for part in r["parts"]:
            totals["deep_parts"][0] += 1
            totals["deep_parts"][1] += bool(not part["check"]["ok"])
            given = [s for s in srcs if s.n in set(part["sources"] or [])]
            review(f"{part['heading']} (revisions={part['revisions']})", part["text"], part["check"], given)
print("\n# totals (final checks, completed runs only): " + ", ".join(f"{k}: {v[1]}/{v[0]} not ok" for k, v in totals.items()))
