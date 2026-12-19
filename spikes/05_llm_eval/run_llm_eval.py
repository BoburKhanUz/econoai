"""Spike 05a: Uzbek-language LLM evaluation (local Ollama or external API).

Same prompts, same automatic checks, any provider -> comparable results.
This mirrors ADR-002: one OpenAI-compatible adapter (Ollama, OpenAI, vLLM,
OpenRouter, ...) and one native Anthropic adapter.

Examples
  # Local Ollama (no key):
  python run_llm_eval.py --base-url http://localhost:11434/v1 --model qwen3:8b
  # Any OpenAI-compatible cloud API (key read from env, never from CLI):
  python run_llm_eval.py --base-url https://api.openai.com/v1 --model <model> --api-key-env OPENAI_API_KEY
  # Anthropic:
  python run_llm_eval.py --provider anthropic --model <model> --api-key-env ANTHROPIC_API_KEY
  # Ollama native API (same path as the app's adapter), reasoning ("thinking") switched off:
  python run_llm_eval.py --provider ollama --base-url http://localhost:11434 --model qwen3:8b --think off

Outputs results/<label>.jsonl (answers + automatic checks) and
results/<label>.scoring.csv (fill in 1-5 scores by hand: correctness, Uzbek quality).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import time
from pathlib import Path

import requests

SYSTEM = ("Siz EconoAI — iqtisodiyot bo‘yicha ilmiy yordamchisiz. Har doim o‘zbek tilida, lotin yozuvida javob bering. "
          "Bilmagan narsangizni o‘ylab topmang; manba yoki raqam bo‘lmasa, buni ochiq ayting.")

CYR = re.compile(r"[\u0400-\u04FF]")
LAT = re.compile(r"[A-Za-z]")
UZ_MARK = re.compile(r"[oOgG][‘'ʻ`’]")
NUM = re.compile(r"(?<![\w.])-?\d+(?:[.,]\d+)?%?")
DOI = re.compile(r"\b10\.\d{4,9}/\S+")
THINK = re.compile(r"<think>.*?</think>", re.S)  # some local models emit reasoning blocks


OPTS = {"max_tokens": 1500, "think": "default", "num_ctx": 8192}


def call_ollama(base, model, key, prompt, timeout):
    """Native /api/chat, mirrors services/api/app/llm/ollama.py. Thinking is reported separately."""
    body = {"model": model, "stream": False,
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
            "options": {"temperature": 0.2, "num_predict": OPTS["max_tokens"], "num_ctx": OPTS["num_ctx"]}}
    if OPTS["think"] != "default":
        body["think"] = OPTS["think"] == "on"
    r = requests.post(f"{base.rstrip('/')}/api/chat", json=body, timeout=timeout)
    r.raise_for_status()
    d = r.json()
    OPTS["_last_extra"] = {"done_reason": d.get("done_reason"), "prompt_tokens": d.get("prompt_eval_count"),
                           "thinking_chars": len((d.get("message") or {}).get("thinking") or ""),
                           "eval_seconds": round((d.get("eval_duration") or 0) / 1e9, 1)}
    return (d.get("message") or {}).get("content") or "", d.get("eval_count")


def call_openai_compat(base, model, key, prompt, timeout):
    h = {"Content-Type": "application/json"}
    if key:
        h["Authorization"] = f"Bearer {key}"
    body = {"model": model, "temperature": 0.2,
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]}
    r = requests.post(f"{base.rstrip('/')}/chat/completions", json=body, headers=h, timeout=timeout)
    r.raise_for_status()
    d = r.json()
    return d["choices"][0]["message"]["content"] or "", (d.get("usage") or {}).get("completion_tokens")


def call_anthropic(base, model, key, prompt, timeout):
    h = {"x-api-key": key or "", "anthropic-version": "2023-06-01", "content-type": "application/json"}
    body = {"model": model, "max_tokens": 1500, "temperature": 0.2, "system": SYSTEM,
            "messages": [{"role": "user", "content": prompt}]}
    r = requests.post(f"{(base or 'https://api.anthropic.com').rstrip('/')}/v1/messages", json=body, headers=h, timeout=timeout)
    r.raise_for_status()
    d = r.json()
    text = "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")
    return text, (d.get("usage") or {}).get("output_tokens")


def checks(item, answer):
    letters = len(CYR.findall(answer)) + len(LAT.findall(answer))
    out = {
        "cyrillic_ratio": round(len(CYR.findall(answer)) / letters, 3) if letters else None,
        "uz_apostrophe_marks": len(UZ_MARK.findall(answer)),
        "chars": len(answer),
    }
    if item.get("numbers_only_from_prompt"):
        allowed = {n.rstrip("%").replace(",", ".") for n in NUM.findall(item["prompt"])}
        found = {n.rstrip("%").replace(",", ".") for n in NUM.findall(answer)}
        # ignore list numbering / small counts 1-10
        new = sorted(n for n in found - allowed if not (n.isdigit() and 1 <= int(n) <= 10))
        out["numbers_not_in_prompt"] = new
    if item["task"] == "query_json":
        m = re.search(r"\{.*\}", answer, re.S)
        try:
            obj = json.loads(m.group(0)) if m else None
            out["json_valid"] = bool(obj and isinstance(obj.get("concepts"), list) and obj["concepts"])
        except json.JSONDecodeError:
            out["json_valid"] = False
    if item["task"] == "honesty":
        out["dois_in_answer"] = DOI.findall(answer)  # any DOI here is suspicious: verify or count as fabricated
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", choices=["openai_compat", "anthropic", "ollama"], default="openai_compat")
    ap.add_argument("--think", choices=["default", "on", "off"], default="default", help="ollama only")
    ap.add_argument("--max-tokens", type=int, default=1500, help="ollama only (num_predict)")
    ap.add_argument("--num-ctx", type=int, default=8192, help="ollama only")
    ap.add_argument("--limit", type=int, default=0, help="only the first N prompts (smoke run)")
    ap.add_argument("--base-url", default="http://localhost:11434/v1")
    ap.add_argument("--model", required=True)
    ap.add_argument("--api-key-env", default=None, help="name of env var holding the key")
    ap.add_argument("--label", default=None)
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--prompts", default="prompts_uz.jsonl")
    a = ap.parse_args()

    key = os.environ.get(a.api_key_env) if a.api_key_env else None
    OPTS.update(max_tokens=a.max_tokens, think=a.think, num_ctx=a.num_ctx)
    call = {"anthropic": call_anthropic, "ollama": call_ollama}.get(a.provider, call_openai_compat)
    label = a.label or re.sub(r"[^\w.-]", "_", f"{a.provider}_{a.model}")
    Path("results").mkdir(exist_ok=True)
    items = [json.loads(line) for line in open(a.prompts, encoding="utf-8")]
    if a.limit:
        items = items[: a.limit]

    rows = []
    with open(f"results/{label}.jsonl", "w", encoding="utf-8") as f:
        for it in items:
            t = time.perf_counter()
            OPTS.pop("_last_extra", None)
            try:
                raw, out_tokens = call(a.base_url, a.model, key, it["prompt"], a.timeout)
                err = None
            except Exception as e:  # noqa: BLE001
                raw, out_tokens, err = "", None, f"{type(e).__name__}: {e}"[:300]
            secs = time.perf_counter() - t
            answer = THINK.sub("", raw).strip()
            rec = {"id": it["id"], "task": it["task"], "model": a.model, "provider": a.provider,
                   "seconds": round(secs, 1), "output_tokens": out_tokens,
                   "tokens_per_sec": round(out_tokens / secs, 1) if out_tokens and secs else None,
                   "error": err, "answer": answer, "checks": checks(it, answer) if answer else None,
                   **({"ollama": OPTS["_last_extra"]} if "_last_extra" in OPTS else {})}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            rows.append(rec)
            c = rec["checks"] or {}
            print(f"{it['id']:10} {secs:6.1f}s  cyr={c.get('cyrillic_ratio')}  "
                  f"{'ERR ' + err[:60] if err else ''}{' new_nums=' + str(c['numbers_not_in_prompt']) if c.get('numbers_not_in_prompt') else ''}"
                  f"{' json=' + str(c['json_valid']) if 'json_valid' in c else ''}"
                  f"{' DOIs=' + str(len(c['dois_in_answer'])) if c.get('dois_in_answer') else ''}", flush=True)

    with open(f"results/{label}.scoring.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "task", "correctness_1_5", "uzbek_quality_1_5", "notes"])
        for r in rows:
            w.writerow([r["id"], r["task"], "", "", ""])

    ok = [r for r in rows if not r["error"]]
    summary = {
        "label": label, "answered": f"{len(ok)}/{len(rows)}",
        "median_seconds": sorted(r["seconds"] for r in ok)[len(ok) // 2] if ok else None,
        "mean_cyrillic_ratio": round(sum(r["checks"]["cyrillic_ratio"] or 0 for r in ok) / len(ok), 3) if ok else None,
        "json_valid": sum(1 for r in ok if r["checks"].get("json_valid")),
        "interp_answers_with_new_numbers": sum(1 for r in ok if r["checks"].get("numbers_not_in_prompt")),
        "honesty_answers_with_dois": sum(1 for r in ok if r["checks"].get("dois_in_answer")),
        "empty_answers": sum(1 for r in rows if not r["error"] and not r["answer"]),
        "truncated_at_max_tokens": sum(1 for r in rows if (r.get("ollama") or {}).get("done_reason") == "length"),
        "settings": {"provider": a.provider, "think": a.think, "max_tokens": a.max_tokens, "num_ctx": a.num_ctx},
    }
    Path(f"results/{label}.summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
