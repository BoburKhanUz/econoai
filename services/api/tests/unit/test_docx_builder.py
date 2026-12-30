"""DOCX builder without a database: number format parity with the web UI, structure, highlighting."""

import io
import re
import shutil
import subprocess
from datetime import date

import numpy as np
import pandas as pd
import pytest
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH

from app.analysis.charts import render_chart
from app.analysis.tools import run_tool
from app.references.model import Reference
from app.references.styles import format_reference
from app.reports import labels as L
from app.reports.docx_builder import build_docx, format_value, uz_date
from app.reports.spec import AnswerBlock, ReportData, ResearchBlock, RunBlock, TextBlock


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "—"),
        (True, "ha"),
        (22, "22"),
        (2.0, "2"),
        (0.123456, "0.1235"),
        (3.222e-129, "3.222e-129"),
        (1234567.8, "1\u00a0234\u00a0568"),
        (-192968702558, "-192\u00a0968\u00a0702\u00a0558"),
        (999999.5, "999999.5"),
        (3e20, "3.000e+20"),
        (-0.00001234, "-1.234e-5"),
        (float("nan"), "—"),
        ("ARIMA(0, 1, 1)", "ARIMA(0, 1, 1)"),
    ],
)
def test_format_value_matches_web(value, expected):
    assert format_value(value) == expected


def test_uz_date():
    assert uz_date(date(2027, 1, 17)) == "2027-yil 17-yanvar"


def sample_report(style="apa") -> ReportData:
    rng = np.random.default_rng(1)
    df = pd.DataFrame({"yil": range(2000, 2020), "v": np.cumsum(rng.normal(1, 0.5, 20))})
    params = {"value": "v", "time": "yil", "horizon": 3}
    result = run_tool("forecast", df, params)
    png = render_chart("forecast", result.model_dump(mode="json"), params, lambda: df, "png")
    ref = Reference(
        type="article", title="T", year=2020, container="J", volume="1", pages="1-2", doi="10.1/x"
    )
    return ReportData(
        title="Sinov hisoboti",
        author="Muallif",
        style=style,
        created=date(2026, 12, 19),
        blocks=[
            TextBlock(heading="Kirish", body="Birinchi xatboshi.\n\nIkkinchi **muhim** xatboshi."),
            RunBlock(
                heading="Prognoz",
                tool="forecast",
                params=params,
                result=result,
                dataset_title="Namuna qator",
                dataset_source="upload",
                dataset_rows=20,
                dataset_filename="qator.csv",
                provenance={"is_sample": True},
                chart_png=png,
                chart_name="Prognoz va ishonch oralig‘i",
                interpretation="Prognoz 1.5 va 10.25 atrofida; 0.25 emas.",
                interpretation_meta=None,
            ),
        ],
        references=[format_reference(ref, style)],
    )


def test_builder_structure_and_unchecked_interpretation():
    doc = Document(io.BytesIO(build_docx(sample_report())))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "NAMUNA MA’LUMOT — haqiqiy kuzatuv emas" in text
    assert "Foydalanuvchi yuklagan fayl: qator.csv." in text
    assert "Bu sharhdagi raqamlar tekshirilmagan." in text
    assert L.METHOD_NOTE in text and L.SOURCES_NOTE not in text  # computed by the program, no papers
    assert len(doc.inline_shapes) == 1
    assert doc.sections[0].page_width.cm == pytest.approx(21.0, abs=0.01)
    footer_xml = doc.sections[0].footer.paragraphs[0]._p.xml
    assert "PAGE" in footer_xml


def test_highlight_does_not_match_inside_other_numbers():
    data = sample_report()
    data.blocks[1].interpretation_meta = {
        "check": {"checked": 3, "verified": ["1.5"], "unverified": ["0.25"]}
    }
    doc = Document(io.BytesIO(build_docx(data)))
    marked = [r.text for p in doc.paragraphs for r in p.runs if r.font.highlight_color is not None]
    assert marked == ["0.25"]  # "10.25" is left alone


def test_bold_and_italic_markdown_become_runs():
    data = sample_report()
    data.blocks[0].body = "Bu **muhim** va *asosiy* omil; 2*3 va 4 * 5 o‘zgarmaydi."
    doc = Document(io.BytesIO(build_docx(data)))
    para = next(p for p in doc.paragraphs if "omil" in p.text)
    assert para.text == "Bu muhim va asosiy omil; 2*3 va 4 * 5 o‘zgarmaydi."
    assert [r.text for r in para.runs if r.bold] == ["muhim"]
    assert [r.text for r in para.runs if r.italic] == ["asosiy"]


