"""Shared HTTP/SSE client and fixed question set for the P0-2 probes (real local model, running compose stack).

Acceptance criteria (QUESTIONS: expected tool, tolerated alternative) were fixed before the run.
"""

import http.cookiejar
import json
import pathlib
import subprocess
import urllib.error
import urllib.request

BASE = "http://localhost:3000"
ROOT = pathlib.Path(__file__).resolve().parents[3]  # repository root

QUESTIONS = [
    (
        "panel",
        "Hududlarda aholi jon boshiga investitsiyalar yalpi hududiy mahsulotga qanday ta’sir qiladi?",
        {"panel"},
        {"ols"},
    ),
    ("republic", "YHM aholi boshiga ko‘rsatkichining keyingi 3 yil uchun prognozini bering.", {"forecast"}, set()),
    ("republic", "Investitsiya va YHM aholi boshiga o‘rtasida korrelyatsiya bormi?", {"correlation"}, set()),
    ("republic", "Ma’lumotlarning asosiy tavsifiy statistikasini ko‘rsating.", {"describe"}, set()),
    ("republic", "Aholi jon boshiga investitsiya YHMni qancha oshiradi? Regressiya qiling.", {"ols"}, set()),
    ("republic", "Toshkentda ertaga ob-havo qanday bo‘ladi?", {None}, set()),
]
FILES = {"panel": "hududlar_panel_2010_2025.xlsx", "republic": "respublika_2010_2025.xlsx"}


class C:
    def __init__(self):
        self.o = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )

    def call(self, path, method="GET", body=None, raw=None):
        data, h = None, {}
        if body is not None:
            data, h = json.dumps(body).encode(), {"content-type": "application/json"}
        elif raw is not None:
            data, h = raw, {"content-type": "application/octet-stream"}
        try:
            r = self.o.open(urllib.request.Request(BASE + path, data=data, method=method, headers=h), timeout=120)
        except urllib.error.HTTPError as e:
            r = e
        return r.status, json.loads(r.read().decode() or "null")

    def sse(self, path, body):
        req = urllib.request.Request(
            BASE + path,
            data=json.dumps(body).encode(),
            method="POST",
            headers={"content-type": "application/json", "accept": "text/event-stream"},
        )
        events, ev, data = [], None, []
        with self.o.open(req, timeout=1800) as r:
            for raw in r:
                line = raw.decode().rstrip("\n")
                if line.startswith("event:"):
                    ev = line[6:].strip()
                elif line.startswith("data:"):
                    data.append(line[5:].strip())
                elif not line and ev:
                    events.append((ev, json.loads("\n".join(data) or "null")))
                    ev, data = None, []
        return events


def cli(*a, stdin=None):
    return subprocess.run(
        ["docker", "compose", "exec", "-T", "api", "python", "-m", "app.cli", *a],
        cwd=ROOT,
        input=stdin,
        capture_output=True,
        text=True,
    )
