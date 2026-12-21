"""Usage: python3 docs/audit/probes/n6_proxy_abort.py [case ...] [--after SECONDS]  (running stack, real model)

N-6 check: does closing the browser-side connection to the web proxy (http://localhost:3000) stop the work on
the backend and in Ollama? Cases: `chat` (SSE chat message), `sse` (methodology stream), `json` (non-streaming
methodology, scripts/API clients), `qb` (non-streaming search query builder, used by the UI). Each case starts the request through the proxy, keeps it open for --after seconds (default 20,
the model is generating by then), closes the socket, and then:

- asks Ollama directly for one token and times it: Ollama answers one request at a time, so if the abandoned
  generation is still running, this tiny request waits behind it (seconds = idle, minutes = still busy);
- prints the API log lines written since the request started (disconnect / cancelled / partial).

A temporary user is created and deleted (its conversation goes with it).
"""

import argparse
import http.client
import http.cookiejar
import json
import os
import secrets
import subprocess
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WEB = "http://localhost:3000"
OLLAMA = os.environ.get("OLLAMA_URL", "http://localhost:11434")
QUESTION = "Hududlarda aholi jon boshiga investitsiyalar yalpi hududiy mahsulotga qanday ta’sir qiladi?"

ap = argparse.ArgumentParser()
ap.add_argument("cases", nargs="*", default=["chat", "sse", "json", "qb"])
ap.add_argument("--after", type=float, default=20.0)
args = ap.parse_args()

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(jar))


def p(*a):
    print(f"[{time.strftime('%H:%M:%S')}]", *a, flush=True)


def call(path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(
        WEB + path, data=data, method="POST" if data is not None else "GET",
        headers={"content-type": "application/json", "origin": WEB},
    )
    return json.load(opener.open(r, timeout=60))


def model() -> str:
    env = (ROOT / ".env").read_text().splitlines()
    return next(line.split("=", 1)[1] for line in env if line.startswith("LLM_OLLAMA_MODEL="))


def ollama_one_token(timeout=900) -> float:
    t0 = time.monotonic()
    body = {"model": model(), "prompt": "Salom", "stream": False, "options": {"num_predict": 1}}
    r = urllib.request.Request(OLLAMA + "/api/generate", data=json.dumps(body).encode(),
                               headers={"content-type": "application/json"})
    urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r, timeout=timeout).read()
    return time.monotonic() - t0


def open_and_drop(path, body, accept):
    """POST through the proxy with the session cookie, keep reading for --after seconds, then close the socket."""
    cookie = "; ".join(f"{c.name}={c.value}" for c in jar)
    conn = http.client.HTTPConnection("localhost", 3000, timeout=args.after + 5)
    conn.request("POST", path, body=json.dumps(body), headers={
        "content-type": "application/json", "accept": accept, "origin": WEB, "cookie": cookie})
    t0 = time.monotonic()
    got = b""
    try:
        resp = conn.getresponse()  # SSE: headers at once; JSON: blocks until the answer or our timeout
        status = resp.status
        while time.monotonic() - t0 < args.after:
            chunk = resp.fp.read1(4096) if hasattr(resp.fp, "read1") else resp.read(1)
            if not chunk:
                break
            got += chunk
    except TimeoutError:
        status = "no headers yet"
    conn.sock.shutdown(2) if conn.sock else None
    conn.close()
    return status, got, time.monotonic() - t0


def api_logs(since: str) -> list[str]:
    out = subprocess.run(["docker", "compose", "-p", "econoai", "logs", "api", "--since", since, "--no-log-prefix"],
                         cwd=ROOT, capture_output=True, text=True).stdout
    keys = ("disconnect", "cancel", "partial", "client_", "CancelledError")
    return [line for line in out.splitlines() if any(k in line for k in keys)]


compose = ["docker", "compose", "-p", "econoai", "exec", "-T", "api", "python", "-m", "app.cli"]
email, password = f"n6-{secrets.token_hex(4)}@probe.local", secrets.token_urlsafe(16)
subprocess.run(compose + ["create-user", "--email", email, "--name", "N6", "--password-stdin"],
               input=password + "\n", cwd=ROOT, check=True, capture_output=True, text=True)
try:
    call("/api/auth/login", {"email": email, "password": password})
    idle = ollama_one_token()
    p(f"ollama idle, one token: {idle:.1f}s (model warm)")
    for case in args.cases:
        since = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())
        if case == "chat":
            conv = call("/api/chat/conversations", {})
            path, body, accept = f"/api/chat/conversations/{conv['id']}/messages", {
                "content": "Inflyatsiya va ishsizlik o‘rtasidagi bog‘liqlikni batafsil, kamida 600 so‘zda tushuntiring."
            }, "text/event-stream"
        elif case == "sse":
            path, body, accept = "/api/research/methodology/stream", {"question": QUESTION}, "text/event-stream"
        elif case == "qb":
            path, body, accept = "/api/search/query-builder", {"question": QUESTION}, "application/json"
        else:
            path, body, accept = "/api/research/methodology", {"question": QUESTION}, "application/json"
        status, got, held = open_and_drop(path, body, accept)
        deltas = got.count(b"event: delta")
        p(f"case={case}: status={status} held={held:.0f}s bytes={len(got)} delta_events={deltas} -> socket closed")
        busy = ollama_one_token()
        p(f"   ollama one token right after the close: {busy:.1f}s "
          f"({'idle: the abandoned generation was stopped' if busy < idle + 20 else 'BUSY: still generating for nobody'})")
        time.sleep(2)
        for line in api_logs(since):
            p("   api log:", line[:200])
        if case == "chat":
            full = call(f"/api/chat/conversations/{conv['id']}")
            last = full["messages"][-1]
            meta = {k: v for k, v in last.items() if k != "content"}
            p(f"   chat message stored: chars={len(last.get('content') or '')} {json.dumps(meta, ensure_ascii=False)[:300]}")
finally:
    out = subprocess.run(compose + ["delete-user", "--email", email], cwd=ROOT, capture_output=True, text=True)
    p("cleanup:", out.stdout.strip() or out.stderr.strip())
