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

from app.analysis.charts import render_chart
from app.analysis.tools import run_tool
from app.references.model import Reference
from app.references.styles import format_reference
from app.reports.docx_builder import build_docx, format_value, uz_date
from app.reports.spec import ReportData, RunBlock, TextBlock


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "—"),
        (True, "ha"),
        (22, "22"),
        (2.0, "2"),
        (0.123456, "0.1235"),
        (3.222e-129, "3.222e-129"),
        (1234567.8, "1.235e+6"),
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