@pytest.mark.docx_render
@pytest.mark.parametrize("style", ["apa", "gost"])
def test_libreoffice_opens_report(tmp_path, style):
    """Acceptance check: the file converts in LibreOffice headless (run with `-m docx_render`)."""
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    assert soffice, "LibreOffice (soffice) is required for -m docx_render"
    src = tmp_path / f"report_{style}.docx"
    src.write_bytes(build_docx(sample_report(style)))
    subprocess.run(  # noqa: S603 - fixed arguments, our own file
        [
            soffice,
            "--headless",
            f"-env:UserInstallation=file://{tmp_path}/lo",
            "--convert-to",
            "pdf",
            "--outdir",
            str(tmp_path),
            str(src),
        ],
        check=True,
        timeout=180,
        capture_output=True,
    )
    pdf_path = tmp_path / f"report_{style}.pdf"
    pdf = pdf_path.read_bytes()
    assert pdf.startswith(b"%PDF")
    assert len(re.findall(rb"/Type\s*/Page(?!s)", pdf)) >= 2
    pdftotext = shutil.which("pdftotext")
    assert pdftotext, "poppler-utils (pdftotext) is required for -m docx_render"
    text = subprocess.run(  # noqa: S603
        [pdftotext, "-layout", str(pdf_path), "-"], check=True, capture_output=True, text=True
    ).stdout
    assert "Sinov hisoboti" in text
    assert "1-rasm. Prognoz va ishonch oralig‘i" in text
    assert "Foydalanilgan adabiyotlar" in text


SIAT_PROV = {
    "source": "siat",
    "declared_in": "Manba",
    "publisher": "O‘zbekiston Respublikasi Statistika agentligi",
    "title": "SIAT portali",
    "url": "https://siat.stat.uz",
    "license": "CC BY 4.0",
    "license_url": "https://creativecommons.org/licenses/by/4.0/",
    "retrieved_at": "2026-12-19",
    "indicators": {"9.99.99.0001": "Sinov ko‘rsatkichi"},
    "pages": ["https://siat.stat.uz/data/1/"],
    "prepared_note": "sinov — hisoblangan ustun qo‘shilgan",
    "long_format": False,
    "is_sample": False,
}


def siat_report(prov: dict) -> ReportData:
    data = sample_report()
    block = data.blocks[1]
    block.provenance = prov
    block.dataset_filename = "hududlar.xlsx"
    block.citation = "(O‘zbekiston Respublikasi Statistika agentligi, 2026)"
    return data


def test_siat_source_is_attributed_with_licence_and_changes():
    """R-5 / CC BY 4.0: creator, title, URL, licence with link, retrieval date and the changes made."""
    doc = Document(io.BytesIO(build_docx(siat_report(SIAT_PROV))))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert (
        "Ma’lumot manbai: «Namuna qator», 20 qator. O‘zbekiston Respublikasi Statistika agentligi, "
        "SIAT portali (https://siat.stat.uz); litsenziya: CC BY 4.0 "
        "(https://creativecommons.org/licenses/by/4.0/) "
        "(O‘zbekiston Respublikasi Statistika agentligi, 2026)."
    ) in text
    assert "Manba yuklangan fayldagi «Manba» varag‘ida ko‘rsatilgan (fayl: hududlar.xlsx)" in text
    assert "Ko‘rsatkichlar: 9.99.99.0001 — Sinov ko‘rsatkichi" in text
    assert "Ko‘rsatkich sahifalari: https://siat.stat.uz/data/1/" in text
    assert "Olingan sana: 2026-12-19" in text
    changes = next(p.text for p in doc.paragraphs if p.text.startswith("O‘zgartirishlar:"))
    assert "tozalagan" in changes and "CSV" in changes and "uzun format" not in changes
    assert changes.endswith("Fayl tayyorlovchisi izohi: «sinov — hisoblangan ustun qo‘shilgan».")
    assert "Foydalanuvchi yuklagan fayl" not in text and "NAMUNA" not in text


def test_siat_long_format_is_listed_as_a_change_and_minimal_provenance_renders():
    prov = {
        k: v
        for k, v in SIAT_PROV.items()
        if k not in ("indicators", "pages", "retrieved_at", "prepared_note")
    }
    doc = Document(io.BytesIO(build_docx(siat_report({**prov, "long_format": True}))))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "litsenziya: CC BY 4.0" in text and "Olingan sana" not in text
    assert "yillar ustunlardan uzun formatga (obyekt × yil) o‘tkazilgan." in text


