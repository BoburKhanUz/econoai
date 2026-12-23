#!/usr/bin/env python3
"""Fill the connector cache with the demo's fixed queries, so the demo also works without internet
(stdlib only; run it the day before, with internet, against the running stack).

It goes through the same web proxy and API endpoints as the UI, so the cache keys are exactly the ones the
demo will use:
  - academic search (all configured sources) for the fixed English queries, 10 results, no year filter;
  - Crossref metadata for the DOIs of those results (saved to the temporary user's library, then removed);
  - OpenAlex trend and works for the topic assistant (the stream is closed before the model writes,
    so no LLM time is spent);
  - SIAT (stat.uz, ADR-019): the indicator catalogue and the data files of the demo indicators, through
    the indicator card endpoint, which reads the same cache entry as the import. No dataset is created.
Everything cached is a real API response with provenance (source, retrieved_at); nothing is generated.
When the network is down later, the API serves these rows even after their TTL (stale-if-error,
up to 30 days), marked "keshdan".

Not covered here: the AI query builder and deep research ask the model for new search phrases, which
cannot be cached in advance. Run deep research the day before under the demo account (it is saved),
and type the fixed queries below into the search box (docs/user-guide/namoyish-kuni.md).

Usage: python3 scripts/warm_cache.py [--base http://localhost:3000] [--extra "another query" ...]
                                    [--siat 1299 1326 ...]
"""

import argparse
import http.cookiejar
import json
import pathlib
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]

# Same constants as scripts/demo_scenarios.py (scenario 1 and 4).
SEARCH_TEXTS = ["money supply inflation", "regional investment economic growth Uzbekistan"]
TOPICS = [
    (
        "O‘zbekiston hududlarida investitsiyalar va iqtisodiy o‘sish",
        "regional investment economic growth Uzbekistan",
    )
]
# Scenario 2, optional live SIAT step (docs/user-guide/namoyish-senariylari.md): regional GRP and fixed
# capital investment. The catalogue is cached by the search; each data file by its indicator card.
SIAT_SEARCH = "yalpi hududiy mahsulot"
SIAT_IDS = [1299, 1326]
LIMIT = 10  # the search page's default
DOIS_PER_QUERY = 10

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="http://localhost:3000")
ap.add_argument("--extra", nargs="*", default=[], help="more English search texts to cache")
ap.add_argument(
    "--siat",
    nargs="*",
    type=int,
    default=SIAT_IDS,
    help="SIAT indicator ids to cache (siat.stat.uz/data/<id>/); default: the demo's; none: skip SIAT",
)
args = ap.parse_args()


class Client:
    def __init__(self, base: str):
        self.base = base
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )

    def call(self, path, method="GET", body=None, timeout=180):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            self.base + path, data=data, method=method, headers={"content-type": "application/json"}
        )
        try:
            r = self.opener.open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            r = e
        payload = r.read()
        return r.status, (
            json.loads(payload.decode())
            if payload and "json" in r.headers.get("content-type", "")
            else payload
        )

    def sse_until(self, path, body, stop_stage, timeout=600):
        """Read the event stream until `stage: stop_stage`, then close it (the server stops the generator)."""
        req = urllib.request.Request(
            self.base + path,
            data=json.dumps(body).encode(),
            method="POST",
            headers={"content-type": "application/json", "accept": "text/event-stream"},
        )
        events, event, data = [], None, []
        with self.opener.open(req, timeout=timeout) as r:
            for raw in r:
                line = raw.decode().rstrip("\r\n")
                if line.startswith("event: "):
                    event = line[7:]
                elif line.startswith("data: "):
                    data.append(line[6:])
                elif line == "" and event:
                    payload = json.loads("\n".join(data)) if data else {}
                    events.append((event, payload))
                    if event == "error" or (event == "stage" and payload.get("stage") == stop_stage):
                        break
                    event, data = None, []
        return events


def compose_cli(*cli_args, stdin=""):
    return subprocess.run(
        ["docker", "compose", "exec", "-T", "api", "python", "-m", "app.cli", *cli_args],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=120,
        cwd=ROOT,
    )


