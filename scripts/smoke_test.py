#!/usr/bin/env python3
"""End-to-end smoke test of the running stack, through the web proxy (stdlib only).

Checks: web page served -> /api/health via proxy -> status reports database, pgvector
and worker ok -> a ping job is processed by the worker.

Usage: python3 scripts/smoke_test.py [--base http://localhost:3000] [--timeout 90]
"""

import argparse
import json
import sys
import time
import urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="http://localhost:3000")
ap.add_argument("--timeout", type=int, default=90)
args = ap.parse_args()
# Never route localhost through an HTTP proxy that may be set in the environment.
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def get(path, method="GET"):
    r = opener.open(urllib.request.Request(args.base + path, method=method), timeout=10)
    body = r.read().decode()
    if "json" in r.headers.get("content-type", ""):
        return r.status, json.loads(body)
    return r.status, body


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
    print(f"FAIL  {desc}  (last: {last})")
    sys.exit(1)


def page_served():
    status, body = get("/")
    return status == 200 and "EconoAI" in body, status


def health_via_proxy():
    status, body = get("/api/health")
    return status == 200 and body == {"status": "ok"}, body


def component_ok(name):
    def check():
        _, body = get("/api/system/status")
        return body.get(name, {}).get("status") == "ok", body.get(name)

    return check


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
print("ALL PASSED")
