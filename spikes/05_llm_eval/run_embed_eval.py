"""Spike 05b: cross-lingual retrieval test for embedding models.

Uzbek queries -> passages in uz/ru/en (+ distractors). Reports recall@1,
recall@3 and MRR, overall and by passage language.

Examples
  python run_embed_eval.py --base-url http://localhost:11434/v1 --model bge-m3
  python run_embed_eval.py --base-url https://api.openai.com/v1 --model <model> --api-key-env OPENAI_API_KEY
"""
from __future__ import annotations

import argparse
import json
import math
import os
import time

import requests


def embed(base, model, key, texts, timeout=300):
    h = {"Content-Type": "application/json"}
    if key:
        h["Authorization"] = f"Bearer {key}"
    r = requests.post(f"{base.rstrip('/')}/embeddings", json={"model": model, "input": texts}, headers=h, timeout=timeout)
    r.raise_for_status()
    data = sorted(r.json()["data"], key=lambda d: d["index"])
    return [d["embedding"] for d in data]


def cos(a, b):
    num = sum(x * y for x, y in zip(a, b))
    return num / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)) or 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://localhost:11434/v1")
    ap.add_argument("--model", required=True)
    ap.add_argument("--api-key-env", default=None)
    ap.add_argument("--dataset", default="embed_dataset.json")
    a = ap.parse_args()
    key = os.environ.get(a.api_key_env) if a.api_key_env else None
    ds = json.load(open(a.dataset, encoding="utf-8"))
    pids = list(ds["passages"])
    t = time.perf_counter()
    pv = embed(a.base_url, a.model, key, [ds["passages"][p]["text"] for p in pids])
    qv = embed(a.base_url, a.model, key, [q["q"] for q in ds["queries"]])
    secs = time.perf_counter() - t

    per_lang, r1, r3, rr = {}, 0, 0, 0.0
    for q, v in zip(ds["queries"], qv):
        ranked = sorted(pids, key=lambda p: -cos(v, pv[pids.index(p)]))
        rank = ranked.index(q["relevant"]) + 1
        lang = ds["passages"][q["relevant"]]["lang"]
        s = per_lang.setdefault(lang, {"n": 0, "r1": 0, "r3": 0})
        s["n"] += 1
        s["r1"] += rank == 1
        s["r3"] += rank <= 3
        r1 += rank == 1
        r3 += rank <= 3
        rr += 1 / rank
        print(f"rank={rank:2}  [{lang}]  {q['q'][:60]}  -> top1={ranked[0]}")
    n = len(ds["queries"])
    summary = {"model": a.model, "dim": len(pv[0]), "seconds": round(secs, 2),
               "recall@1": round(r1 / n, 2), "recall@3": round(r3 / n, 2), "mrr": round(rr / n, 3),
               "by_passage_lang": per_lang}
    os.makedirs("results", exist_ok=True)
    with open(f"results/embed_{a.model.replace('/', '_').replace(':', '_')}.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