def warm_siat(c: Client, ids: list[int]) -> int:
    """Catalogue + one data file per id; OK only for a live answer (a stale copy is not a fresh cache)."""
    problems = 0
    q = urllib.parse.quote(SIAT_SEARCH)
    status, res = c.call(f"/api/datasets/siat/indicators?q={q}&limit=5")
    if status != 200:
        print(f"FAIL  siat catalogue: HTTP {status} {res}")
        return 1
    cat = res["catalog"]
    fresh = not cat["stale"]
    print(
        f"{'OK  ' if fresh else 'WARN'}  siat catalogue: {cat['count']} indicators, "
        f"retrieved {cat['retrieved_at']}" + ("" if fresh else " (stale copy: portal did not answer)")
    )
    problems += 0 if fresh else 1
    for i in ids:
        status, d = c.call(f"/api/datasets/siat/indicators/{i}")
        if status != 200:
            detail = d.get("detail") if isinstance(d, dict) else d
            print(f"FAIL  siat {i}: HTTP {status} {detail}")
            problems += 1
            continue
        fresh = not d["stale"]
        print(
            f"{'OK  ' if fresh else 'WARN'}  siat {i} {d['name']!r}: {d['periods']} periods "
            f"({d['first_period']}–{d['last_period']}), {len(d['items'])} items, "
            f"retrieved {d['retrieved_at']}" + ("" if fresh else " (stale copy: portal did not answer)")
        )
        problems += 0 if fresh else 1
    return problems


def main() -> int:
    email = f"warm-{secrets.token_hex(4)}@example.invalid"
    password = secrets.token_urlsafe(18)
    r = compose_cli(
        "create-user", "--email", email, "--name", "Kesh", "--password-stdin", stdin=password + "\n"
    )
    if r.returncode != 0:
        print(f"FAIL  create-user: {r.stderr.strip()}")
        return 1
    c, problems, saved = Client(args.base), 0, []
    try:
        status, me = c.call("/api/auth/login", "POST", {"email": email, "password": password})
        if status != 200:
            print(f"FAIL  login: {me}")
            return 1
        for text in SEARCH_TEXTS + args.extra:
            status, res = c.call("/api/search", "POST", {"text": text, "limit": LIMIT})
            if status == 200 and any(s["status"] in ("unavailable", "rate_limited") for s in res["sources"]):
                time.sleep(5)  # one retry for busy sources; the others answer from the fresh cache
                status, res = c.call("/api/search", "POST", {"text": text, "limit": LIMIT})
            if status != 200:
                print(f"FAIL  search {text!r}: HTTP {status} {res}")
                problems += 1
                continue
            states = ", ".join(
                f"{s['source']}={s['status']}" + ("/kesh" if s.get("cached") else "") for s in res["sources"]
            )
            live_ok = [s for s in res["sources"] if s["status"] == "ok" and not s.get("stale")]
            print(f"{'OK  ' if live_ok else 'WARN'}  search {text!r}: {len(res['works'])} works ({states})")
            problems += 0 if live_ok else 1
            works = [m["work"] for m in res["works"] if m["work"].get("doi")][:DOIS_PER_QUERY]
            enriched = not_crossref = 0
            for w in works:
                status, item = c.call("/api/library", "POST", {"work": w})
                if status in (200, 201):
                    saved.append(item["id"])
                    meta = item.get("meta_provenance") or {}
                    enriched += meta.get("basis") == "crossref_doi"
                    # bad_request = Crossref does not know the DOI (e.g. Zenodo/arXiv DOIs are DataCite's)
                    not_crossref += meta.get("enrichment_error") == "crossref: bad_request"
                    if meta.get("basis") != "crossref_doi":
                        print(f"        {w['doi']}: {meta.get('enrichment_error') or meta.get('basis')}")
            failed = len(works) - enriched - not_crossref
            print(
                f"{'OK  ' if not failed else 'WARN'}  crossref: {enriched}/{len(works)} DOI cached"
                + (
                    f", {not_crossref} not registered at Crossref (search metadata is used)"
                    if not_crossref
                    else ""
                )
            )
            problems += 1 if failed else 0
        for area, search_text in TOPICS:
            events = c.sse_until("/api/research/topics", {"area": area, "search_text": search_text}, "write")
            stages = [d.get("stage") for e, d in events if e == "stage"]
            errors = [d for e, d in events if e == "error"]
            ok = "write" in stages and not errors
            print(
                f"{'OK  ' if ok else 'FAIL'}  topics {search_text!r}: stages {stages}"
                + (f" error {errors}" if errors else "")
            )
            problems += 0 if ok else 1
        if args.siat:
            problems += warm_siat(c, args.siat)
    finally:
        for item_id in saved:
            c.call(f"/api/library/{item_id}", "DELETE")
        r = compose_cli("delete-user", "--email", email)
        print(
            ("OK    " if r.returncode == 0 else "WARN  ")
            + "temporary user and its library removed (cache kept)"
        )
    print("RESULT: cache warmed" if not problems else f"RESULT: {problems} problem(s), see above")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
