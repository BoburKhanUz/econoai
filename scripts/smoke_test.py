#!/usr/bin/env python3
"""End-to-end smoke test of the running Docker Compose stack, through the web proxy (stdlib only).

Stage 0: web page, /api/health via proxy, database, pgvector, worker heartbeat, ping job.
Stage 1: auth (login, httpOnly cookie, CSRF, logout), SSE chat through the proxy, PostgreSQL history,
privacy routing (sensitive data -> local only).

A temporary user is created and deleted again with `docker compose exec api python -m app.cli`.

Usage: python3 scripts/smoke_test.py [--base http://localhost:3000] [--timeout 90] [--expect-llm]
  --expect-llm   a configured, reachable model must answer (CI runs Ollama with a tiny model).
                 Without it, "no model configured" is accepted as a valid outcome of the chat check.
"""

import argparse
import http.cookiejar
import json
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="http://localhost:3000")
ap.add_argument("--timeout", type=int, default=90)
ap.add_argument("--expect-llm", action="store_true")
args = ap.parse_args()

jar = http.cookiejar.CookieJar()
# Never route localhost through an HTTP proxy that may be set in the environment.
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(jar))


def call(path, method="GET", body=None, headers=None, timeout=10):
    data = None if body is None else json.dumps(body).encode()
    h = {"content-type": "application/json"} if body is not None else {}
    h.update(headers or {})
    req = urllib.request.Request(args.base + path, data=data, method=method, headers=h)
    try:
        r = opener.open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        r = e
    raw = r.read().decode()
    ctype = r.headers.get("content-type", "")
    return r.status, (json.loads(raw) if "json" in ctype and raw else raw), r.headers


def get(path, method="GET"):
    status, body, _ = call(path, method)
    return status, body


def wait_for(desc, check):
    """check() returns (ok, info). Retries until ok or timeout."""
    deadline, last = time.time() + args.timeout, None
    while time.time() < deadline:
        try:
            ok, last = check()
            if ok:
                print(f"PASS  {desc}")
                return last
        except Exception as e:  # noqa: BLE001
            last = f"{type(e).__name__}: {e}"
        time.sleep(2)
    fail(f"{desc}  (last: {last})")


def fail(msg):
    print(f"FAIL  {msg}")
    cleanup()
    sys.exit(1)


def check(desc, ok, info=""):
    if not ok:
        fail(f"{desc}  ({info})")
    print(f"PASS  {desc}")


def compose_cli(*cli_args, stdin=""):
    return subprocess.run(
        ["docker", "compose", "exec", "-T", "api", "python", "-m", "app.cli", *cli_args],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=60,
    )


def stream_message(conv_id, content):
    """POST a chat message; returns [(event, data, arrival_seconds)]."""
    req = urllib.request.Request(
        f"{args.base}/api/chat/conversations/{conv_id}/messages",
        data=json.dumps({"content": content}).encode(),
        method="POST",
        headers={"content-type": "application/json", "accept": "text/event-stream"},
    )
    t0 = time.monotonic()
    r = opener.open(req, timeout=300)
    if not r.headers.get("content-type", "").startswith("text/event-stream"):
        fail(f"chat response is not SSE: {r.headers.get('content-type')}")
    events, event, data = [], None, []
    for raw in r:
        line = raw.decode().rstrip("\r\n")
        if line == "":
            if event and data:
                events.append((event, json.loads("\n".join(data)), time.monotonic() - t0))
            event, data = None, []
        elif line.startswith("event: "):
            event = line[7:]
        elif line.startswith("data: "):
            data.append(line[6:])
    return events


# --- stage 0 --------------------------------------------------------------------------------------


def page_served():
    status, body = get("/")
    return status == 200 and "EconoAI" in body, status


def health_via_proxy():
    status, body = get("/api/health")
    return status == 200 and body == {"status": "ok"}, body


def component_ok(name):
    def check_():
        _, body = get("/api/system/status")
        return body.get(name, {}).get("status") == "ok", body.get(name)

    return check_


EMAIL = f"smoke-{secrets.token_hex(4)}@example.invalid"
PASSWORD = secrets.token_urlsafe(18)
user_created = False


def cleanup():
    if user_created:
        r = compose_cli("delete-user", "--email", EMAIL)
        print(("PASS  " if r.returncode == 0 else "WARN  ") + f"temporary user removed ({EMAIL})")


wait_for("web page is served", page_served)
wait_for("GET /api/health via web proxy", health_via_proxy)
wait_for("database ok", component_ok("database"))
wait_for("pgvector ok", component_ok("pgvector"))
wait_for("worker heartbeat ok", component_ok("worker"))

_, created = get("/api/system/worker-check", "POST")
job_id = created["job_id"]


