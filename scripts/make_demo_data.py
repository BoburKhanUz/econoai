#!/usr/bin/env python3
"""Build the demo datasets in demo/data/ from official open statistics (no synthetic numbers).

Source: SIAT, the statistics portal of the Statistics Agency of the Republic of Uzbekistan
(https://siat.stat.uz), licence CC BY 4.0. Each indicator is downloaded from its public SDMX JSON file:
    https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_<id>.json

Indicators (annual, by region):
    660   Gross regional product per capita, current prices, thousand soums      (1.01.03.0003)
    1900  Investments in non-financial assets, billion soums                     (1.04.01.0023)
    246   Permanent population, thousand people                                  (2.01.02.0001)
    2835  Permanent population of working age, thousand people                   (2.01.02.3120)

Output:
    demo/data/hududlar_panel_2010_2025.xlsx   14 regions x 16 years (panel regression)
    demo/data/respublika_2010_2025.xlsx       Republic of Uzbekistan, one row per year (forecast)
Each workbook has the data on its first sheet and a "Manba" sheet: indicator names, codes, units,
the agency's notes, download URLs, retrieval date, licence and the formulas of the derived columns.

Run from services/api (needs pandas + openpyxl from the API environment):
    uv run python ../../scripts/make_demo_data.py [--out ../../demo/data]
"""

import argparse
import datetime as dt
import json
import math
import pathlib
import time
import urllib.request

import pandas as pd

UA = "EconoAI/0.1 (research prototype)"
URL = "https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_{id}.json"
PAGE = "https://siat.stat.uz/data/{id}/"
YEARS = list(range(2010, 2026))
REPUBLIC = "1700"

INDICATORS = {
    "YHM_aholi_boshiga": 660,
    "Investitsiya": 1900,
    "Aholi": 246,
    "Mehnatga_layoqatli": 2835,
}

COLUMN_NOTES = {
    "Hudud": "Hudud nomi (SIAT tasnifi bo‘yicha).",
    "Yil": "Yil.",
    "YHM_aholi_boshiga": "Aholi jon boshiga yalpi hududiy mahsulot, joriy narxlarda, ming so‘m (SIAT 660).",
    "Investitsiya": "Nomoliyaviy aktivlarga investitsiyalar hajmi, mlrd. so‘m (SIAT 1900).",
    "Aholi": "Doimiy aholi soni, ming kishi (SIAT 246).",
    "Mehnatga_layoqatli": "Mehnatga layoqatli yoshdagi doimiy aholi soni, ming kishi (SIAT 2835).",
    "Investitsiya_aholi_boshiga": "Hisoblangan: Investitsiya × 1000 / Aholi (ming so‘m kishi boshiga).",
    "Mehnat_ulushi": "Hisoblangan: Mehnatga_layoqatli / Aholi × 100 (foiz).",
    "ln_YHM": "Hisoblangan: ln(YHM_aholi_boshiga).",
    "ln_Investitsiya": "Hisoblangan: ln(Investitsiya_aholi_boshiga).",
}


