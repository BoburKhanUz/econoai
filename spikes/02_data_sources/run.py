"""Spike 02: economic data sources, ORCID and Scopus behaviour without a key.

Every check makes a real HTTP request and records status, latency and a small
real sample. Nothing is mocked. Re-run from your own machine (Uzbekistan IP)
to compare, because some hosts block datacenter IPs or fail intermittently.

Usage: python run.py [--out results.json] [--retries 3]
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone

import requests

UA = {"User-Agent": "EconoAI-spike/0.1 (research prototype)"}


def get(url, retries, **kw):
    attempts = []
    for i in range(retries):
        t = time.perf_counter()
        try:
            r = requests.get(url, headers={**UA, **kw.pop("headers", {})}, timeout=60, **kw)
            attempts.append({"status": r.status_code, "seconds": round(time.perf_counter() - t, 2)})
            if r.status_code < 500:
                return r, attempts
        except requests.RequestException as e:
            attempts.append({"error": type(e).__name__, "seconds": round(time.perf_counter() - t, 2)})
        time.sleep(2 ** i)
    return None, attempts


def worldbank(r):
    meta, rows = r.json()
    return {"last_updated": meta.get("lastupdated"),
            "sample": [(x["date"], x["value"]) for x in rows[:5]]}


def siat_series(r):
    d = r.json()[0]
    meta = {m["name_en"]: m.get("value_en") for m in d["metadata"]}
    row = d["data"][0]
    years = {k: v for k, v in row.items() if k[:2] in ("19", "20")}
    return {"indicator": meta.get("Indicator name"), "unit": meta.get("Unit of measurement"),
            "source_org": meta.get("Name of the organization that carried out the calculation"),
            "last_modified": meta.get("Last modified date"),
            "area": row.get("Klassifikator_en"), "last5": dict(list(years.items())[-5:])}


def siat_catalog(r):
    leaves = []

    def walk(o):
        kids = [c for v in o.values() if isinstance(v, list) for c in v if isinstance(c, dict)]
        if not kids:
            leaves.append(o)
        for c in kids:
            walk(c)

    for top in r.json():
        walk(top)
    periods = {}
    for x in leaves:
        periods[x.get("period")] = periods.get(x.get("period"), 0) + 1
    return {"indicators": len(leaves), "by_period": periods,
            "languages": [k for k in ("name_uz", "name_uzc", "name_ru", "name_en") if k in leaves[0]]}


def cbu(r):
    x = r.json()[0]
    return {"ccy": x["Ccy"], "rate": x["Rate"], "date": x["Date"]}


def imf_dataflows(r):
    flows = r.json()["data"]["dataflows"]
    return {"dataflows": len(flows), "sample_ids": [f.get("id") for f in flows[:5]]}


def orcid(r):
    return {"work_groups": len(r.json().get("group", []))}


def scopus(r):
    return {"body": r.json()}


CHECKS = [
    ("worldbank_cpi_uzb", "https://api.worldbank.org/v2/country/UZB/indicator/FP.CPI.TOTL.ZG?format=json&per_page=5", {}, worldbank),
    ("worldbank_gdp_growth_uzb", "https://api.worldbank.org/v2/country/UZB/indicator/NY.GDP.MKTP.KD.ZG?format=json&per_page=5", {}, worldbank),
    ("siat_catalog", "https://api.siat.stat.uz/sdmx/json/", {}, siat_catalog),
    ("siat_gdp_growth_582", "https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_582.json", {}, siat_series),
    ("cbu_usd_rate", "https://cbu.uz/uz/arkhiv-kursov-valyut/json/USD/", {}, cbu),
    ("imf_sdmx_dataflows", "https://api.imf.org/external/sdmx/2.1/dataflow", {"headers": {"Accept": "application/json"}}, imf_dataflows),
    ("imf_datamapper_legacy", "https://www.imf.org/external/datamapper/api/v1/PCPIPCH/UZB", {}, lambda r: {"len": len(r.text)}),
    ("orcid_public_test_record", "https://pub.orcid.org/v3.0/0000-0002-1825-0097/works", {"headers": {"Accept": "application/json"}}, orcid),
    ("scopus_search_no_key", "https://api.elsevier.com/content/search/scopus?query=TITLE-ABS-KEY(inflation)", {"headers": {"Accept": "application/json"}}, scopus),
    ("scopus_serial_title_no_key", "https://api.elsevier.com/content/serial/title/issn/0022-1996?view=CITESCORE", {"headers": {"Accept": "application/json"}}, scopus),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results.json")
    ap.add_argument("--retries", type=int, default=3)
    a = ap.parse_args()
    out = {"run_at": datetime.now(timezone.utc).isoformat(), "checks": {}}
    for name, url, kw, parse in CHECKS:
        r, attempts = get(url, a.retries, **kw)
        entry = {"url": url, "attempts": attempts, "status": r.status_code if r is not None else None}
        if r is not None and r.ok:
            try:
                entry["parsed"] = parse(r)
            except Exception as e:  # noqa: BLE001
                entry["parse_error"] = f"{type(e).__name__}: {e}"[:200]
        elif r is not None:
            entry["body_head"] = r.text[:200]
            if "scopus" in name:
                entry["parsed"] = parse(r)
        out["checks"][name] = entry
        print(f"{name:28} status={entry['status']} attempts={attempts}", flush=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
