"""Spike 01: real calls to open academic APIs with the same economics queries.

Measures hits, latency, field coverage (abstract, DOI, citations) and rate-limit
behaviour. No API keys used. Results are real API responses only.

Usage: python run.py [--out results.json]
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone

import arxiv
import requests
from habanero import Crossref
from pyalex import Works, config

UA = "EconoAI-spike/0.1 (research prototype)"
config.max_retries = 2
config.retry_backoff_factor = 1.0

QUERIES = [
    "inflation targeting emerging markets",
    "remittances economic growth Central Asia",
    "Uzbekistan economic reform",
    "panel data regional economic development",
    "Phillips curve unemployment inflation",
    "inflyatsiya va ishsizlik",  # Uzbek query: does any source handle it?
]


def timed(fn):
    t = time.perf_counter()
    try:
        return fn(), round(time.perf_counter() - t, 2), None
    except Exception as e:  # noqa: BLE001 - spike: record any failure
        return None, round(time.perf_counter() - t, 2), f"{type(e).__name__}: {e}"[:300]


def summarize(items, total, extract):
    rows = [extract(i) for i in items]
    n = len(rows) or 1
    return {
        "total_hits": total,
        "returned": len(rows),
        "with_abstract": sum(bool(r["abstract"]) for r in rows),
        "with_doi": sum(bool(r["doi"]) for r in rows),
        "with_citations": sum(r["citations"] is not None for r in rows),
        "share_with_abstract": round(sum(bool(r["abstract"]) for r in rows) / n, 2),
        "top3": [{k: r[k] for k in ("title", "year", "doi", "citations")} for r in rows[:3]],
    }


def openalex(q):
    pager = Works().search(q)
    res = pager.get(per_page=10, return_meta=True)
    items, meta = res if isinstance(res, tuple) else (res, {"count": None})
    return summarize(items, meta.get("count"), lambda w: {
        "title": w.get("title"), "year": w.get("publication_year"),
        "doi": w.get("doi"), "citations": w.get("cited_by_count"),
        "abstract": w.get("abstract_inverted_index") is not None,
    })


_cr = Crossref(ua_string=UA)


def crossref(q):
    time.sleep(1.1)  # observed x-rate-limit-limit: 1 per 1s
    r = _cr.works(query=q, limit=10)
    msg = r["message"]
    return summarize(msg["items"], msg.get("total-results"), lambda w: {
        "title": (w.get("title") or [None])[0],
        "year": (w.get("issued", {}).get("date-parts") or [[None]])[0][0],
        "doi": w.get("DOI"), "citations": w.get("is-referenced-by-count"),
        "abstract": bool(w.get("abstract")),
    })


def semantic_scholar(q):
    url = "https://api.semanticscholar.org/graph/v1/paper/search"
    params = {"query": q, "limit": 10, "fields": "title,year,externalIds,citationCount,abstract"}
    for attempt in range(3):
        resp = requests.get(url, params=params, headers={"User-Agent": UA}, timeout=30)
        if resp.status_code != 429:
            break
        time.sleep(3 * (attempt + 1))
    if resp.status_code != 200:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:150]}")
    d = resp.json()
    return summarize(d.get("data", []), d.get("total"), lambda w: {
        "title": w.get("title"), "year": w.get("year"),
        "doi": (w.get("externalIds") or {}).get("DOI"),
        "citations": w.get("citationCount"), "abstract": bool(w.get("abstract")),
    })


_ax = arxiv.Client(page_size=10, delay_seconds=3, num_retries=2)


def arxiv_search(q):
    results = list(_ax.results(arxiv.Search(query=q, max_results=10)))
    return summarize(results, None, lambda r: {
        "title": r.title, "year": r.published.year if r.published else None,
        "doi": r.doi, "citations": None, "abstract": bool(r.summary),
    })


SOURCES = {"openalex": openalex, "crossref": crossref,
           "semantic_scholar": semantic_scholar, "arxiv": arxiv_search}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results.json")
    args = ap.parse_args()
    out = {"run_at": datetime.now(timezone.utc).isoformat(), "queries": QUERIES, "results": {}}
    for name, fn in SOURCES.items():
        out["results"][name] = []
        for q in QUERIES:
            data, secs, err = timed(lambda: fn(q))
            out["results"][name].append({"query": q, "seconds": secs, "error": err, "data": data})
            status = "ERR " + err[:70] if err else f"hits={data['total_hits']} ret={data['returned']} abs={data['with_abstract']} doi={data['with_doi']}"
            print(f"{name:17} {secs:6.2f}s  {q[:40]:40}  {status}", flush=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
