#!/usr/bin/env python3
"""Local LLM speed and GPU check for the demo laptop (stdlib only).

Calls Ollama the way the app does (/api/chat with the same num_ctx and think setting), so the memory
Ollama reserves and the speed measured are the ones the demo will see. Reports:
  - load time of the model (cold start, after unloading it first),
  - prompt processing and generation speed (tokens/s) for Uzbek prompts of demo-like length,
  - how much of the loaded model sits in GPU memory (/api/ps: size_vram / size).

Model, URL, context and think setting come from the repository's .env (LLM_OLLAMA_*), or the flags.
The URL in .env points at host.docker.internal (for containers); on the laptop itself the script
rewrites it to localhost unless --url is given.

Usage:
  python3 scripts/bench_llm.py                      # values from .env, 3 runs per prompt
  python3 scripts/bench_llm.py --model gemma4:e4b --runs 2 --out bench.json
  python3 scripts/bench_llm.py --warm               # skip the cold-start measurement

Exit code 0 when the model answered every prompt, 1 otherwise. Thresholds in the summary are
guidance for the demo, not pass/fail: a model only partly on the GPU is still usable, but slower.
"""

import argparse
import json
import pathlib
import platform
import shutil
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Demo-like Uzbek prompts: a short answer, an interpretation paragraph, a longer section-sized answer.
PROMPTS = {
    "qisqa": ("O‘zbekistonda inflyatsiya nima uchun muhim ko‘rsatkich? Ikki gap bilan javob bering.", 120),
    "sharh": (
        "Quyidagi regressiya natijasini o‘zbek tilida 1 xatboshida sharhlang: bog‘liq o‘zgaruvchi — "
        "hududiy YaHM o‘sishi; investitsiya koeffitsiyenti 0.42 (p = 0.003); eksport koeffitsiyenti "
        "0.11 (p = 0.21); R² = 0.58; kuzatuvlar soni 168.",
        300,
    ),
    "bolim": (
        "Iqtisodiy o‘sish va investitsiyalar o‘rtasidagi bog‘liqlik haqida ilmiy hisobot bo‘limini "
        "o‘zbek tilida yozing: 3 xatboshi, nazariy asos, empirik dalillar turlari va cheklovlar.",
        700,
    ),
}

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

FAST_TPS = 15.0  # tokens/s at which a 700-token section takes under a minute
OK_TPS = 6.0


def read_env() -> dict[str, str]:
    env: dict[str, str] = {}
    path = ROOT / ".env"
    if not path.exists():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def call(url: str, path: str, body: dict | None = None, timeout: float = 600) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    if not url.startswith(("http://", "https://")):
        raise ValueError(f"http(s) URL kerak: {url}")
    req = urllib.request.Request(  # noqa: S310 (scheme checked above)
        url.rstrip("/") + path,
        data=data,
        method="POST" if body is not None else "GET",
        headers={"Content-Type": "application/json", "User-Agent": "EconoAI/0.1 (research prototype)"},
    )
    # Ollama runs on this machine: never send the request through an HTTP(S)_PROXY from the environment.
    with _OPENER.open(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def per_second(count: int | None, ns: int | None) -> float | None:
    return round(count / (ns / 1e9), 2) if count and ns else None


def chat(url: str, model: str, prompt: str, max_tokens: int, num_ctx: int, think: bool | None) -> dict:
    body: dict = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "options": {"num_predict": max_tokens, "num_ctx": num_ctx, "temperature": 0.2},
    }
    if think is not None:
        body["think"] = think
    t0 = time.monotonic()
    r = call(url, "/api/chat", body)
    wall = time.monotonic() - t0
    return {
        "wall_s": round(wall, 2),
        "load_s": round((r.get("load_duration") or 0) / 1e9, 2),
        "prompt_tokens": r.get("prompt_eval_count"),
        "prompt_tps": per_second(r.get("prompt_eval_count"), r.get("prompt_eval_duration")),
        "output_tokens": r.get("eval_count"),
        "output_tps": per_second(r.get("eval_count"), r.get("eval_duration")),
        "answer_start": ((r.get("message") or {}).get("content") or "")[:160],
    }


def gpu_share(url: str, model: str) -> dict:
    ps = call(url, "/api/ps", None, timeout=30)
    for m in ps.get("models", []):
        if m.get("name") in (model, f"{model}:latest") or m.get("model") in (model, f"{model}:latest"):
            size, vram = m.get("size") or 0, m.get("size_vram") or 0
            return {
                "size_gb": round(size / 1e9, 2),
                "size_vram_gb": round(vram / 1e9, 2),
                "gpu_share": round(vram / size, 3) if size else None,
                "context_length": m.get("context_length"),
            }
    return {"error": "model not in /api/ps (not loaded?)"}


