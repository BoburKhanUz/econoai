"""Write demo/data/namuna_xojalik_2021_2024.xlsx: a SAMPLE farm for demo scenario 5 (profitability).

There is no openly licensed farm-level accounting data (revenue and costs by crop) for Uzbekistan, so this
workbook is made up and says so: the file name starts with «namuna», and its «Manba» sheet states that the
numbers are invented for the EconoAI demo and are not a real farm (CLAUDE.md rule 6). The numbers are fixed
(no random numbers) and the same as the profitability probe's test farm
(docs/audit/probes/profitability_probe.py): four crops × 2021–2024, thousand so‘m, rent is the fixed cost,
cotton turns loss-making in 2023–2024.

Run from services/api (pandas + openpyxl from the API environment):
    uv run python ../../scripts/make_demo_farm.py
"""

import pathlib

import pandas as pd

OUT = pathlib.Path(__file__).resolve().parents[1] / "demo/data/namuna_xojalik_2021_2024.xlsx"

# crop: (area ha, yield t/ha by year, price thousand so‘m/t by year, variable cost per ha by year)
CROPS = {
    "bug‘doy": (40, [5.0, 5.2, 4.8, 5.3], [3000, 3200, 3500, 3600], [11000, 11800, 12600, 13200]),
    "paxta": (30, [3.0, 2.9, 2.7, 2.6], [7000, 7300, 7400, 7500], [18000, 19000, 20000, 20800]),
    "sabzavot": (10, [25.0, 26.0, 24.0, 27.0], [1800, 1900, 2100, 2200], [28000, 30000, 32500, 34000]),
    "bog‘": (15, [8.0, 9.0, 7.5, 9.5], [4000, 4200, 4500, 4600], [20000, 21500, 23000, 24500]),
}
SHARES = {"urug": 0.12, "ogit": 0.28, "yoqilgi": 0.18, "ish_haqi": 0.30}  # of the variable cost per ha
RENT_PER_HA = 1200  # thousand so‘m per ha and year: the fixed cost

SOURCE = [
    ("Maydon", "Qiymat"),
    ("Manba", "NAMUNA — haqiqiy xo‘jalik emas. Raqamlar EconoAI namoyishi uchun o‘ylab topilgan."),
    ("Litsenziya", "EconoAI repozitoriysi bilan birga; haqiqiy ma’lumot sifatida ishlatmang"),
    ("Tayyorlagan", "scripts/make_demo_farm.py (tasodifiy son yo‘q, har safar bir xil)"),
    ("O‘lchov birligi", "pul — ming so‘m; maydon_ga — gektar; hosil_t — tonna"),
    ("tushum", "sotishdan tushgan daromad = hosil_t × narx"),
    ("urug, ogit, yoqilgi, ish_haqi", "o‘zgaruvchan xarajatlar (hosil hajmiga bog‘liq)"),
    ("ijara", "yer ijarasi — doimiy xarajat, gektariga 1200"),
]


def farm_frame() -> pd.DataFrame:
    rows = []
    for crop, (area, yields, prices, cost_ha) in CROPS.items():
        for i, year in enumerate(range(2021, 2025)):
            output = round(area * yields[i], 1)
            row = {"yil": year, "ekin": crop, "maydon_ga": area, "hosil_t": output, "tushum": output * prices[i]}
            variable = area * cost_ha[i]
            for item, share in SHARES.items():
                row[item] = round(variable * share / sum(SHARES.values()))
            row["ijara"] = area * RENT_PER_HA
            rows.append(row)
    return pd.DataFrame(rows)


def main() -> None:
    with pd.ExcelWriter(OUT, engine="openpyxl") as xw:
        farm_frame().to_excel(xw, sheet_name="Xo‘jalik (namuna)", index=False)
        pd.DataFrame(SOURCE[1:], columns=list(SOURCE[0])).to_excel(xw, sheet_name="Manba", index=False)
    print(f"wrote {OUT.relative_to(OUT.parents[2])}")


if __name__ == "__main__":
    main()
