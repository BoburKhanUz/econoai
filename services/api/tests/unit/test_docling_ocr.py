"""Real OCR of a scanned (image-only) PDF with Docling + Tesseract (ADR-020). Runs only where the `docs` extra
and Tesseract with the uzb, uzb_cyrl, rus and eng language files are installed: the worker image and the CI
documents job (`apt-get install tesseract-ocr tesseract-ocr-uzb tesseract-ocr-uzb-cyrl tesseract-ocr-rus`)."""

import os
import shutil
from pathlib import Path

import pytest

from app.documents import parser
from app.documents.chunker import chunk_blocks
from app.documents.parser import parse_pdf

# Deselected by default (pyproject addopts), like test_docling_parser.py.
pytestmark = pytest.mark.docling

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "documents"
SCANNED = FIXTURES / "scanned_uz_2pages.pdf"
TEXT_PDF = FIXTURES / "test_uz_2pages.pdf"


def _needs_tesseract():
    pytest.importorskip("docling")
    if shutil.which("tesseract") is None:
        if os.environ.get("CI"):
            pytest.fail("Tesseract is not installed in the CI documents job (ADR-020)")
        pytest.skip("Tesseract is not installed (apt-get install tesseract-ocr tesseract-ocr-uzb ...)")


def _norm(text: str) -> str:
    # Tesseract writes the Uzbek o‘/g‘ sign as U+02BB; the fixture text uses U+2018.
    return text.replace("ʻ", "'").replace("‘", "'").replace("’", "'")


def test_text_layer_check_on_the_fixtures():
    pytest.importorskip("pypdfium2")
    scanned = parser.inspect_text_layer(SCANNED)
    assert [(p.chars, p.has_image) for p in scanned] == [(0, True), (0, True)]
    assert parser.scanned_pages(scanned, 20) == [1, 2]
    text = parser.inspect_text_layer(TEXT_PDF)
    assert all(p.chars > 100 for p in text) and parser.scanned_pages(text, 20) == []


def test_scanned_pdf_is_read_by_ocr():
    _needs_tesseract()
    parsed = parse_pdf(SCANNED, ocr=True)
    assert parsed.pages == 2 and parsed.ocr_pages == [1, 2]
    page1 = _norm(" ".join(b.text for b in parsed.blocks if b.page == 1))
    page2 = " ".join(b.text for b in parsed.blocks if b.page == 2)
    # Uzbek (Latin) with digits
    for word in ("Iqtisodiyot", "2025-yilda", "5,6", "9,8", "26", "Inflyatsiya", "o'sdi", "xo'jaligi"):
        assert word in page1, (word, page1)
    # Uzbek (Cyrillic) and Russian on page 2
    for word in ("Иқтисодиёт", "маҳсулот", "ўсди", "Узбекистана", "процента"):
        assert word in page2, (word, page2)
    chunks = chunk_blocks(parsed.blocks)
    assert {c.page_from for c in chunks} == {1, 2}


def test_scanned_pdf_without_ocr_has_no_text():
    pytest.importorskip("docling")
    parsed = parse_pdf(SCANNED, ocr=False)
    assert parsed.ocr_pages == [] and not "".join(b.text for b in parsed.blocks).strip()


def test_text_pdf_is_not_ocrd(monkeypatch):
    """An ordinary PDF keeps the plain (fast) conversion even with OCR on: the OCR converter is never used."""
    pytest.importorskip("docling")
    used = []
    real = parser._convert
    monkeypatch.setattr(parser, "_convert", lambda path, ocr: used.append(ocr) or real(path, ocr))
    parsed = parse_pdf(TEXT_PDF, ocr=True)
    assert used == [None] and parsed.ocr_pages == []
    assert "Hausman" in " ".join(b.text for b in parsed.blocks)


def test_scan_labelled_as_one_picture_keeps_its_ocr_text():
    # Produced by the browser fixture `apps/web/e2e/fixtures/scanned-pdf.ts` on a CI runner (our own text): the
    # layout model labels the whole page as a picture, and Docling files the OCR words under that picture.
    # Before the fix the document failed with "matn topilmadi" (Playwright spec 18 in CI, 2026-12-25).
    _needs_tesseract()
    parsed = parse_pdf(FIXTURES / "scanned_picture_page.pdf", ocr=True)
    assert parsed.pages == 1 and parsed.ocr_pages == [1]
    text = _norm(" ".join(b.text for b in parsed.blocks))
    for word in ("Samarqand", "investitsiyalar", "2024", "xo'jaligiga", "Region"):
        assert word in text, (word, text)
    assert chunk_blocks(parsed.blocks), "the page must give at least one chunk"