def nvidia_smi() -> dict:
    """Independent check from the NVIDIA driver (Ollama's /api/ps figures are unreliable without a GPU)."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return {"error": "nvidia-smi topilmadi (NVIDIA drayveri o‘rnatilmagan yoki PATH da yo‘q)"}
    q = "name,memory.total,memory.used,utilization.gpu,driver_version"
    try:
        out = subprocess.run(  # noqa: S603 (fixed arguments)
            [exe, f"--query-gpu={q}", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=20,
            check=True,
        ).stdout
    except (subprocess.SubprocessError, OSError) as e:
        return {"error": str(e)}
    return parse_nvidia_smi(out)


def _int_or_none(value: str) -> int | None:
    return int(value) if value.isdigit() else None  # "[N/A]" on some laptop GPUs


def parse_nvidia_smi(out: str) -> dict:
    gpus = []
    for line in out.strip().splitlines():
        fields = [x.strip() for x in line.split(",")]
        if len(fields) != 5:
            return {"error": f"nvidia-smi: kutilmagan qator: {line[:120]}"}
        name, total, used, util, driver = fields
        gpus.append(
            {
                "name": name,
                "memory_total_mb": _int_or_none(total),
                "memory_used_mb": _int_or_none(used),
                "util_pct": util,
                "driver": driver,
            }
        )
    return {"gpus": gpus}


def main() -> int:
    env = read_env()
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--url", default=None, help="Ollama URL (default: .env, host.docker.internal -> localhost)"
    )
    ap.add_argument("--model", default=env.get("LLM_OLLAMA_MODEL") or None)
    ap.add_argument("--num-ctx", type=int, default=int(env.get("LLM_OLLAMA_MAX_CONTEXT") or 8192))
    ap.add_argument(
        "--think", choices=["off", "on", "model_default"], default=env.get("LLM_OLLAMA_THINK") or "off"
    )
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--warm", action="store_true", help="do not unload the model first")
    ap.add_argument("--out", default=None, help="write the full JSON result here")
    args = ap.parse_args()

    url = args.url or (env.get("LLM_OLLAMA_BASE_URL") or "http://localhost:11434").replace(
        "host.docker.internal", "localhost"
    )
    if not args.model:
        print("Model nomi yo‘q: .env dagi LLM_OLLAMA_MODEL ni to‘ldiring yoki --model bering.")
        return 1
    think = {"off": False, "on": True, "model_default": None}[args.think]

    try:
        version = call(url, "/api/version", None, timeout=10).get("version")
    except (urllib.error.URLError, OSError) as e:
        print(f"Ollama ga ulanib bo‘lmadi ({url}): {e}")
        return 1

    result: dict = {
        "url": url,
        "model": args.model,
        "num_ctx": args.num_ctx,
        "think": args.think,
        "ollama_version": version,
        "host": platform.platform(),
        "started": time.strftime("%Y-%m-%d %H:%M:%S"),
        "cold": None,
        "gpu": None,
        "nvidia_smi": None,
        "runs": {},
    }
    failures = 0

    if not args.warm:
        try:  # unload, then time the first request (what the first demo click costs after a restart)
            call(url, "/api/generate", {"model": args.model, "keep_alive": 0}, timeout=60)
            time.sleep(2)
        except (urllib.error.URLError, OSError):
            pass
    try:
        first = chat(url, args.model, PROMPTS["qisqa"][0], 40, args.num_ctx, think)
        result["cold" if not args.warm else "first"] = first
        result["gpu"] = gpu_share(url, args.model)
        result["nvidia_smi"] = nvidia_smi()  # while the model is loaded
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        print(f"Model javob bermadi: {e}")
        return 1

    for name, (prompt, max_tokens) in PROMPTS.items():
        rows = []
        for _ in range(args.runs):
            try:
                rows.append(chat(url, args.model, prompt, max_tokens, args.num_ctx, think))
            except (urllib.error.URLError, OSError, TimeoutError) as e:
                rows.append({"error": str(e)})
                failures += 1
        result["runs"][name] = rows

    if args.out:
        pathlib.Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Ollama {version} · model {args.model} · num_ctx {args.num_ctx} · think {args.think}")
    if result.get("cold"):
        c = result["cold"]
        print(f"Sovuq start: model yuklash {c['load_s']} s, birinchi javob {c['wall_s']} s")
    g = result["gpu"] or {}
    if g.get("gpu_share") is not None:
        share = g["gpu_share"]
        where = "to‘liq GPU da" if share >= 0.99 else ("qisman GPU da" if share > 0 else "faqat CPU da")
        print(f"Xotira: {g['size_gb']} GB, shundan GPU da {g['size_vram_gb']} GB ({share:.0%}) — {where}")
    else:
        print(f"GPU ulushi aniqlanmadi: {g.get('error')}")
    smi = result.get("nvidia_smi") or {}
    for gpu in smi.get("gpus", []):
        print(
            f"nvidia-smi: {gpu['name']}, band {gpu['memory_used_mb']}/{gpu['memory_total_mb']} MB "
            f"(model yuklangan holatda), drayver {gpu['driver']}"
        )
    if smi.get("error"):
        print(f"nvidia-smi: {smi['error']} — GPU ulushi raqamlari ishonchli emas")
    worst = None
    for name, rows in result["runs"].items():
        ok = [r for r in rows if "error" not in r and r.get("output_tps")]
        if not ok:
            print(f"  {name}: xato — {rows[0].get('error') if rows else 'natija yo‘q'}")
            continue
        tps = statistics.median(r["output_tps"] for r in ok)
        ptps = (
            statistics.median(r["prompt_tps"] for r in ok if r.get("prompt_tps"))
            if any(r.get("prompt_tps") for r in ok)
            else None
        )
        wall = statistics.median(r["wall_s"] for r in ok)
        toks = statistics.median(r["output_tokens"] or 0 for r in ok)
        worst = tps if worst is None else min(worst, tps)
        print(
            f"  {name}: generatsiya {tps} tok/s, prompt {ptps} tok/s, "
            f"{toks:.0f} token javob {wall} s (mediana, {len(ok)}/{len(rows)} urinish)"
        )
    if worst is not None:
        verdict = (
            "tez — namoyish uchun yetarli"
            if worst >= FAST_TPS
            else (
                "qoniqarli — chuqur tadqiqot uzoq davom etadi"
                if worst >= OK_TPS
                else "sekin — kichikroq model yoki GPU sozlamasini tekshiring"
            )
        )
        print(f"Baho: eng sekin generatsiya {worst} tok/s — {verdict}")
    if failures:
        print(f"Xatolar: {failures} ta so‘rov muvaffaqiyatsiz")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