def test_siat_connector_import_is_attributed_without_an_uploaded_file():
    """ADR-019: a dataset imported by the SIAT connector names the open JSON files, not a «Manba» sheet."""
    prov = {k: v for k, v in SIAT_PROV.items() if k not in ("declared_in", "prepared_note", "long_format")}
    prov |= {
        "via": "siat_api",
        "request_urls": ["https://api.siat.stat.uz/media/uploads/sdmx/sdmx_data_1.json"],
    }
    data = siat_report(prov)
    data.blocks[1].dataset_filename = None
    text = "\n".join(p.text for p in Document(io.BytesIO(build_docx(data))).paragraphs)
    assert "SIAT portali (https://siat.stat.uz); litsenziya: CC BY 4.0" in text
    assert "Ma’lumot SIAT portali e’lon qilgan ochiq JSON fayllardan EconoAI orqali olingan" in text
    assert "yuklangan fayldagi" not in text and "faylni o‘qib tozalagan" not in text
    assert "Ko‘rsatkich sahifalari: https://siat.stat.uz/data/1/" in text
    changes = next(p for p in text.split("\n") if p.startswith("O‘zgartirishlar:"))
    assert changes.endswith("qiymatlar o‘zgartirilmagan.")


def test_upload_without_provenance_still_renders_as_before():
    data = sample_report()
    data.blocks[1].provenance = None
    text = "\n".join(p.text for p in Document(io.BytesIO(build_docx(data))).paragraphs)
    assert "Foydalanuvchi yuklagan fayl: qator.csv." in text
    assert "SIAT" not in text and "O‘zgartirishlar" not in text


def test_official_figures_of_a_region_are_a_table_with_licence_and_links():
    """Invented numbers: only the shape of `regional_figures` is checked."""
    data = sample_report()
    data.blocks = [
        ResearchBlock(
            heading="Chuqur tadqiqot",
            parts=[],
            ok=True,
            statistics={
                "publisher": "Namuna qo‘mita",
                "license": "CC BY 4.0",
                "license_url": "https://example.org/license",
                "regions": ["Namuna viloyati"],
                "retrieved_at": "2026-12-30T00:00:00Z",
                "table": {
                    "header": ["Ko‘rsatkich", "Yil", "Namuna viloyati", "O‘zbekiston"],
                    "rows": [
                        {"url": "https://example.org/1", "cells": ["Ulush, foizda", "2025", "30", "40"]}
                    ],
                },
                "notes": ["Namuna izoh"],
            },
        )
    ]
    doc = Document(io.BytesIO(build_docx(data)))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert L.FIGURES_HEADING in text and "Namuna izoh" in text
    assert "Namuna qo‘mita, SIAT (CC BY 4.0, https://example.org/license), olingan sana: 2026-12-30" in text
    assert "https://example.org/1" in text
    assert "mosligi tekshirilmagan" in text  # the check is not called more than it is
    cells = [[c.text for c in row.cells] for t in doc.tables for row in t.rows]
    assert ["Ulush, foizda", "2025", "30", "40"] in cells


def test_an_answer_with_a_table_numbered_steps_and_a_link():
    text = (
        "### 1-masala\n\nShart.\n\n| Ko‘rsatkich | Qiymat |\n|---|---:|\n| **Maydon** | 40 |\n"
        "| Hosil | 212 |\n"
        "\n1. **Hosil** = 40 × 53 / 10 = **212 t**\n2. Ikkinchi\n\n- [1458](https://siat.stat.uz/data/1458/)"
    )
    block = AnswerBlock(heading="Savol", text=text, label=L.ANSWER_LABELS["practice"])
    doc = Document(io.BytesIO(build_docx(ReportData("T", "", "apa", date(2026, 12, 30), [block]))))
    assert [[c.text for c in r.cells] for r in doc.tables[0].rows] == [
        ["Ko‘rsatkich", "Qiymat"],
        ["Maydon", "40"],
        ["Hosil", "212"],
    ]
    aligned = [c.paragraphs[0].alignment for c in doc.tables[0].rows[1].cells]
    assert aligned == [None, WD_ALIGN_PARAGRAPH.RIGHT]
    lines = [p.text for p in doc.paragraphs]
    assert "1. Hosil = 40 × 53 / 10 = 212 t" in lines and "2. Ikkinchi" in lines
    assert "1458 (https://siat.stat.uz/data/1458/)" in lines
    assert not any("|" in x for x in lines)
