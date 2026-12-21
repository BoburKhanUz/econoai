"""Small HTTP/SSE client for the N-2/N-5 probe (API on localhost:8000, no proxy), plus the demo hypothesis."""

import http.cookiejar
import json
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

BASE = "http://localhost:8000"
ROOT = Path(__file__).resolve().parents[3]
HYPOTHESIS = {
    "statement": "Aholi jon boshiga investitsiyalar hududlar YHMini oshiradi",
    "y": "ln_YHM", "x_main": "ln_Investitsiya", "controls": ["Mehnat_ulushi"], "expected_sign": "+",
    "tool": "panel", "entity": "Hudud", "time": "Yil", "time_effects": True,
}  # same as scripts/demo_scenarios.py
QUESTION = "Hududlarda investitsiyalar samaradorligini oshirish uchun qanday choralar ko‘rish mumkin?"
COMPOSE = ["docker", "compose", "-p", "econoai", "exec", "-T", "api", "python", "-m", "app.cli"]


def cli(args: list[str], stdin: str | None = None) -> str:
    r = subprocess.run(COMPOSE + args, input=stdin, cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.strip() or r.stderr.strip()


class Client:
    def __init__(self):
        self.o = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )

    def _req(self, path, body=None, raw=None, accept="application/json"):
        if raw is not None:
            data, ctype = raw, "application/octet-stream"
        else:
            data, ctype = json.dumps(body).encode(), "application/json"
        return urllib.request.Request(
            BASE + path, data=data, method="POST", headers={"content-type": ctype, "accept": accept}
        )

    def json(self, path, body=None, raw=None, timeout=180):
        try:
            with self.o.open(self._req(path, body, raw), timeout=timeout) as r:
                return json.loads(r.read().decode() or "null")
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"{path}: HTTP {e.code} {e.read()[:300]!r}") from None

    def sse(self, path, body, timeout=1800):
        events, ev, data = [], None, []
        with self.o.open(self._req(path, body, accept="text/event-stream"), timeout=timeout) as r:
            for raw in r:
                line = raw.decode().rstrip("\r\n")
                if line.startswith("event:"):
                    ev = line[6:].strip()
                elif line.startswith("data:"):
                    data.append(line[5:].strip())
                elif not line and ev:
                    events.append((ev, json.loads("\n".join(data) or "null")))
                    ev, data = None, []
        return events
