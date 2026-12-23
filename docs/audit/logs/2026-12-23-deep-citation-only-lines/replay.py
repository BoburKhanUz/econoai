"""Replay the stored real-model deep research run through the old and new checks."""
import json, sys
from app.research.deep.checks import check_part, to_sources, context_texts
from app.research.deep.graph import clean_text
r = json.load(open(sys.argv[1]))
sources = to_sources(r["sources"])
ctx = context_texts(r["question"], r["sub_questions"], sources)
for p in r["parts"]:
    allowed = sorted({n for n in p["check"].get("cited", []) + p["check"].get("uncited_sources", [])})
    new = check_part(p["text"], allowed, len(sources), ctx, sources)
    cleaned = clean_text(p["text"], p["heading"])
    print(f"== {p['heading'][:60]}")
    print(f"   stored check: cited={p['check'].get('cited')} uncited={p['check'].get('uncited_sources')}")
    print(f"   new check:    cited={new['cited']} uncited={new['uncited_sources']} "
          f"citation_only_lines={new['citation_only_lines']} ok={new['ok']}")
    print(f"   clean_text removed {p['text'].count(chr(10)) - cleaned.count(chr(10))} line(s); "
          f"bare lines left: {sum(1 for l in cleaned.split(chr(10)) if l.strip().startswith('[') and l.strip().endswith(']'))}")