def job_done():
    _, job = get(f"/api/jobs/{job_id}")
    return job["status"] == "succeeded" and job["result"]["pong"] is True, job["status"]


wait_for(f"ping job #{job_id} processed by worker", job_done)

# --- stage 1: LLM status --------------------------------------------------------------------------

_, llm = get("/api/system/llm")
ollama = next(p for p in llm["providers"] if p["name"] == "ollama")
print(f"INFO  LLM routing={llm['routing']} cloud_enabled={llm['cloud_enabled']} ollama={ollama['status']}")
if args.expect_llm:
    wait_for(
        "local model reachable and pulled (ollama ok)",
        lambda: (lambda o: (o["status"] == "ok", o))(
            next(p for p in get("/api/system/llm")[1]["providers"] if p["name"] == "ollama")
        ),
    )
check("cloud APIs are off by default", llm["cloud_enabled"] is False, llm)

# --- stage 1: auth --------------------------------------------------------------------------------

status, body, _ = call("/api/auth/me")
check("unauthenticated /api/auth/me -> 401 (Uzbek)", status == 401 and body["detail"] == "Tizimga kiring.", body)

r = compose_cli("create-user", "--email", EMAIL, "--name", "Smoke Test", "--password-stdin", stdin=PASSWORD + "\n")
check("CLI create-user in the api container", r.returncode == 0, r.stderr.strip())
user_created = True

status, body, headers = call(
    "/api/auth/login", "POST", {"email": EMAIL, "password": PASSWORD},
    headers={"Origin": "https://evil.example"},
)
check("cross-site login POST is refused (CSRF)", status == 403, status)

status, body, _ = call("/api/auth/login", "POST", {"email": EMAIL, "password": "wrong-" + PASSWORD})
check("wrong password -> 401 (Uzbek)", status == 401 and body["detail"] == "Email yoki parol noto‘g‘ri.", body)

status, body, headers = call("/api/auth/login", "POST", {"email": EMAIL, "password": PASSWORD})
set_cookie = headers.get("set-cookie", "")
check("login via web proxy", status == 200 and body["email"] == EMAIL, body)
check("session cookie is HttpOnly + SameSite=Lax", "HttpOnly" in set_cookie and "SameSite=lax" in set_cookie, set_cookie)
status, body, _ = call("/api/auth/me")
check("/api/auth/me with cookie", status == 200 and body["email"] == EMAIL, body)

# --- stage 1: chat --------------------------------------------------------------------------------

status, conv, _ = call("/api/chat/conversations", "POST", {})
check("create conversation", status == 201 and conv["local_only"] is False, conv)

events = stream_message(conv["id"], "Inflyatsiya nima? Bir gap bilan javob bering.")
kinds = [e for e, _, _ in events]
check("SSE stream starts with meta", kinds[:1] == ["meta"], kinds)
if args.expect_llm:
    check("model answered: start, delta..., done", "start" in kinds and "delta" in kinds and kinds[-1] == "done", kinds)
    start = next(d for e, d, _ in events if e == "start")
    check("answer came from the local model", start["locality"] == "local" and start["provider"] == "ollama", start)
    t_meta, t_done = events[0][2], events[-1][2]
    check(
        "SSE is streamed, not buffered by the web proxy",
        t_done - t_meta > 0.3 and kinds.count("delta") > 1,
        f"meta at {t_meta:.2f}s, done at {t_done:.2f}s, deltas={kinds.count('delta')}",
    )
else:
    ok = kinds[-1] == "done" or (kinds[-1] == "error" and events[-1][1]["code"] in ("no_provider", "providers_failed"))
    check("chat answered, or reported in Uzbek that no model is available", ok, events[-1][:2])

status, full, _ = call(f"/api/chat/conversations/{conv['id']}")
roles = [m["role"] for m in full["messages"]]
check("history stored in PostgreSQL (user + assistant)", roles == ["user", "assistant"], roles)
if args.expect_llm:
    a = full["messages"][1]
    check(
        "stored answer has provider, model and tokens",
        a["status"] == "complete" and a["provider"] == "ollama" and a["content"] and a["output_tokens"],
        a,
    )

events = stream_message(conv["id"], "Mijoz JSHSHIR 31234567890123 bo‘yicha kredit tarixini tahlil qiling.")
meta = events[0][1]
check(
    "sensitive data -> conversation becomes local-only",
    meta["local_only"] is True and meta["route_reason"] == "privacy_sensitive_data",
    meta,
)
if args.expect_llm:
    start = next((d for e, d, _ in events if e == "start"), None)
    check("confidential turn answered locally", start is not None and start["locality"] == "local", start)

status, body, _ = call("/api/auth/logout", "POST")
check("logout", status == 204, status)
status, body, _ = call("/api/auth/me")
check("session revoked after logout", status == 401, status)

cleanup()
print("ALL PASSED")