def fetch(indicator: int) -> dict:
    req = urllib.request.Request(URL.format(id=indicator), headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 - fixed https URL
        payload = json.load(r)
    return payload[0]


def meta(block: dict) -> dict[str, str]:
    return {m["name_en"]: m["value_uz"] for m in block["metadata"]}


def by_region(block: dict) -> dict[str, dict]:
    """Rows of the 14 regions and the Republic (4-digit SOATO codes; districts have longer codes)."""
    return {str(r["Code"]): r for r in block["data"] if len(str(r["Code"])) == 4}


def value(row: dict, year: int) -> float:
    v = row.get(str(year))
    if v is None or v == "":
        raise SystemExit(f"Missing value: {row['Klassifikator']} {year}")
    return float(v)


def manba_sheet(blocks: dict[str, dict], retrieved: str, columns: list[str], scope: str) -> pd.DataFrame:
    rows = [
        ("Ma’lumot", scope),
        ("Manba", "O‘zbekiston Respublikasi Statistika agentligi, SIAT portali (https://siat.stat.uz)"),
        ("Litsenziya", "CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/) — manbani ko‘rsatish shart"),
        ("Yuklab olingan sana", retrieved),
        ("Tayyorlagan", "scripts/make_demo_data.py (EconoAI) — qiymatlar o‘zgartirilmagan, faqat hisoblangan "
         "ustunlar qo‘shilgan"),
        ("", ""),
    ]
    for col, block in blocks.items():
        m = meta(block)
        ind = INDICATORS[col]
        rows += [
            (f"{col}: nomi", m.get("Indicator name", "")),
            (f"{col}: kodi", m.get("Indicator identification number (code)", "")),
            (f"{col}: o‘lchov birligi", m.get("Unit of measurement", "")),
            (f"{col}: oxirgi o‘zgartirilgan", m.get("Last modified date", "")),
            (f"{col}: izoh", " ".join((m.get("Note") or "").split())),
            (f"{col}: sahifa", PAGE.format(id=ind)),
            (f"{col}: fayl", URL.format(id=ind)),
            ("", ""),
        ]
    rows += [("Ustunlar", "")] + [(c, COLUMN_NOTES[c]) for c in columns]
    rows += [
        ("", ""),
        ("Eslatma", "Aholi soni SIAT jadvalidagi yil ustunidan olingan (agentlik ma’lumotiga ko‘ra yil boshidagi "
         "doimiy aholi). Investitsiyalarning bir qismi hududlarga taqsimlanmagan (SIAT izohi)."),
    ]
    return pd.DataFrame(rows, columns=["Maydon", "Qiymat"])


def write(path: pathlib.Path, sheet: str, data: pd.DataFrame, manba: pd.DataFrame) -> None:
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        data.to_excel(xw, sheet_name=sheet, index=False)
        manba.to_excel(xw, sheet_name="Manba", index=False)
        for ws in xw.book.worksheets:
            for col in ws.columns:
                width = max(len(str(c.value or "")) for c in col)
                ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 90)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(pathlib.Path(__file__).resolve().parents[1] / "demo" / "data"))
    args = ap.parse_args()
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    blocks = {}
    for col, ind in INDICATORS.items():
        blocks[col] = fetch(ind)
        print(f"fetched {ind}: {meta(blocks[col]).get('Indicator name')}")
        time.sleep(1)
    retrieved = dt.date.today().isoformat()
    tables = {col: by_region(b) for col, b in blocks.items()}
    codes = sorted(set.intersection(*(set(t) for t in tables.values())))
    regions = [c for c in codes if c != REPUBLIC]
    if len(regions) != 14:
        raise SystemExit(f"Expected 14 regions, got {len(regions)}: {regions}")

    def record(code: str, year: int) -> dict:
        r = {col: value(tables[col][code], year) for col in INDICATORS}
        rec = {
            "Hudud": " ".join(tables["Aholi"][code]["Klassifikator"].split()),
            "Yil": year,
            **r,
            "Investitsiya_aholi_boshiga": round(r["Investitsiya"] * 1000 / r["Aholi"], 3),
            "Mehnat_ulushi": round(r["Mehnatga_layoqatli"] / r["Aholi"] * 100, 3),
        }
        rec["ln_YHM"] = round(math.log(rec["YHM_aholi_boshiga"]), 6)
        rec["ln_Investitsiya"] = round(math.log(rec["Investitsiya_aholi_boshiga"]), 6)
        return rec

    panel = pd.DataFrame([record(c, y) for c in regions for y in YEARS])
    republic = pd.DataFrame([record(REPUBLIC, y) for y in YEARS]).drop(columns=["Hudud"])

    write(
        out / "hududlar_panel_2010_2025.xlsx",
        "Hududlar",
        panel,
        manba_sheet(blocks, retrieved, list(panel.columns), "14 hudud × 2010–2025 yillar (panel)"),
    )
    write(
        out / "respublika_2010_2025.xlsx",
        "Respublika",
        republic,
        manba_sheet(blocks, retrieved, list(republic.columns), "O‘zbekiston Respublikasi, 2010–2025 yillar"),
    )
    print(f"panel: {len(panel)} rows, {panel['Hudud'].nunique()} regions; republic: {len(republic)} rows")
    print(f"written to {out}")


if __name__ == "__main__":
    main()
