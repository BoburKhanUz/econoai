"""R-5: a workbook is recorded as SIAT data (CC BY 4.0) only from an explicit «Manba» sheet declaration.

Synthetic workbooks (rule 6) plus the committed demo files, which must be recognised."""

import io
from datetime import datetime
from pathlib import Path

import pytest
from openpyxl import Workbook

from app.datasets.declared_source import (
    CC_BY_4_URL,
    SIAT_PUBLISHER,
    SIAT_URL,
    read_declared_source,
    report_line,
)

DEMO = Path(__file__).resolve().parents[4] / "demo" / "data"
SIAT_SOURCE = "O‘zbekiston Respublikasi Statistika agentligi, SIAT portali (https://siat.stat.uz)"
CC_BY = "CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/) — manbani ko‘rsatish shart"


def workbook(manba: list[tuple] | None, sheet_name: str = "Manba", columns=("Hudud", "Yil", "X")) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws.append(list(columns))
    ws.append(["A", 2020, 1.5])
    if manba is not None:
        ms = wb.create_sheet(sheet_name)
        ms.append(["Maydon", "Qiymat"])
        for row in manba:
            ms.append(list(row))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def siat_rows(**override) -> list[tuple]:
    rows = {
        "Manba": SIAT_SOURCE,
        "Litsenziya": CC_BY,
        "Yuklab olingan sana": "2026-12-19",
        "Tayyorlagan": "sinov skripti — faqat hisoblangan ustun qo‘shilgan",
    }
    rows.update(override)
    out = [(k, v) for k, v in rows.items() if v is not None]
    out += [
        ("", ""),
        ("X: nomi", "Sinov ko‘rsatkichi"),
        ("X: kodi", "9.99.99.0001"),
        ("X: sahifa", "https://siat.stat.uz/data/1/"),
        ("Y: kodi", "9.99.99.0002"),
        ("Y: sahifa", "https://example.org/not-siat"),
    ]
    return out


def test_declared_siat_workbook_gets_provenance():
    prov = read_declared_source(workbook(siat_rows()))
    assert prov is not None
    assert prov["source"] == "siat" and prov["declared_in"] == "Manba"
    # fixed constants, not copied from the file
    assert prov["publisher"] == SIAT_PUBLISHER and prov["url"] == SIAT_URL
    assert prov["license"] == "CC BY 4.0" and prov["license_url"] == CC_BY_4_URL
    assert prov["retrieved_at"] == "2026-12-19"
    assert prov["indicators"] == {"9.99.99.0001": "Sinov ko‘rsatkichi", "9.99.99.0002": ""}
    assert prov["pages"] == ["https://siat.stat.uz/data/1/"]  # non-SIAT links are not taken
    assert prov["prepared_note"].startswith("sinov skripti")
    assert prov["is_sample"] is False
    line = report_line(prov)
    assert "SIAT portali (https://siat.stat.uz)" in line and "CC BY 4.0" in line and "«Manba»" in line


def test_date_cell_and_sheet_name_case():
    prov = read_declared_source(
        workbook(siat_rows(**{"Yuklab olingan sana": datetime(2026, 5, 1)}), sheet_name="MANBA")
    )
    assert prov is not None and prov["retrieved_at"] == "2026-05-01" and prov["declared_in"] == "MANBA"


@pytest.mark.parametrize(
    "rows",
    [
        siat_rows(Litsenziya=None),  # licence not declared
        siat_rows(Litsenziya="CC BY-NC 4.0"),  # another licence
        siat_rows(Litsenziya="CC BY-SA 4.0"),
        siat_rows(Manba="Shaxsiy so‘rovnoma, 2025"),  # another source
        siat_rows(Manba="Statistika agentligi"),  # SIAT portal not named
    ],
    ids=["no-licence", "by-nc", "by-sa", "other-source", "no-siat-url"],
)
def test_incomplete_or_other_declaration_is_not_siat(rows):
    assert read_declared_source(workbook(rows)) is None


def test_no_declaration_means_no_provenance():
    # SIAT-like column names alone are not a signal (could be the user's own table)
    assert read_declared_source(workbook(None, columns=("Hudud", "Yil", "YHM_aholi_boshiga"))) is None
    assert read_declared_source(workbook(siat_rows(), sheet_name="Izoh")) is None
    assert read_declared_source(b"Hudud;Yil\nA;2020\n") is None  # CSV
    assert read_declared_source(b"PK\x03\x04broken") is None


@pytest.mark.parametrize("name", ["hududlar_panel_2010_2025.xlsx", "respublika_2010_2025.xlsx"])
def test_committed_demo_files_are_recognised(name):
    prov = read_declared_source((DEMO / name).read_bytes())
    assert prov is not None and prov["source"] == "siat"
    assert len(prov["indicators"]) == 4 and all(p.startswith(SIAT_URL + "/data/") for p in prov["pages"])
    assert prov["retrieved_at"][:4].isdigit()
